// Plays futures away from the page, so that it stays quick to use.
import { Player, readModel } from './engine.js';
import { follow } from './futures.js';

let model, job;
addEventListener('message', async ({ data }) => {
  if (data.weights) { model = readModel(data.weights); return; }
  job = data.job;
  const { scene, race, start, column, todo } = data, player = new Player(model, race, start);
  for (const [seed, call] of todo) {
    const played = player.play(seed, { calls: call ? { [column]: call } : {} });
    postMessage({ scene, call, seed, ...follow(played, race, start, column), end: played.end, event: played.event });
    await new Promise(done => setTimeout(done)); // lets a newer request in
    if (job !== data.job) return;
  }
});
