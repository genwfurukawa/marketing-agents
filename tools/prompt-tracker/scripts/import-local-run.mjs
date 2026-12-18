import {readFileSync, readdirSync} from 'node:fs';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';

import {promptDimensions} from '../src/lib/prompt-dimensions.mjs';
import {safeURL} from '../src/lib/core.mjs';
import {sourceOwner} from '../src/lib/source-ownership.mjs';
import {workspaceSchema} from '../src/lib/validation.ts';
import {workspaceStore} from '../src/storage.mjs';

export function importLocalRun(database, directory, projectId, runId, captureId, onCapture) {
  const store = workspaceStore(database, {});
  try {
    const {data, version} = store.read();
    const project = data.projects?.find(p => p.id === projectId);
    if (!project) throw new Error('This project no longer exists.');
    const prompts = new Map(data.prompts.filter(p => p.projectId === projectId).map(p => [p.id, p]));
    const existing = new Set(data.answers.map(a => a.id));
    const added = [];
    if (captureId && !/^[0-9a-f]{24}$/.test(captureId)) throw new Error('Invalid capture ID.');
    const files = captureId ? [captureId + '.json'] : readdirSync(directory).filter(name => /^[0-9a-f]{24}\.json$/.test(name)).sort();
    for (const file of files) {
      const capture = JSON.parse(readFileSync(join(directory, file), 'utf8'));
      if (capture.status !== 'Captured') continue;
      if (file !== capture.id + '.json' || capture.prompt?.projectId !== projectId) {
        throw new Error('Capture does not belong to this project.');
      }
      const prompt = prompts.get(capture.prompt.id);
      if (!prompt || prompt.version !== capture.prompt.version || prompt.text !== capture.prompt.text) {
        throw new Error('A tracked prompt changed. Restore the matching prompt before importing this run.');
      }
      const id = runId + ':' + capture.id;
      const urls = (capture.citations || []).filter(safeURL);
      onCapture?.(urls);
      if (existing.has(id)) continue;
      const owned = url => sourceOwner(url, project).kind === 'First-party';
      added.push({
        id, localRunId: runId, projectId, promptId: prompt.id, promptVersion: prompt.version,
        promptText: prompt.text, ...promptDimensions(capture.prompt), engine: capture.engine, status: 'Captured', date: capture.completedAt,
        text: capture.answer, collection: capture.collection, provider: capture.provider,
        model: capture.model || capture.requestedModel, searchBackend: capture.searchBackend,
        search: capture.searchEnabled === true ? 'Enabled' : capture.searchEnabled === false ? 'Disabled' : 'Unknown',
        searchPerformed: capture.searchPerformed, region: capture.region || '', run: capture.repetition,
        ownedCitations: urls.filter(owned).join('\n'), thirdPartyCitations: urls.filter(url => !owned(url)).join('\n'),
        retrievedSources: capture.retrievedSources || [], assessmentReviewed: false,
        mentioned: false, recommended: false, checkedClaims: 0, errorClaims: 0,
        notes: 'Review the recommendation against the full answer.',
      });
    }
    if (!added.length) return 0;
    const parsed = workspaceSchema.safeParse({...data, answers: [...data.answers, ...added]});
    if (!parsed.success) throw new Error('Captured answers do not match the workspace. No answers were imported.');
    if (Buffer.byteLength(JSON.stringify(parsed.data)) > 8_000_000) {
      throw new Error('The workspace is full. Back up the workspace before trying again.');
    }
    if (store.save(parsed.data, version) === null) {
      throw new Error('The workspace changed while importing. Resume to try the import again.');
    }
    return added.length;
  } finally {
    store.close();
  }
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  try {
    const [database, directory, project, runId, captureId] = process.argv.slice(2);
    let urls = [];
    importLocalRun(database, directory, project, runId, captureId, selected => { urls = selected; });
    if (captureId) process.stdout.write(JSON.stringify(urls));
  } catch {
    process.exitCode = 1;
  }
}
