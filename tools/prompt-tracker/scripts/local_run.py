"""Run a saved, local Bright Data cohort through import and optional scoring."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, redirect_stdout
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import threading
from types import SimpleNamespace
from uuid import uuid4

from brightdata import MAX_CONCURRENT_TASKS, atomic_json, output_lock, run_cohort
from run import digest, env_file, manifest_for, now
import claim_signals
import score
from score import Scorer, apply_suggestions, read_workspace, run_scoring, scoring_job, validate_scorers
from head_to_head import VERSION

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / '.data'
RUNS = DATA / 'local-runs'
PHASES = {'pipeline': 'Collecting answers and scoring comparisons', 'collect': 'Collecting answers', 'import': 'Saving answers', 'score': 'Scoring comparisons'}
NEXT_STEPS = {
    'pipeline': 'Check collection and scoring progress, then resume this run. Saved answers and verdicts are available in the dashboard.',
    'collect': 'Check your provider keys before resuming. If this run reached its request limit or has an unknown submission, check the provider’s history before starting another round.',
    'import': 'Check that the tracked prompts still match and the workspace has room, then resume.',
    'score': 'Check the scorer setup and holds before resuming. Imported answers are available to review.',
}


def read(path):
    return json.loads(path.read_text()) if path.is_file() else None


def index_path(project):
    return RUNS / (sha256(project.encode()).hexdigest() + '.json')


def emit(value):
    print(json.dumps(value), flush=True)


def status(project):
    state = read(index_path(project))
    if not state or state['status'] != 'Running':
        return state
    try:
        with output_lock(RUNS):
            return {**state, 'status': 'Needs review', 'message': 'This run stopped. Resume to check saved work.'}
    except RuntimeError:
        # A different project may own the lock if this run was interrupted.
        if read(RUNS / 'active.json') == {'id': state['id']}:
            return state
        return {**state, 'status': 'Needs review', 'message': 'This run stopped. Resume after the active run finishes.'}


class MissingProviderSetup(ValueError):
    pass


def start(project):
    workspace = read_workspace(DATA / 'workspace.sqlite')
    config = read(DATA / 'providers.json')
    if config is None:
        raise MissingProviderSetup
    if not config.get('providers') or any(route['provider'] != 'BrightData' for route in config['providers']):
        raise ValueError('Set up Bright Data collection for this dashboard first.')
    if type(config.get('maxRequests')) is not int or config['maxRequests'] < 1:
        raise ValueError('Set a positive collection request limit before starting.')
    # Snapshot only the selected project and its tracked prompts.
    snapshot = {'projects': [p for p in workspace['projects'] if p['id'] == project],
                'prompts': [p for p in workspace['prompts'] if p['projectId'] == project]}
    manifest_for(snapshot, project, config['providers'], config.get('repetitions', 1))
    run_id = uuid4().hex
    directory = RUNS / run_id
    directory.mkdir(mode=0o700)
    atomic_json(directory / 'input.json', {'workspace': snapshot, 'config': config,
                                          'scorers': read(DATA / 'scorers.json')}, [])
    return {'id': run_id, 'phase': 'pipeline', 'status': 'Running', 'message': PHASES['pipeline']}


def collect_and_score(project, state, inputs, node, save):
    directory = RUNS / state['id']
    captures = directory / 'captures'
    database = DATA / 'workspace.sqlite'
    env = DATA.parent / '.env'
    manifest = manifest_for(inputs['workspace'], project, inputs['config']['providers'],
                            inputs['config'].get('repetitions', 1))
    run_id = digest({'manifest': manifest, 'run': state['id']})[:24]
    config = inputs.get('scorers')
    writes = threading.Lock()
    futures = []
    scorer = None
    claims = None
    # Only local writes share this lock. Provider calls use independent fetch and score pools.
    def score_answer(job, claim_only=False):
        artifact = claim_signals.score_capture(claims, job, score.post) if claim_only else scorer.work(job)
        with writes:
            applied, skipped = apply_suggestions(database, project, [artifact])
            if applied:
                save(workspaceRevision=state.get('workspaceRevision', 0) + 1)
        return artifact['status'], skipped, claim_only

    with ExitStack() as resources:
        scorer_setup_failed = False
        invalid_jobs = 0
        if config is not None and any(p['group'] == 'Comparison' for p in manifest['prompts']):
            try:
                validate_scorers(config)
                output = directory / 'scores'
                output.mkdir(exist_ok=True)
                resources.enter_context(output_lock(output))
                scorer = Scorer(output, config, env_file(env),
                                digest({'localRun': state['id'], 'version': VERSION, 'config': config})[:24])
            except (ValueError, OSError):
                scorer_setup_failed = True

        if config and config.get('maxClaimRequests', 0):
            try:
                claim_config = {**config,'maxRequests':config['maxClaimRequests']}
                validate_scorers(claim_config)
                output = directory / 'claims'
                output.mkdir(exist_ok=True)
                resources.enter_context(output_lock(output))
                claims = Scorer(output, claim_config, env_file(env),
                                digest([state['id'],claim_signals.VERSION,claim_config])[:24], ('OPENAI_API_KEY',))
            except (ValueError, OSError):
                scorer_setup_failed = True

        pool = resources.enter_context(ThreadPoolExecutor(max_workers=MAX_CONCURRENT_TASKS))

        def captured(identity, prompt):
            nonlocal invalid_jobs
            with writes:
                imported = subprocess.run([node, '--experimental-strip-types', str(ROOT / 'scripts/import-local-run.mjs'),
                                str(database), str(captures), project, state['id'], identity],
                               check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
                save(workspaceRevision=state.get('workspaceRevision', 0) + 1)
            # Score the frozen capture. apply_suggestions checks for edits before saving.
            capture = read(captures / (identity + '.json'))
            answer = {**prompt, 'id': state['id'] + ':' + identity, 'text': capture['answer'], 'status': 'Captured'}
            if claims:
                ctx = claim_signals.context_for(inputs['workspace']['projects'][0], answer, json.loads(imported.stdout))
                futures.append(pool.submit(score_answer, {'answerId':answer['id'],'context':ctx}, True))
            if scorer is None or prompt['group'] != 'Comparison':
                return
            try:
                job = scoring_job(config, inputs['workspace']['projects'][0], prompt, answer)
            except ValueError:
                invalid_jobs += 1
                return
            futures.append(pool.submit(score_answer, job))

        args = SimpleNamespace(output=str(captures), env=str(env), dry_run=False)
        incomplete = run_cohort(args, inputs['config'], manifest, run_id, captured)
        results = [future.result() for future in futures]
    receipt = read(captures / 'manifest.json') or {}
    held = sum(status == 'Hold' for status, _, _ in results)
    claim_holds = sum(status == 'Hold' and claim_only for status, _, claim_only in results)
    progress = {'summary': receipt.get('summary', {})}
    if claims:
        progress.update(claimRequests=claims.state['requestsUsed'],claimCap=config['maxClaimRequests'])
    progress['heldScores'] = held - claim_holds
    progress['heldClaims'] = claim_holds
    if scorer:
        progress.update(scoringRequests=scorer.state['requestsUsed'], scoringCap=config['maxRequests'])
    if incomplete or scorer_setup_failed or invalid_jobs or any(skipped or status not in ('Scored', 'Hold') for status, skipped, _ in results):
        save(**progress, status='Needs review', message=NEXT_STEPS['score'] if scorer_setup_failed or invalid_jobs else NEXT_STEPS['pipeline'])
    else:
        message = f'Automatic scoring held {held} for review.' if held else 'Review the results in Answer evidence.'
        save(**progress, status='Ready to review', lastSuccessAt=now(), message='Answers saved. ' + message)


def advance(project, state, node):
    directory = RUNS / state['id']
    inputs = read(directory / 'input.json')
    captures = directory / 'captures'
    env = DATA.parent / '.env'

    def save(**changes):
        state.update(changes)
        atomic_json(index_path(project), state, [])

    if state['phase'] == 'pipeline':
        return collect_and_score(project, state, inputs, node, save)

    # Older interrupted runs retain their original staged manifests and request ledgers.
    if state['phase'] == 'collect':
        config = inputs['config']
        manifest = manifest_for(inputs['workspace'], project, config['providers'], config.get('repetitions', 1))
        # Keep task identities stable on resume and distinct across separate rounds.
        args = SimpleNamespace(output=str(captures), env=str(env), dry_run=False)
        incomplete = run_cohort(args, config, manifest, digest({'manifest': manifest, 'run': state['id']})[:24])
        receipt = read(captures / 'manifest.json') or {}
        if 'summary' in receipt:
            save(summary=receipt['summary'])
        if incomplete:
            raise ValueError('Collection needs review')
        save(phase='import', message=PHASES['import'])
    if state['phase'] == 'import':
        subprocess.run([node, '--experimental-strip-types', str(ROOT / 'scripts/import-local-run.mjs'),
                        str(DATA / 'workspace.sqlite'), str(captures), project, state['id']],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if inputs['scorers'] is not None:
            atomic_json(directory / 'scorers.json', inputs['scorers'], [])
            save(phase='score', message=PHASES['score'])
        else:
            save(status='Ready to review', lastSuccessAt=now(), message='Answers saved. Review them in Answer evidence.')
            return
    if state['phase'] == 'score':
        held, unfinished = run_scoring([
            '--project', project, '--config', str(directory / 'scorers.json'),
            '--output', str(directory / 'scores'), '--env', str(env),
            '--database', str(DATA / 'workspace.sqlite'), '--local-run-id', state['id'],
        ])
        score_manifest = read(directory / 'scores' / 'manifest.json') or {}
        if 'requestsUsed' in score_manifest:
            save(scoringRequests=score_manifest['requestsUsed'], scoringCap=inputs['scorers'].get('maxRequests', 50),
                 heldScores=held)
        if unfinished:
            save(status='Needs review', message=NEXT_STEPS['score'])
            return
        if held:
            message = f'Answers saved. Automatic scoring held {held} of them. Review those answers manually.'
        else:
            message = 'Answers saved. Review the results in Answer evidence.'
        save(status='Ready to review', lastSuccessAt=now(), message=message)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['status', 'start', 'resume', 'close'])
    parser.add_argument('--project', required=True)
    parser.add_argument('--node')
    args = parser.parse_args(argv)
    RUNS.mkdir(mode=0o700, parents=True, exist_ok=True)
    if args.action == 'status':
        emit(status(args.project))
        return
    try:
        with output_lock(RUNS):
            prior = read(index_path(args.project))
            pending = prior and prior['status'] not in ('Ready to review', 'Closed')
            if args.action == 'close':
                if not pending:
                    emit({'error': 'No interrupted run to close.', 'code': 409})
                    return
                state = {**prior, 'status': 'Closed', 'message': 'Run closed. Saved files are kept on this computer.'}
                atomic_json(index_path(args.project), state, [])
                emit(state)
                return
            if bool(pending) != (args.action == 'resume'):
                emit({'error': 'Resume the saved run first.' if pending else 'No saved run to resume.', 'code': 409})
                return
            try:
                state = {**prior, 'status': 'Running', 'message': PHASES[prior['phase']]} if pending else start(args.project)
            except MissingProviderSetup:
                emit({'error': 'Set up .data/providers.json before starting a run. See Run from the dashboard in the Prompt Tracker README.', 'code': 400})
                return
            except FileNotFoundError:
                emit({'error': 'Save the client project and prompts before running.', 'code': 400})
                return
            except (ValueError, TypeError, KeyError):
                emit({'error': 'Check this project’s prompts and the local Bright Data setup.', 'code': 400})
                return
            if prior and prior.get('lastSuccessAt'):
                state['lastSuccessAt'] = prior['lastSuccessAt']
            atomic_json(RUNS / 'active.json', {'id': state['id']}, [])
            atomic_json(index_path(args.project), state, [])
            emit(state)
            # Only the safe acknowledgement goes to the dashboard. Provider
            # responses and command output are never returned by the local API.
            with open(os.devnull, 'w') as silent, redirect_stdout(silent):
                try:
                    advance(args.project, state, args.node)
                except (Exception, SystemExit):
                    atomic_json(index_path(args.project), {
                        **state, 'status': 'Needs review', 'message': NEXT_STEPS[state['phase']],
                    }, [])
    except RuntimeError:
        emit({'error': 'Another workflow is running. Try again after it finishes.', 'code': 409})


if __name__ == '__main__':
    main()
