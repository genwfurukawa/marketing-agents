import {useEffect, useState} from 'react';

type Run = {id: string; status: string; message: string; lastSuccessAt?: string; workspaceRevision?:number; summary?: {planned:number; captured:number; errors:number; collectionRequests:number; collectionCap:number}; scoringRequests?:number; scoringCap?:number; claimRequests?:number; claimCap?:number; heldClaims?:number; heldScores?:number};
type Action = 'start' | 'resume' | 'close';

export default function LocalRuns({project, onComplete, onReview}: {project: string; onComplete: (signal:AbortSignal) => Promise<void>; onReview: (id: string) => Promise<void>}) {
  const [run, setRun] = useState<Run | null>(null);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [failure, setFailure] = useState('');
  const [statusFailure, setStatusFailure] = useState('');
  const path = '/api/local-runs?project=' + encodeURIComponent(project);

  useEffect(() => {
    const stop = new AbortController();
    let syncedRun = '';
    let refreshing = false;
    async function refresh() {
      if (refreshing) return;
      refreshing = true;
      try {
        const response = await fetch(path, {signal: stop.signal});
        const state = await response.json();
        if (!response.ok) throw new Error(state.error);
        if (!stop.signal.aborted) {
          setRun(state);
          const revision = state && [state.id, state.workspaceRevision, state.status].join('/');
          if ((state?.workspaceRevision || state?.status === 'Ready to review') && revision !== syncedRun) {
            await onComplete(stop.signal);
            syncedRun = revision;
          }
          if (!stop.signal.aborted) setStatusFailure('');
        }
      } catch (error) {
        if (!stop.signal.aborted) setStatusFailure(error.message || 'Could not check this run.');
      } finally {
        refreshing = false;
        if (!stop.signal.aborted) setLoading(false);
      }
    }
    void refresh();
    const timer = setInterval(refresh, 4000);
    return () => { stop.abort(); clearInterval(timer); };
  }, [path, onComplete]);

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
        onClick={() => update(interrupted ? 'resume' : 'start')}>{running ? 'Running…' : interrupted ? 'Resume run' : 'Run now'}</button>
      {interrupted && <button className="button ghost" disabled={working} onClick={() => update('close')}>Close run</button>}
      {(run?.status === 'Ready to review' || interrupted) &&
        <button className="button ghost" onClick={() => onReview(run.id).catch(error => setFailure(error.message))}>Review results</button>}
    </div>
    {run?.summary && <p>{run.summary.captured} / {run.summary.planned} answers captured · {run.summary.errors} errors · {run.summary.collectionRequests} / {run.summary.collectionCap} collection requests</p>}
    {run?.claimRequests !== undefined && <p>{run.claimRequests} / {run.claimCap} claim scoring requests</p>}
    {!!run?.heldClaims && <p>Claim scores held for review · {run.heldClaims}</p>}
    {!!run?.heldScores && <p>Comparison scores held for review · {run.heldScores}</p>}
    {run?.scoringRequests !== undefined && <p>{run.scoringRequests} / {run.scoringCap} comparison scoring requests</p>}
    {run?.lastSuccessAt && <p>Last completed run: {new Date(run.lastSuccessAt).toLocaleString()}</p>}
    {(failure || statusFailure) && <p role="alert">{failure || statusFailure}</p>}
  </article>;
}
