import {useEffect,useState} from 'react';
import {safeURL} from './lib/core.mjs';

type Item=Record<string,any>;
type Signal={quote:string;polarity:'positive'|'negative';source:string|null};
type Entry={answer:Item;signal:Signal};

export default function ClaimSignals({answers,subject,onOpen}:{answers:Item[];subject:string;onOpen?:(id:string)=>void}) {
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
 return <section className="panel settings-panel"><h2>Claims about {subject}</h2>
  {rows.length?<ul>{rows.map(({answer,signal},i)=><li key={answer.id+'-'+i}>
   <strong>{signal.polarity==='positive'?'Positive':'Negative'}</strong>
   <blockquote>{signal.quote}</blockquote>
   {signal.source?<a href={signal.source} target="_blank" rel="noreferrer">Cited source</a>:<small>No source attributed</small>}
   {onOpen&&<> · <button className="button ghost" onClick={()=>onOpen(answer.id)}>Open answer · {answer.engine}</button></>}
  </li>)}</ul>:<p>{checked?'No positive or negative claims in the scored answers.':'No claim scores available in this view.'}</p>}
 </section>;
}
