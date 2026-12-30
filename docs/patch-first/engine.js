// The sums behind the page, kept apart from it so they can be tested.

export const PICKS = 3;

/** How many of the chosen ones were attacked. */
export const hits = (round, chosen) => chosen.filter(i => round.items[i].attacked).length;

/** A method's own three picks: the highest scores, with ties going to the first shown. */
export function picksOf(round, method) {
  return round.items.map((item, i) => [item.scores[method], i]).sort((a, b) => b[0] - a[0] || a[1] - b[1]).slice(0, PICKS).map(([, i]) => i);
}

/** The share found at any number of fixes, on a straight line between the saved points. */
export function shareAt(curve, method, fixes) {
  const { steps } = curve, values = curve.methods[method];
  if (fixes <= steps[0]) return values[0] * fixes / steps[0];
  const i = steps.findIndex(s => s >= fixes);
  if (i < 0) return values.at(-1);
  return values[i - 1] + (values[i] - values[i - 1]) * (fixes - steps[i - 1]) / (steps[i] - steps[i - 1]);
}

/** The slider moves in even steps of size, so small teams get as much of it as large ones. */
export const fixesAt = (position, top) => {
  const n = 10 * (top / 10) ** (position / 100), unit = 10 ** Math.max(1, Math.floor(Math.log10(n)) - 1);
  return Math.min(top, Math.round(n / unit) * unit);
};
