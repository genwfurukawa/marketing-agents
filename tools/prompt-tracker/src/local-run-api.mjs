import {spawn} from 'node:child_process';
import {createInterface} from 'node:readline';

/** Wait for the local runner's admission result, not for the workflow to finish. */
export function runCommand(script, action, projectId) {
  return new Promise((resolve, reject) => {
    const python = process.platform === 'win32' ? 'python' : 'python3';
    const child = spawn(python, [script, action, '--project=' + projectId, '--node', process.execPath], {
      detached: true,
      windowsHide: true,
      stdio: ['ignore', 'pipe', 'ignore'],
    });
    const lines = createInterface({input: child.stdout});
    lines.once('line', line => {
      try {
        resolve(JSON.parse(line));
      } catch {
        reject(new Error('The run could not start. Check the local setup.'));
      }
      lines.close();
      child.stdout.destroy();
      child.unref();
    });
    child.once('error', () => reject(new Error('Could not launch the project runner. Check that Python 3 is installed.')));
    child.once('close', () => reject(new Error('Could not read the run. Check the local setup.')));
  });
}
