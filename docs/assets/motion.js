// Movement for the interactive pages. It shows what changed, is over in under a second, and stays off for
// visitors whose device asks for less movement.
const still = matchMedia('(prefers-reduced-motion:reduce)'), EASE = 'cubic-bezier(.2,.8,.2,1)';

// Draws a chart from left to right. Use it for new data, not while a slider is being dragged.
export function drawIn(svg, duration = 900) {
  if (still.matches || !svg?.animate) return;
  svg.animate({ clipPath: ['inset(-30px 100% -30px -30px)', 'inset(-30px)'] }, { duration, easing: 'ease-out' });
}

// Redraws a list or chart, then slides everything with a `data-key` from where it was to where it is now.
export function slide(box, redraw, duration = 600) {
  const items = () => [...box.querySelectorAll('[data-key]')].map(e => [e.dataset.key, e, e.getBoundingClientRect()]);
  if (still.matches || !box.clientHeight) return redraw();
  const old = new Map(items().map(([key, , at]) => [key, at]));
  redraw();
  for (const [key, e, now] of items()) {
    const was = old.get(key), x = was ? was.left - now.left : 0, y = was ? was.top - now.top : 0;
    if (Math.abs(x) > 0.5 || Math.abs(y) > 0.5) e.animate({ transform: [`translate(${x}px,${y}px)`, 'none'] }, { duration, easing: EASE });
  }
}
