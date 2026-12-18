import test from 'node:test';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {mkdtempSync, mkdirSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';

import {importLocalRun} from '../scripts/import-local-run.mjs';
import {workspaceStore} from '../src/storage.mjs';

test('a resumed import keeps reviews and a separate round gets its own answer IDs', t => {
  const folder = mkdtempSync(join(tmpdir(), 'prompt-local-run-'));
  t.after(() => rmSync(folder, {recursive:true, force:true}));
  const database = join(folder, 'workspace.sqlite');
  const captures = join(folder, 'captures');
  mkdirSync(captures);
  const project = {id:'client', name:'Example', domain:'example.com', competitors:['Other'], description:''};
  const prompt = {id:'question', projectId:project.id, text:'What fits?', group:'Comparison', purpose:'', active:true,
    persona:'Support lead', feature:'Routing', competitor:'Other', subjectProduct:'Console',
    version:1, createdAt:'2026-10-01'};
  const capture = {id:'a'.repeat(24), prompt, status:'Captured', answer:'Here is an answer.', engine:'ChatGPT',
    collection:'Consumer UI', provider:'BrightData', completedAt:'2026-10-03', repetition:1,
    citations:['https://example.com/one', 'https://independent.test/two'],
    retrievedSources:[{url:'https://independent.test/retrieved'}]};
  writeFileSync(join(captures, capture.id + '.json'), JSON.stringify(capture));
  const store = workspaceStore(database, {});
  t.after(() => store.close());
  store.save({projects:[project], prompts:[prompt], answers:[], content:[], experiments:[]}, 0);

  assert.equal(importLocalRun(database, captures, project.id, 'run-1'), 1);
  let {data, version} = store.read();
  for (const field of ['persona','feature','competitor','subjectProduct']) assert.equal(data.answers[0][field], prompt[field]);
  assert.equal(data.answers[0].assessmentReviewed, false);
  assert.equal(data.answers[0].localRunId, 'run-1');
  assert.equal(data.answers[0].ownedCitations, 'https://example.com/one');
  assert.equal(data.answers[0].thirdPartyCitations, 'https://independent.test/two');
  assert.equal(data.answers[0].retrievedSources.length, 1);
  data.answers[0].assessmentReviewed = true;
  store.save(data, version);

  assert.equal(importLocalRun(database, captures, project.id, 'run-1'), 0);
  assert.equal(importLocalRun(database, captures, project.id, 'run-2'), 1);
  ({data, version} = store.read());
  assert.deepEqual(data.answers.map(a => a.assessmentReviewed), [true, false]);
  const config = join(folder, 'scorers.json');
  writeFileSync(config, JSON.stringify({openaiModel:'fixture-model', maxRequests:5, comparisons:{}}));
  const python = process.platform === 'win32' ? 'python' : 'python3';
  const scorer = fileURLToPath(new URL('../scripts/score.py', import.meta.url));
  const dryRun = spawnSync(python, [scorer, '--project', project.id, '--database', database,
    '--config', config, '--output', join(folder, 'scores'), '--local-run-id', 'run-2', '--dry-run'], {encoding:'utf8'});
  assert.equal(dryRun.status, 0, dryRun.stderr);
  assert.match(dryRun.stdout, /^1 Comparison answers;/);

  writeFileSync(config, JSON.stringify({openaiModel:'fixture-model', comparisons:{question:{feature:'Other scope'}}}));
  const conflict = spawnSync(python, [scorer, '--project', project.id, '--database', database,
    '--config', config, '--output', join(folder, 'scores'), '--dry-run'], {encoding:'utf8'});
  assert.equal(conflict.status, 1);
  assert.match(conflict.stderr, /disagree on feature/);

  store.save({...data, prompts:[{...prompt, text:'Changed question', version:2}]}, version);
  assert.throws(() => importLocalRun(database, captures, project.id, 'run-3'), /prompt changed/i);
  assert.equal(store.read().data.answers.length, 2);
});
