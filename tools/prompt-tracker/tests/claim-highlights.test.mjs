import test from 'node:test';
import assert from 'node:assert/strict';
import {claimHighlights} from '../src/lib/claim-highlights.mjs';

test('binds both sentiment labels to exact, distinct phrases in reading order', () => {
  const text = 'Über offers exports but lacks offline access.';
  const signals = [{quote:'lacks offline access',polarity:'negative'}, {quote:'offers exports',polarity:'positive'}];
  const spans = claimHighlights(text, signals);
  assert.deepEqual(spans.map(({start,end,polarity})=>[text.slice(start,end),polarity]),
    [['offers exports','positive'],['lacks offline access','negative']]);
});

test('skips missing, ambiguous and overlapping quotes without suppressing distinct quotes', () => {
  const signals = ['aa','missing','fast','fast setup','low cost'].map(quote=>({quote,polarity:'positive'}));
  const text = 'aaa fast setup and low cost';
  assert.deepEqual(claimHighlights(text, signals).map(s=>text.slice(s.start,s.end)), ['low cost']);
});
