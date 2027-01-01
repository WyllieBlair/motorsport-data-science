// The alarm rules, kept apart from the page so that a test can check them against Python.
export const ENOUGH = 10; // recordings that must be left for an alarm to be in time

// `highs` lists every recording at which the score has been higher, five times in a row, than ever before.
export function alarm(highs, limit) {
  const hit = highs.find(([, value]) => value > limit);
  return hit ? { at: hit[0], left: hit[2] } : null;
}

export function verdict(found, recordings) {
  if (!found || recordings - found.at < ENOUGH) return 'late';
  return found.at < recordings / 2 ? 'early' : 'useful';
}

export function judge(bearings, method, limit) {
  return bearings.map(b => { const found = alarm(b.methods[method].highs, limit); return { b, found, verdict: verdict(found, b.recordings) }; });
}
