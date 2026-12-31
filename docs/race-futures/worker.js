// Plays futures away from the page, so that it stays quick to use.
import { Player, readModel } from './engine.js';
import { follow } from './futures.js';

let model, player, job;
addEventListener('message', async ({ data }) => {
  if (data.weights) { model = readModel(data.weights); return; }
  job = data.job;
  const { race, start, column, plans, seeds } = data;
  player = new Player(model, race, start);
  for (const seed of seeds) {
    for (const [plan, call] of plans.entries()) {
      const played = player.play(seed, { calls: call ? { [column]: call } : {} });
      postMessage({ job, plan, seed, ...follow(played, race, start, column), end: played.end, event: played.event, stopped: played.out });
    }
    await new Promise(done => setTimeout(done)); // lets a newer request in
    if (job !== data.job) return;
  }
});
