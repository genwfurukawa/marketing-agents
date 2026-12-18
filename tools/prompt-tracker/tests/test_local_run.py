from contextlib import closing, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
import sqlite3
import threading
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import brightdata
import local_run
import score
from head_to_head import WRITER_FIELDS
from test_head_to_head import jev_response, openai_response
from brightdata import atomic_json, output_lock


class LocalRunTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.runs = self.root / 'local-runs'
        self.runs.mkdir()
        for key, value in [('RUNS', self.runs), ('DATA', self.root)]:
            patcher = patch.object(local_run, key, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def command(self, action, project='client'):
        output = StringIO()
        with redirect_stdout(output):
            local_run.main([action, '--project', project, '--node', 'node'])
        return json.loads(output.getvalue())

    def put(self, phase, status='Running'):
        state = {'id': 'run-id', 'phase': phase, 'status': status, 'message': 'Working'}
        atomic_json(local_run.index_path('client'), state, [])
        atomic_json(self.runs / 'active.json', {'id': 'run-id'}, [])

    def test_crashed_run_holds_and_other_work_cannot_start_under_lock(self):
        self.put('collect')
        self.assertEqual(self.command('status')['status'], 'Needs review')
        self.assertEqual(self.command('start')['code'], 409)
        with output_lock(self.runs):
            self.assertEqual(self.command('status')['status'], 'Running')
            self.assertEqual(self.command('start', 'other')['code'], 409)
            self.assertEqual(self.command('close')['code'], 409)
        self.assertEqual(self.command('close')['status'], 'Closed')

    def test_resume_uses_saved_score_phase_and_never_recollects(self):
        self.put('score')
        job = self.runs / 'run-id'
        job.mkdir()
        atomic_json(job / 'input.json', {}, [])
        with patch.object(local_run, 'run_scoring', return_value=(0, True)) as score, \
             patch.object(local_run, 'run_cohort') as collect, \
             patch.object(local_run.subprocess, 'run') as save:
            self.assertEqual(self.command('resume')['phase'], 'score')
            self.assertEqual(self.command('status')['status'], 'Needs review')
            self.assertIn('--local-run-id', score.call_args.args[0])
            collect.assert_not_called()
            save.assert_not_called()

    def test_legacy_collection_resumes_into_import_and_score(self):
        config = {'providers': [{'provider': 'BrightData'}], 'maxRequests': 10}
        atomic_json(self.root / 'providers.json', config, [])
        atomic_json(self.root / 'scorers.json', {'maxRequests': 5}, [])
        workspace = {'projects': [{'id': 'client'}], 'prompts': [], 'answers': []}
        stages = []
        with patch.object(local_run, 'read_workspace', return_value=workspace), \
             patch.object(local_run, 'manifest_for', return_value={'project': 'client'}), \
             patch.object(local_run, 'run_cohort', side_effect=lambda *a: stages.append('collect') or 0), \
             patch.object(local_run.subprocess, 'run', side_effect=lambda *a, **kw: stages.append('import')) as save, \
             patch.object(local_run, 'run_scoring', side_effect=lambda *a: (stages.append('score') or (0, False))) as score:
            self.put('collect')
            (self.runs / 'run-id').mkdir()
            atomic_json(self.runs / 'run-id' / 'input.json', {'workspace':workspace,'config':config,'scorers':{'maxRequests':5}}, [])
            run = self.command('resume')
            completed = self.command('status')
        self.assertEqual(stages, ['collect', 'import', 'score'])
        self.assertEqual(completed['status'], 'Ready to review')
        self.assertIn('lastSuccessAt', completed)
        self.assertEqual(save.call_args.args[0][-1], run['id'])
        self.assertEqual(score.call_args.args[0][-2:], ['--local-run-id', run['id']])

    def test_comparison_visible_before_last_fetch_and_resume_reuses_paid_results(self):
        workspace = json.loads((local_run.ROOT / 'examples/workspace.json').read_text())
        discovery = workspace['prompts'][0]
        comparison = {**discovery, 'id':'c', 'group':'Comparison', 'competitor':'Example Mail'}
        workspace['prompts'] = [comparison, discovery]
        dbpath = self.root / 'workspace.sqlite'
        with closing(sqlite3.connect(dbpath)) as db, db:
            db.execute('CREATE TABLE workspace (id INTEGER PRIMARY KEY, data TEXT, version INTEGER)')
            db.execute('INSERT INTO workspace VALUES(1,?,1)', (json.dumps(workspace),))
        config = json.loads((local_run.ROOT / 'examples/providers.brightdata.json').read_text())
        config['providers'] = config['providers'][:1]
        config['providers'][0]['fallback']['model'] = 'fixture'
        atomic_json(self.root / 'providers.json', config, [])
        atomic_json(self.root / 'scorers.json', {'openaiModel':'fixture', 'maxRequests':2,'maxClaimRequests':2}, [])
        visible = threading.Event()
        apply = score.apply_suggestions
        def publish(*args):
            result = apply(*args)
            if args[2][0].get("kind") != "claimSignals":
                visible.set()
            return result
        def provider(url, payload, key):
            if payload.get('text', {}).get('format', {}).get('name') == 'claim_signals':
                self.assertEqual(json.loads(payload['input'][1]['content'])['sources'], [])
                if 'Discovery fixture' in payload['input'][1]['content']:
                    return {'status':'incomplete'}
                return openai_response({'claims':[{'passage':1,'quote':workspace['projects'][0]['name'] + ' lacks exports.','polarity':'negative','source':None}]})
            if 'typesafe' in url:
                return jev_response({'feature_winner':'tie','head_to_head':'yes','recommendation':'none'})
            return openai_response(dict.fromkeys(WRITER_FIELDS))
        attempts = []
        def collect(runner, task, route):
            prompt = task['prompt']
            if prompt['group'] == 'Discovery':
                self.assertTrue(visible.wait(5), 'Score must publish while the last fetch is still waiting')
                rows = score.read_workspace(dbpath)['answers']
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]['scoringSuggestion']['outcome'], 'tie')
                attempts.append(1)
                if len(attempts) == 1:
                    raise brightdata.Pause('Still waiting for discovery')
            text = workspace['projects'][0]['name'] + ' lacks exports.'
            if prompt['group'] == 'Discovery':
                text += ' Discovery fixture.'
            task.update(status='Captured', collection='Consumer UI', answer=text, citations=['https://example.com:invalid-port/doc'],
                        completedAt='2026-12-18T01:02:03Z')
        with patch.object(brightdata.Runner, 'collect', collect), \
             patch('run.env_file', return_value={'BRIGHTDATA_API_KEY':'fake-bright','OPENAI_API_KEY':'fake-openai'}), \
             patch.object(local_run, 'env_file', return_value={'TYPESAFE_API_KEY':'fake-jev','OPENAI_API_KEY':'fake-openai'}), \
             patch.object(score, 'post', side_effect=provider) as post, \
             patch.object(local_run, 'apply_suggestions', side_effect=publish):
            self.command('start', 'demo')
            self.assertEqual(self.command('status', 'demo')['status'], 'Needs review')
            self.command('resume', 'demo')
            result = self.command('status', 'demo')
        self.assertEqual(result['status'], 'Ready to review')
        self.assertEqual(result['scoringRequests'], 2)
        self.assertEqual(post.call_count, 4)
        self.assertEqual(result['claimRequests'], 2)
        self.assertEqual((result['heldClaims'], result['heldScores']), (1, 0))
        answers = score.read_workspace(dbpath)['answers']
        comparison_answer = next(a for a in answers if a['promptId'] == comparison['id'])
        self.assertEqual(comparison_answer['claimSignals']['claims'], [
            {'quote':comparison_answer['text'],'polarity':'negative','source':None}])
        self.assertNotIn('claimSignals', next(a for a in answers if a['promptId'] == discovery['id']))
        self.assertEqual(len(score.read_workspace(dbpath)['answers']), 2)

    def test_held_scores_finish_collection_and_offer_manual_review(self):
        self.put('score')
        job = self.runs / 'run-id'
        job.mkdir()
        atomic_json(job / 'input.json', {}, [])
        with patch.object(local_run, 'run_scoring', return_value=(2, False)), \
             patch.object(local_run, 'run_cohort') as collect, \
             patch.object(local_run.subprocess, 'run') as save:
            self.command('resume')
            completed = self.command('status')
            self.assertEqual(self.command('resume')['code'], 409)
        self.assertEqual(completed['status'], 'Ready to review')
        self.assertIn('scoring held 2', completed['message'])
        collect.assert_not_called()
        save.assert_not_called()
