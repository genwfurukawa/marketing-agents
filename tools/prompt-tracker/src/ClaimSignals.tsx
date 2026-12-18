import {useEffect,useState} from 'react';
import {claimHighlights} from './lib/claim-highlights.mjs';
import {ArrowUpRight} from 'lucide-react';
import {safeURL} from './lib/core.mjs';

type Item=Record<string,any>;
type Signal={quote:string;polarity:'positive'|'negative';source:string|null};
type Entry={answer:Item;signal:Signal};

function MarkedAnswer({text,signals}:{text:string;signals:Signal[]}) {
 const pieces = [];
 let cursor = 0;
 for (const {start,end,polarity} of claimHighlights(text,signals)) {
  pieces.push(text.slice(cursor,start));
  pieces.push(<mark className={'claim-highlight '+polarity} title={polarity+' claim'} key={start}>{text.slice(start,end)}</mark>);
  cursor=end;
 }
 return <pre>{pieces}{text.slice(cursor)||(!text && 'No generated answer captured.')}</pre>;
}

export default function ClaimSignals({answers,subject,onOpen,answerText}:{answerText?:string;answers:Item[];subject:string;onOpen?:(id:string)=>void}) {
 const [result,setResult]=useState<{entries:Entry[];checked:number;signature:string;subject:string}|null>(null);
 // The answer objects come from the saved workspace. A changed answer invalidates its score.
 const candidates=answers.filter(a=>a.status==='Captured'&&a.claimSignals?.subject===subject);
 const signature=JSON.stringify(candidates.map(a=>[a.id,a.text,a.claimSignals,a.ownedCitations,a.thirdPartyCitations]));
 useEffect(()=>{
  let active=true;
  async function load(){
   const entries:Entry[]=[],checked:Item[]=[];
   for(const answer of candidates){
    const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(answer.text));
    const hash=Array.from(new Uint8Array(bytes),b=>b.toString(16).padStart(2,'0')).join('');
    if(hash!==answer.claimSignals.textHash)continue;
    checked.push(answer);
    const urls=new Set([answer.ownedCitations,answer.thirdPartyCitations].filter(Boolean).join('\n').split('\n'));
    for(const signal of answer.claimSignals.claims){
     if(answer.text.includes(signal.quote))entries.push({answer,signal:{...signal,source:urls.has(signal.source)?safeURL(signal.source):null}});
    }
   }
   if(active)setResult({entries,checked:checked.length,signature,subject});
  }
  load().catch(()=>{if(active)setResult(null)});
  return ()=>{active=false};
 },[signature,subject]);
 const current=result?.signature===signature && result.subject===subject ? result : null;
 const rows=current?.entries ?? [];
 const checked=current?.checked ?? 0;
 return <>{answerText!==undefined && <MarkedAnswer text={answerText} signals={rows.map(row=>row.signal)}/>}
 <section className="panel claim-panel">
  <header className="panel-head"><h2>Claims about {subject}</h2></header>
  {rows.length ? <ul className="claim-list">{rows.map(({answer,signal},i)=>
   <li className="claim-row" key={answer.id+'-'+i}>
    <span className={'claim-tone '+signal.polarity}>{signal.polarity==='positive'?'Positive':'Negative'}</span>
    <div className="claim-detail">
     <blockquote>{signal.quote}</blockquote>
     <div className="claim-meta">
      {signal.source ? <a href={signal.source} target="_blank" rel="noreferrer" title={signal.source}>
       {new URL(signal.source).hostname}<ArrowUpRight size={12} aria-hidden="true"/>
      </a> : <span>No source attributed</span>}
      {onOpen && <button type="button" onClick={()=>onOpen(answer.id)}>Open {answer.engine} answer</button>}
     </div>
    </div>
   </li>
  )}</ul> : <p className="claim-empty">{checked?'No positive or negative claims in the scored answers.':'No claim scores available in this view.'}</p>}
 </section></>;
}
