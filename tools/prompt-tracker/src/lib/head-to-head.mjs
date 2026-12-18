import {answerRoute} from './brand-mentions.mjs';
export const H2H_OUTCOMES=['we_win','competitor_wins','tie','not_compared'];

export function comparisonMetrics(answers,prompts) {
 const groups=new Map(prompts.map(p=>[p.id,p.group]));
 const captured=answers.filter(a=>a.status==='Captured'&&groups.get(a.promptId)==='Comparison');
 const eligible=captured.filter(a=>(a.assessmentReviewed===true||a.automaticVerdict===true)&&H2H_OUTCOMES.includes(a.h2hOutcome)&&a.h2hCompetitor);
 const tally=rows=>{const wins=rows.filter(a=>a.h2hOutcome==='we_win').length,losses=rows.filter(a=>a.h2hOutcome==='competitor_wins').length,ties=rows.filter(a=>a.h2hOutcome==='tie').length;
  const decided=wins+losses+ties;return {wins,losses,ties,decided,notCompared:rows.length-decided,winRate:decided?Math.round(wins/decided*100):null};};
 const weekOf=value=>{const date=new Date(value);if(Number.isNaN(+date))return null;return new Date(Date.UTC(date.getUTCFullYear(),date.getUTCMonth(),date.getUTCDate()-(date.getUTCDay()+6)%7)).toISOString().slice(0,10);};
 const weeks=[...new Set(eligible.map(a=>weekOf(a.date)).filter(Boolean))].sort();
 const routes=new Set(eligible.map(a=>JSON.stringify(answerRoute(a))));
 return {...tally(eligible),automatic:eligible.filter(a=>a.automaticVerdict).length,awaitingReview:captured.length-eligible.length,mixedRoutes:routes.size>1,
  competitors:[...new Set(eligible.map(a=>a.h2hCompetitor))].map(name=>({name,...tally(eligible.filter(a=>a.h2hCompetitor===name))})),
  weeks:weeks.map(week=>({week,...tally(eligible.filter(a=>weekOf(a.date)===week))}))};
}

export function comparisonReport(answers, prompts) {
 const ids = new Set(prompts.filter(prompt => prompt.group === 'Comparison').map(prompt => prompt.id));
 const cohorts = new Map();
 for (const answer of answers) {
  if (answer.status !== 'Captured' || !ids.has(answer.promptId)) continue;
  const route = JSON.stringify(answerRoute(answer));
  if (!cohorts.has(route)) cohorts.set(route, []);
  cohorts.get(route).push(answer);
 }
 return [...cohorts].map(([route, rows]) => {
  const s = comparisonMetrics(rows, prompts);
  return JSON.parse(route).filter(Boolean).join(' · ') + '\n' +
   `${s.wins} wins, ${s.losses} losses, ${s.ties} ties, ${s.notCompared} not compared; ${s.awaitingReview} awaiting a verdict.`;
 }).join('\n\n') || 'No captured comparison answers.';
}

export async function currentSuggestion(answer,prompt,project) {
 const suggestion=answer.scoringSuggestion;
 if(!suggestion||!['head-to-head-v1','head-to-head-v2'].includes(suggestion.version)||suggestion.subject!==project.name||suggestion.promptVersion!==prompt.version||suggestion.promptText!==prompt.text||!project.competitors.includes(suggestion.competitor))return false;
 const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(answer.text));
 return suggestion.textHash===[...new Uint8Array(bytes)].map(b=>b.toString(16).padStart(2,'0')).join('');
}

// Build a display-only view. Manual labels, including drafts, take precedence.
export async function automaticComparisons(answers, prompts, project) {
 const byId=new Map(prompts.map(prompt=>[prompt.id,prompt]));
 const results=new Map();
 await Promise.all(answers.map(async answer=>{
  const score=answer.scoringSuggestion, prompt=byId.get(answer.promptId);
  if(!score||score.version!=='head-to-head-v2'||answer.h2hOutcome||prompt?.group!=='Comparison'||answer.status!=='Captured')return;
  if(['competitor','feature','subjectProduct'].some(key=>{
   const current=answer[key]||prompt[key];
   return current&&current!==score.pair?.[key];
  }))return;
  if(await currentSuggestion(answer,prompt,project)){
   results.set(answer,{...answer,h2hOutcome:score.outcome,h2hCompetitor:score.competitor,automaticVerdict:true});
  }
 }));
 return results;
}
