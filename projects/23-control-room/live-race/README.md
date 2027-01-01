# Strategy control room

_The full notes for one part of [Race strategy control room](../README.md)._

**Question:** could you have run the race better than the team did?

**Answer:** take over a driver and find out. The control room learns the tyres as the race goes on and races each option to the flag 300 times. In 40 dry races from 2025 and 2026, its forecast of where each car would finish was 1.4 places out on average, against 1.8 for assuming the running order stays the same.

![The control room during the 2025 Japanese Grand Prix](../../../docs/assets/control-room.png)

[Take over a race](../../../docs/control-room/index.html).

## Why it matters

This is the job of a race strategist in one screen: decide with incomplete information, keep checking the model against what the tyres are doing, then explain the decision afterwards. It joins up the separate strategy projects on this site and adds the parts they were missing, which are learning during the race and a debrief at the end.

## What you can do

1. **Take over** any car that finished on the lead lap of a dry 2025 or 2026 Grand Prix, from lap 3.
2. **Decide** each lap: stay out, or stop for softs, mediums or hards. "Run to next decision" skips ahead until the flag changes, a car close by stops or the model starts to want a stop, for ten laps at most.
3. **Compare** at the flag: your stints against the team's, the gap between the two races lap by lap, and what each of your calls was expected to cost. The debrief can be downloaded.

## How it works

1. **Live tyre model.** A Bayesian regression explains every clean lap so far by fuel, tyre type, tyre age, driver and running close behind another car. It starts from what 2023 and 2024 showed about the circuit, then moves as laps come in. It also says how unsure it is.
2. **Rivals.** Each rival is given likely plans from the same tyre model, with random differences in the number and timing of stops.
3. **The rest of the race.** Each simulated race draws one possible truth about tyres and pace, then runs the field lap by lap with overtaking, safety cars and retirements. Every option meets the same luck, so the differences come from the plan.
4. **Your car.** Until your calls differ from the team's, you are in the real race. After that a stand-in takes over. Each lap is the driver's real lap with the difference in tyres added or removed, so a quick or poor lap stays quick or poor. Laps when the real car stopped come from the model.

Advice only uses laps finished by that point. A test changes the rest of the race and checks that the advice stays the same.

## How good are the forecasts?

Everything was learned from 36 dry races in 2023 and 2024. Each car was forecast a quarter, half and three quarters of the way through 40 dry races in 2025 and 2026. The table shows the average number of places out.

| Point in the race | Control room | Running order | Running order, with stops still owed | Without learning during the race | In the 80% range | Rank probability score |
|---|---|---|---|---|---|---|
| A quarter through | 1.71 | 2.36 | 2.32 | 1.91 | 85% | 1.24 |
| Half way | 1.38 | 1.88 | 1.83 | 1.56 | 85% | 1.01 |
| Three quarters through | 0.99 | 1.13 | 1.03 | 1.14 | 85% | 0.73 |
| All | 1.36 | 1.78 | 1.72 | 1.54 | 85% | 0.99 |

The rank probability score marks the whole spread of a forecast and not only its average. It compares the chance given to each place or better with what happened. Lower is better. A single certain guess scores its places out, so the running order scores 1.78 against the control room's 0.99. Some of that gap comes from admitting doubt, which the running order can't do.

- **It helps most early on.** Over a whole race it beat the running order in 36 of 40 races, by 0.41 places a car (95% interval 0.31 to 0.53).
- **Late in the race it adds almost nothing.** With a quarter of the race left, counting who still has to stop does about as well.
- **Learning during the race matters.** Ignoring the race's own laps made forecasts 0.18 places worse.
- **Its chances mean what they say, roughly.** Cars given a 70% to 90% chance of a podium got one 83% of the time.
- **It expects too many stops,** 0.80 more a car against 0.71 in reality.

The other strategy projects had already used these seasons, and this one reuses their pit stop costs and overtaking measure, both learned from earlier seasons. So the races are new to this model but not to me.

**One change came after the first test,** to the longest stint the model may plan. It moved the error from 1.39 to 1.36 places on the test races and from 1.41 to 1.42 on the earlier ones, so treat it as a repair rather than a proven gain. The reason is under [Problems I ran into](#problems-i-ran-into).

## Does the pit stop model help?

Not by the flag. [The project page](../README.md#would-knowing-when-rivals-stop-help) has the result. The details:

- **What was joined.** The [pit stop model](../../20-pit-stop-prediction) gives each car's chance of stopping within three laps. In that share of simulated races the car follows its best plan with a stop now. In the rest it follows its best plan with none for three laps.
- **Rivals that answer.** When a car stops under green, a car within 3.5 seconds on tyres at least 8 laps old can bring its own stop forward to the next lap. The chance is the extra share that did so in the other season: 16% to 21% for the car in front, 8% to 9% for the car behind.
- **Kept fair.** The beliefs, the pit stop model and the chance of an answer were all learned from one season and tested on the other. The cost of a stop and of safety cars came from both, for every version alike. Every version meets the same luck.
- **By point in the race,** places out for the current version and both changes together: 1.87 and 1.87 at a quarter, 1.41 and 1.43 at half way, 1.03 and 1.03 at three quarters.

The error in the chance of a stop fell from 0.118 to 0.072. Saying 10% for every car, the real rate, would score 0.088, so the current version was worse than that at timing. It gives every car a plan, but a plan is a poor guide to the exact lap.

## How good is the stand-in?

I gave the stand-in the team's own stops in 451 real drives and compared it with what happened. Its finish time was typically 3.7 seconds out, with no lean either way. It took the same place in 51% of drives, and was within one in 71%.

That is a kind test, because most of its laps are real laps. A plan very different from the team's will be less certain.

## Does it agree with the teams?

Before 508 real green flag stops, the team's choice was within a quarter of a place of the model's best option 60% of the time. This doesn't show who was right. Teams know about damage, tyre temperatures and rivals' radio messages, and the model doesn't.

## How I built it

1. **Start from the job.** A race strategist decides during the race, keeps watch on rivals and explains the calls afterwards. The page was planned around those three things.
2. **Build on what was tested.** The order, gaps and cost of a stop come from the pit wall dashboard. Overtaking and pit costs come from earlier projects too. New here are the tyre model that learns, the stand-in car and the debrief.
3. **Choose a model that can learn in the browser.** A Bayesian regression can be refitted after every lap in a moment, and it says how unsure it is. That doubt then feeds the simulated races.
4. **One engine, two uses.** The page and the test over 40 races run the same file.
5. **Test the parts.** The tests check that the model finds a known degradation rate, that faster degradation asks for more stops, and that copying the team's calls gives back the real race.

## Problems I ran into

### The stand-in car got stuck

Once you make a different call, a stand-in has to drive your race. In the first version it could pass only if it was quicker by a fixed amount, so it sat behind slower cars and finished about 5 seconds too slow. A real driver gets a chance every lap. I now add up those chances lap by lap, and the car goes past once it would more likely than not have managed it. The typical error is 3.7 seconds, with no lean either way.

### It ruled out what teams really did

The model may not plan a stint longer than anyone has managed. At some circuits the longest stint in 2023 and 2024 was short, so one-stop plans were banned. I noticed when it would not consider one at Suzuka in 2025. The limit is now a long stint anywhere, if that is longer.

### Closing a leak from the future

The dashboard code I built on worked out the usual lap time from the whole race. There it mainly helps tell which cars are still running, but advice on lap 10 must not know about lap 50. Here it is worked out from the laps finished so far, and a test changes the rest of the race to check that the advice stays the same.

### Late in the race it adds little

A complicated model should beat a simple count everywhere. This one does not. With a quarter of the race left, counting who still has to stop does about as well. I left that comparison in the table, because it shows where the model is worth using.

## Limits

- **Rivals don't react to you.** They drive the race they really drove. A real rival would answer your stop.
- **Tyre degradation is a straight line.** The [tyre project](../../04-tyres-and-race-pace/tyre-wear) looked for a sudden late drop and found no clear gain from adding one.
- **Every new set is treated as fresh,** and all three types as available. The data doesn't show which sets a team had left.
- **Dry races only,** and only for cars that finished on the lead lap.
- **Safety cars are an average chance,** the same at every circuit.

## Next steps

- Take in more of what decides a race, starting with weather, before [forecasting new ones](../forecasts).
- Let the model run every car to the flag and count how often its calls beat the team's.

## Reproduce it

Install the repo as described in the [main README](../../../README.md). You also need [Node](https://nodejs.org) 22 or later. From this folder:

```bash
python -m racelab.timing --export
node run.mjs
python chances.py && node join.mjs   # the joined version
```

The first command fills the [checked timing store](../../01-results-database/README.md#lap-by-lap-timing-checked-on-the-way-in), which takes about 30 minutes the first time. The test takes about 30 seconds. The page and the test share [`docs/control-room/engine.js`](../../../docs/control-room/engine.js). Every forecast is in [`results/forecasts.csv`](results/forecasts.csv).
