"""Run a saved, local Bright Data cohort through import and optional scoring."""

import argparse
from contextlib import redirect_stdout
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from types import SimpleNamespace
from uuid import uuid4

from brightdata import atomic_json, output_lock, run_cohort
from run import digest, manifest_for, now
from score import read_workspace, run_scoring

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / '.data'
RUNS = DATA / 'local-runs'
PHASES = {'collect': 'Collecting answers', 'import': 'Saving answers', 'score': 'Scoring comparisons'}
NEXT_STEPS = {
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
    return {'id': run_id, 'phase': 'collect', 'status': 'Running', 'message': PHASES['collect']}


def advance(project, state, node):
    directory = RUNS / state['id']
    inputs = read(directory / 'input.json')
    captures = directory / 'captures'
    env = DATA.parent / '.env'

    def save(**changes):
        state.update(changes)
        atomic_json(index_path(project), state, [])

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
