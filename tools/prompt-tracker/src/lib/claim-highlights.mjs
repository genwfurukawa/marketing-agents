// A saved quote can identify an answer passage only when the match is unambiguous.
export function claimHighlights(text, signals) {
  const spans = [];
  for (const {quote, polarity} of signals) {
    if (!quote) continue;
    const start = text.indexOf(quote);
    if (start < 0 || text.indexOf(quote, start + 1) >= 0) continue;
    spans.push({start, end: start + quote.length, polarity});
  }
  return spans.filter(span => !spans.some(other =>
    other !== span && other.start < span.end && span.start < other.end
  )).sort((a, b) => a.start - b.start);
}
