// Count one occurrence per brand per answer. Match visible link labels, not URLs.
function visibleText(text) {
  return String(text || '').normalize('NFKC').toLowerCase()
    .replace(/\]\(https?:\/\/[^)\s]+\)/gu, ']')
    .replace(/https?:\/\/[^\s<>]+/gu, '');
}

export function parseBrandAliases(value, brands) {
  return value.split(/\r?\n/).filter(line => line.trim()).map(line => {
    const parts = line.split('=').map(part => part.trim());
    if (parts.length !== 2 || !parts[1] || !brands.includes(parts[0])) {
      throw Error('Enter one tracked brand = alias per line.');
    }
    return {brand: parts[0], alias: parts[1]};
  });
}

export function brandMatcher(project) {
  if (!project) return null;
  const brands = [...new Set([project.name, ...project.competitors].filter(Boolean))];
  const owners = new Map();
  for (const {brand, alias} of [...brands.map(brand => ({brand, alias: brand})), ...(project.brandAliases || [])]) {
    if (!brands.includes(brand)) continue;
    const key = alias.normalize('NFKC').trim().toLowerCase();
    if (!key) continue;
    if (!owners.has(key)) owners.set(key, new Set());
    owners.get(key).add(brand);
  }
  if (!owners.size) return null;
  const escape = word => word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const terms = [...owners.keys()].sort((a, b) => b.length - a.length).map(escape);
  const pattern = new RegExp('(?<![\\p{L}\\p{M}\\p{N}_])(?:' + terms.join('|') + ')(?![\\p{L}\\p{M}\\p{N}_])', 'gu');
  function match(text) {
    const brandsFound = new Set();
    const ambiguous = new Set();
    for (const token of visibleText(text).matchAll(pattern)) {
      const names = owners.get(token[0]);
      if (names.size === 1) brandsFound.add(names.values().next().value);
      else ambiguous.add(token[0]);
    }
    return {brands: [...brandsFound], ambiguous: [...ambiguous]};
  }
  return {brands, match};
}

export function answerRoute(answer) {
  const search = answer.search && answer.search !== 'Unknown' ? 'Search ' + answer.search.toLowerCase() : 'Search mode unknown';
  return [answer.engine, answer.collection || 'Consumer UI', answer.provider || '', answer.model || '', search];
}

export function discoveryMentions(matcher, prompts, answers) {
  if (!matcher) return [];
  const discovery = new Map(prompts.filter(p => p.group === 'Discovery').map(p => [p.id, p]));
  const cohorts = new Map();
  for (const answer of answers) {
    const prompt = discovery.get(answer.promptId);
    if (!prompt || answer.status !== 'Captured' || !answer.text?.trim()) continue;
    const target = matcher.match(answer.promptText || prompt.text);
    if (target.brands.length || target.ambiguous.length) continue;
    const route = answerRoute(answer);
    const key = JSON.stringify(route);
    if (!cohorts.has(key)) cohorts.set(key, {route, captured:0, counts:new Map(matcher.brands.map(b => [b, 0])), ambiguous:new Set(), days:new Map()});
    const cohort = cohorts.get(key);
    cohort.captured++;
    const result = matcher.match(answer.text);
    const day = answer.date?.slice(0, 10);
    if (day) {
      const daily = cohort.days.get(day) || {captured:0, mentioned:0};
      daily.captured++;
      if (result.brands.includes(matcher.brands[0])) daily.mentioned++;
      cohort.days.set(day, daily);
    }
    for (const alias of result.ambiguous) cohort.ambiguous.add(alias);
    for (const brand of result.brands) cohort.counts.set(brand, cohort.counts.get(brand) + 1);
  }
  return [...cohorts.values()];
}
