import test from 'node:test';
import assert from 'node:assert/strict';
import {brandMatcher, discoveryMentions, parseBrandAliases} from '../src/lib/brand-mentions.mjs';

const project = {name:'Acme', competitors:['A+B','North Co'], brandAliases:[
  {brand:'North Co',alias:'NCO'}, {brand:'A+B',alias:'Twin'}, {brand:'Acme',alias:'Twin'},
]};
const prompts = [{id:'d',group:'Discovery',text:'Which tools are suitable?'},{id:'c',group:'Comparison'}];
const answer = {engine:'ChatGPT',collection:'API',promptId:'d',status:'Captured',text:'Acme and ACME, NCO and A+B.'};

test('counts distinct brands in eligible answers within each route', () => {
  const result = discoveryMentions(brandMatcher(project), prompts, [answer,
    {...answer,text:'Acmeology and preNCO. [Guide](https://acme.com) https://nco.co Twin.'},
    {...answer,collection:'Consumer UI',text:'No vendors.'},
    {...answer,status:'Error'}, {...answer,promptId:'c'}, {...answer,promptText:'How does NCO work?'}]);
  assert.equal(result.length,2);
  assert.equal(result[0].captured,2);
  assert.deepEqual([...result[0].counts.values()],[1,1,1]);
  assert.deepEqual([...result[0].ambiguous],['twin']);
  assert.equal(result[1].captured,1);
  assert.deepEqual([...result[1].counts.values()],[0,0,0]);
});

test('validates alias owners and matches literal full Unicode names', () => {
  const p={name:'Café',competitors:['Café Tools'],brandAliases:parseBrandAliases('Café Tools = C.T.', ['Café Tools'])};
  assert.throws(()=>parseBrandAliases('Other = Abs', ['Café']),/tracked brand/);
  const [result]=discoveryMentions(brandMatcher(p),prompts,[{...answer,text:'Café Tools and C.T. See décaféiné.'}]);
  assert.deepEqual([...result.counts.values()],[0,1]);
});

test('daily company rate includes zero-mention days and isolates collection routes', () => {
  const day1 = {...answer, date:'2026-02-01', text:'NCO'};
  const day2 = {...answer, date:'2026-02-02T20:00:00Z'};
  const [api, consumer] = discoveryMentions(brandMatcher(project), prompts, [
    day1, day2, {...day2,text:'NCO'}, {...day2,status:'Error'},
    {...day2,promptText:'Compare Acme'}, {...day2,collection:'Consumer UI'},
  ]);
  assert.deepEqual([...api.days], [
    ['2026-02-01',{captured:1,mentioned:0}], ['2026-02-02',{captured:2,mentioned:1}],
  ]);
  assert.deepEqual([...consumer.days], [['2026-02-02',{captured:1,mentioned:1}]]);
});
