import {useEffect, useState} from 'react';

type Run = {id: string; status: string; message: string; lastSuccessAt?: string};
type Action = 'start' | 'resume' | 'close';

export default function LocalRuns({project, onReview}: {project: string; onReview: (id: string) => Promise<void>}) {
  const [run, setRun] = useState<Run | null>(null);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [failure, setFailure] = useState('');
  const [statusFailure, setStatusFailure] = useState('');
  const path = '/api/local-runs?project=' + encodeURIComponent(project);

  useEffect(() => {
    const stop = new AbortController();
    async function refresh() {
      try {
        const response = await fetch(path, {signal: stop.signal});
        const state = await response.json();
        if (!response.ok) throw new Error(state.error);
        if (!stop.signal.aborted) {
          setRun(state);
          setStatusFailure('');
        }
      } catch (error) {
        if (!stop.signal.aborted) setStatusFailure(error.message || 'Could not check this run.');
      } finally {
        if (!stop.signal.aborted) setLoading(false);
      }
    }
    void refresh();
    const timer = setInterval(refresh, 4000);
    return () => { stop.abort(); clearInterval(timer); };
  }, [path]);

  async function update(action: Action) {
    if (action === 'close' && !window.confirm('Close this run? Saved files will be kept. Check the provider first if a request may still be running.')) return;
    setWorking(true);
    setFailure('');
    try {
      const response = await fetch(path + '&action=' + action, {method:'POST', headers:{'X-Local-Run':'1'}});
      const state = await response.json();
      if (!response.ok) throw new Error(state.error);
      setRun(state);
    } catch (error) {
      setFailure(error.message || 'Could not update this run.');
    } finally {
      setWorking(false);
    }
  }

  const running = run?.status === 'Running';
  const interrupted = run?.status === 'Needs review';
  return <article className="panel">
    <div className="panel-head">
      <div>
        <h2>Local runs</h2>
        <p role="status">{loading ? 'Checking saved runs…' : run?.message || 'Collect answers for this project when you’re ready.'}</p>
      </div>
      {run && <span className="pill">{run.status}</span>}
    </div>
    <div className="toolbar">
      <button className="button primary" disabled={loading || working || running}
        onClick={() => update(interrupted ? 'resume' : 'start')}>{interrupted ? 'Resume run' : 'Run now'}</button>
      {interrupted && <button className="button ghost" disabled={working} onClick={() => update('close')}>Close run</button>}
      {(run?.status === 'Ready to review' || interrupted) &&
        <button className="button ghost" onClick={() => onReview(run.id).catch(error => setFailure(error.message))}>Review results</button>}
    </div>
    {run?.lastSuccessAt && <p>Last completed run: {new Date(run.lastSuccessAt).toLocaleString()}</p>}
    {(failure || statusFailure) && <p role="alert">{failure || statusFailure}</p>}
  </article>;
}
