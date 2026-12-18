import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {comparisonMetrics,currentSuggestion} from '../src/lib/head-to-head.mjs';

test('head-to-head denominator includes ties and excludes unreviewed, missing, discovery and not-compared',()=>{
 const prompts=[{id:'c',group:'Comparison'},{id:'d',group:'Discovery'}];
 const row={promptId:'c',status:'Captured',assessmentReviewed:true,h2hCompetitor:'Rival',date:'2026-11-09',engine:'ChatGPT'};
 const stats=comparisonMetrics(['we_win','competitor_wins','tie','not_compared'].map(h2hOutcome=>({...row,h2hOutcome})).concat([
  {...row,h2hOutcome:'we_win',assessmentReviewed:false},{...row,h2hOutcome:'we_win',status:'Error'},
  {...row,h2hOutcome:'we_win',promptId:'d'},{...row,h2hOutcome:undefined}] ),prompts);
 assert.equal(stats.winRate,33);assert.equal(stats.decided,3);assert.equal(stats.notCompared,1);assert.equal(stats.competitors[0].wins,1);
 assert.equal(comparisonMetrics([{...row,h2hOutcome:'not_compared'}],prompts).winRate,null);
});

test('weeks normalize offset timestamps to UTC rather than the local calendar',()=>{
 const base={promptId:'c',status:'Captured',assessmentReviewed:true,h2hCompetitor:'Rival',h2hOutcome:'we_win'};
 const stats=comparisonMetrics([{...base,date:'2026-11-09T00:30:00+02:00'},{...base,date:'2026-11-09T00:30:00Z'}],[{id:'c',group:'Comparison'}]);
 assert.deepEqual(stats.weeks.map(w=>w.week),['2026-11-02','2026-11-09']);
});

test('suggestions are stale after answer edits, prompt changes or competitor removal',async()=>{
 const project={name:'Client',competitors:['Rival']},prompt={version:1,text:'Compare?'},text='An answer';
 const answer={text,scoringSuggestion:{version:'head-to-head-v1',subject:'Client',competitor:'Rival',promptVersion:1,promptText:'Compare?',textHash:createHash('sha256').update(text).digest('hex')}};
 assert.equal(await currentSuggestion(answer,prompt,project),true);
 assert.equal(await currentSuggestion({...answer,text:'Changed'},prompt,project),false);
 assert.equal(await currentSuggestion(answer,{...prompt,version:2},project),false);
 assert.equal(await currentSuggestion(answer,prompt,{...project,competitors:[]}),false);
});

test('report keeps routes separate and counts held answers only as awaiting review', async () => {
 const {comparisonReport}=await import('../src/lib/head-to-head.mjs');
 const base={promptId:'p',status:'Captured',engine:'ChatGPT',collection:'API',date:'2026-11-09',h2hCompetitor:'Other',h2hOutcome:'tie'};
 const report=comparisonReport([{...base,assessmentReviewed:true},{...base,collection:'Consumer UI',assessmentReviewed:false}], [{id:'p',group:'Comparison'}]);
 assert.match(report,/API[^\n]*\n0 wins, 0 losses, 1 ties, 0 not compared; 0 awaiting/);
 assert.match(report,/Consumer UI[^\n]*\n0 wins, 0 losses, 0 ties, 0 not compared; 1 awaiting/);
});

test('fresh automated verdict enters totals once and manual labels take precedence',async()=>{
 const {automaticComparisons}=await import('../src/lib/head-to-head.mjs');
 const project={name:'Client',competitors:['Rival']},prompt={id:'q',group:'Comparison',version:1,text:'Compare?'};
 const row={text:'Answer',promptId:'q',status:'Captured',date:'2026-12-18',assessmentReviewed:false,
  scoringSuggestion:{version:'head-to-head-v2',subject:'Client',competitor:'Rival',outcome:'tie',promptVersion:1,promptText:prompt.text,textHash:createHash('sha256').update('Answer').digest('hex')}};
 const answers=[row,{...row,text:'Edited'},{...row,h2hOutcome:'we_win',h2hCompetitor:'Rival',assessmentReviewed:true}];
 const auto=await automaticComparisons(answers,[prompt],project);
 const stats=comparisonMetrics(answers.map(a=>auto.get(a)||a),[prompt]);
 assert.deepEqual([stats.automatic,stats.ties,stats.wins,stats.awaitingReview],[1,1,1,1]);
});
