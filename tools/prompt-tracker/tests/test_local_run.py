from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import local_run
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

    def test_start_imports_then_scores_only_the_new_run(self):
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
            run = self.command('start')
            completed = self.command('status')
        self.assertEqual(stages, ['collect', 'import', 'score'])
        self.assertEqual(completed['status'], 'Ready to review')
        self.assertIn('lastSuccessAt', completed)
        self.assertEqual(save.call_args.args[0][-1], run['id'])
        self.assertEqual(score.call_args.args[0][-2:], ['--local-run-id', run['id']])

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
