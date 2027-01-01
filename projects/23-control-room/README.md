# Race strategy control room

Lap 18 of the 2025 Japanese Grand Prix. You are running Lando Norris's race: stop now, or wait?

**In short:** You take over a driver in a real race and make the pit stop calls. The control room learns the tyres as the race goes on and races each option to the flag 300 times. In 40 dry races from 2025 and 2026, its forecast of where each car would finish was 1.4 places out on average, against 1.8 for assuming the running order stays the same.

![The control room during the 2025 Japanese Grand Prix](../../docs/assets/control-room.png)

[Take over a race](../../docs/control-room/index.html), [replay one from the pit wall](../../docs/pit-wall/index.html), [compare plans before the start](../../docs/simulator/index.html) or [weigh one stop against two](../../docs/stops/index.html).

## The strategist's job

A race strategist makes the same few decisions every weekend, with incomplete information: how many stops to plan, when to make them, whether to go before a rival, and what to do when the safety car comes out. Each one is small enough to measure. Together they decide a race.

## Results

I took the job one question at a time and tested each answer on real races where I could.

| Decision | What I found | Tested on |
|---|---|---|
| How will the race end from here? | 1.4 places out on average, against 1.8 for the running order | 40 dry races, 2025 and 2026 |
| Where would a stop put the car? | 1.02 places out, against 2.2 for assuming the usual drop | 896 green flag stops, 2025 and 2026 |
| What is stopping before a rival worth? | About 1.0 second, plus 1.3 for each further lap the rival waits | 220 exchanges, 2025 and 2026 |
| How many stops should we plan? | The usual number in 27 of 40 races, against 23 for copying the last race there | 40 dry races, 2025 and 2026 |
| When should a 24-hour car stop under caution? | Once 30% of the fuel is used, which saves about 4 minutes | 1,000 simulated races, no real ones |

The pieces feed each other. The value of an undercut goes into the pit wall's forecasts. The control room then takes its running order, gaps and cost of a stop from the pit wall and its overtaking from the simulator, and adds a tyre model that learns during the race.

The clearest lesson is where a model stops helping. Early in a race the control room beats the running order easily. With a quarter of the race left, counting who still has to stop does about as well.

## Making the calls during a race

You take over any car that finished on the lead lap of a dry 2025 or 2026 Grand Prix, from lap 3. Each lap you stay out or stop for softs, mediums or hards. At the flag, the debrief compares your stints with the team's and shows what each call was expected to cost.

1. Live tyre model. A Bayesian regression explains every clean lap so far by fuel, tyre type, tyre age, driver and running close behind another car. It starts from what 2023 and 2024 showed about the circuit, then moves as laps come in. It also says how unsure it is.
2. Rivals. Each is given likely plans from the same tyre model, with random differences in the number and timing of stops.
3. The rest of the race. Each simulated race draws one possible truth about tyres and pace, then runs the field lap by lap with overtaking, safety cars and retirements. Every option meets the same luck.
4. Your car. Until your calls differ from the team's, you are in the real race. After that a stand-in drives: each lap is the driver's real one with the difference in tyres added or removed.

Average number of places out, for forecasts made at three points of each race:

| Point in the race | Control room | Running order | Running order, with stops still owed | Without learning during the race | In the 80% range | Rank probability score |
|---|---|---|---|---|---|---|
| A quarter through | 1.71 | 2.36 | 2.32 | 1.91 | 85% | 1.24 |
| Half way | 1.38 | 1.88 | 1.83 | 1.56 | 85% | 1.01 |
| Three quarters through | 0.99 | 1.13 | 1.03 | 1.14 | 85% | 0.73 |
| All | 1.36 | 1.78 | 1.72 | 1.54 | 85% | 0.99 |

The rank probability score marks the whole spread of a forecast and not only its average. It compares the chance given to each place or better with what happened. Lower is better. A single certain guess scores its places out, so the running order scores 1.78 against the control room's 0.99. Some of that gap comes from admitting doubt, which the running order can't do.

It beat the running order in 36 of 40 races, by 0.41 places a car (95% interval 0.31 to 0.53). Its chances roughly mean what they say: cars given a 70% to 90% chance of a podium got one 83% of the time. It expects slightly too many stops, 0.80 more a car against 0.71 in reality.

The stand-in for your car is believable. Given the team's own stops in 451 real drives, its finish time was typically 3.7 seconds out, and its place was within one in 71%. That is a kind test, because most of its laps are real ones.

Before 508 real green flag stops, the team's choice was within a quarter of a place of the model's best option 60% of the time. That doesn't show who was right.

[Full notes and code](live-race).

## Would knowing when rivals stop help?

The [pit stop model](../20-pit-stop-prediction/README.md) is better than the control room at seeing a stop coming, so I joined them. It now sets each car's chance of stopping in the next three laps. I also let a car close to one that stops answer on the next lap. In 2023 and 2024 the car in front did so 22% of the time and the car behind 12%, against 3% when nobody close had stopped.

I tested this on 36 dry races from 2023 and 2024, each season forecast from the other:

| Version | Places out at the flag | Chance of a stop within three laps | Error in that chance (Brier score) |
|---|---|---|---|
| Current | 1.44 | says 21% | 0.118 |
| With the pit stop model | 1.44 | says 12% | 0.072 |
| With rivals that answer | 1.44 | says 21% | 0.118 |
| Both | 1.45 | says 12% | 0.072 |
| What happened | | 10% | |

It knows much better who is about to stop, and by the flag that makes no difference. The current version cried wolf twice as often as it should. Fixing that left the finishing order no better (0.01 places worse, 95% interval 0.03 worse to 0.004 better). Nearly every car stops sooner or later, so moving a stop by a few laps changes little by the end.

So the page still runs the current version. [Full notes and code](live-race).

## Why there are no 2027 forecasts yet

Every race up to 2026 has been used to build or test these models, so only new races would be a fair test. I froze the models and wrote [the scripts](forecasts) to forecast and score 2027 races, then put it on hold. The models leave out too much that decides a real weekend, such as weather, car upgrades and team orders.

## Where would a stop put the car?

A strategist has to answer this before calling any stop. The [pit wall dashboard](../../docs/pit-wall/index.html) answers it for any driver on any lap of a 2025 or 2026 race.

![The dashboard on lap 18 of the 2025 Japanese Grand Prix](../../docs/assets/pit-wall.png)

It rebuilds the order and gaps from line crossing times, works out what a stop costs in this race, gives each rival a chance of stopping on the same lap, then counts the cars likely to be in front. It also shows the undercut chance, traffic, penalties still to serve and the same stop under a safety car.

| Stops | Number | Forecast, places out | Usual drop, places out | Within one place | In the 80% range |
|---|---|---|---|---|---|
| Green flag, 2025 | 505 | 1.12 | 2.55 | 78% | 80% |
| Green flag, 2026 | 391 | 0.88 | 1.78 | 84% | 83% |
| Green flag, a lap or more down | 90 | 0.52 | 1.21 | 94% | 88% |
| Safety car | 99 | 1.41 | 1.97 | 66% | 70% |
| Virtual safety car | 99 | 1.03 | 2.04 | 78% | 84% |

Safety cars are the weak spot. Teams tend to stop together or not at all, and the model treats each one separately.

[Full notes and code](pit-wall).

## What is stopping first worth?

Passing on track is hard, so teams try to pass in the pits. A car on fresh tyres can gain enough while its rival stays out to be in front once both have stopped. This is an undercut.

![Seconds gained by stopping first, against the laps the rival waited](../../docs/assets/undercut-gain.png "Each dot is one pair of pit stops. Higher means that stopping first gained more.")

The chance that the car behind comes out ahead, from 2023 and 2024 races:

| Gap before the stop | Before the rival answers | If it answers 1 lap later | 2 laps later | 3 laps later |
|---|---|---|---|---|
| 0.5 s | 85% | 75% | 84% | 90% |
| 1.0 s | 75% | 62% | 73% | 83% |
| 2.0 s | 46% | 32% | 45% | 58% |
| 3.0 s | 19% | 12% | 19% | 29% |

The first column is what a team can know when it decides. Just over half of rivals answered on the next lap. Staying out longer than the rival did not pay on average.

On 2025 and 2026 races the model had not seen, its error in the seconds gained was 2.33, against 2.87 for one average per circuit. For whether an undercut worked, its Brier score was 0.179 once the rival's answer was known and 0.201 before, against 0.248 for always giving the past success rate. Lower is better.

![How often undercuts worked, against the model's chance, by gap](../../docs/assets/undercut-success.png "Where the two bars match, the model's chance was right.")

[Full notes and code](undercut).

## Which plan should we start with?

The [strategy simulator](../../docs/simulator/index.html) runs the whole field lap by lap, 1,000 times for each pit plan, to show the range of finishing places a plan leads to.

![Three pit plans compared for one driver](../../docs/assets/strategy-simulator.png)

What helped most was not a better tyre or overtaking model, but knowing who is quick. Qualifying is one lap on low fuel, so I added each driver's race pace from earlier that season. Average places out, among the cars that finished:

| Version | 22 new races | 18 races at the usual circuits | Usual number of stops, all 40 |
|---|---|---|---|
| Qualifying only | 2.46 | 1.93 | 27 |
| **With recent form** | **2.25** | **1.75** | **27** |
| Form and measured overtaking | 2.21 | 1.77 | 29 |
| Starting grid | 2.41 | 1.95 | |
| Same stops as the last race there | | | 23 |

It beats the grid only slightly. The gain was 0.16 places on the new races, but the interval (-0.03 to 0.34) includes no gain. Over all 40 it was 0.17 (0.04 to 0.31).

Long runs in practice did not help, and got no weight in the best mix in any of three seasons. Teams don't say how much fuel they carry. A late drop in tyre grip did not help either. Measured overtaking made things worse until recent form was added, and still adds nothing clear.

**One stop or two?** A [second page](../../docs/stops/index.html) lets you set the tyre degradation, the lap and the gaps around you. As a yes or no answer it barely beats always saying one stop: 25 right against 24, over 39 races. What it adds is how sure to be. When it gave two stops under a 20% chance, 10 of 12 races were one-stops.

[Full notes and code](simulator).

## What if the race lasts 24 hours?

In endurance racing the big question is what to do when the field slows behind the safety car. A stop then costs less, but going too early wastes a stop and waiting too long wastes the caution.

![Seconds saved over 24 hours, by how much fuel is used before a caution stop](../../docs/assets/endurance-strategy.png "Taller is better. Blue marks the best rule: stop under caution once 30% of the tank is used.")

I modelled a top-class car at the Rolex 24 at Daytona and used dynamic programming to find the best possible policy. Then I looked for a rule a person could use:

| Plan | Seconds saved | Stops | Stops under caution |
|---|---|---|---|
| Best possible policy | 268 | 27.8 | 11.8 |
| Caution stop from 30% used | 262 | 28.1 | 12.1 |
| Caution stop from 50% used | 245 | 25.7 | 8.9 |
| Caution stop from 80% used | 131 | 23.6 | 4.2 |
| Ignore cautions | 0 | 23.1 | 1.2 |

Changing the assumptions one at a time, the best share of fuel stayed between 20% and 50%. The saving moved much more, from 130 to 383 seconds. Short fills added only about 4 seconds.

**Drivers.** A fixed rota of four stints in a row fits the limit of four hours in six on paper, but broke it in 31% of simulated races.

This part has not been checked against real races. IMSA's terms restrict using its timing data, so it rests on published summary figures and some assumed costs.

[Full notes, inputs and code](endurance).

## Putting the pieces together

Each question above was its own project first, with its own test. The control room came last and joins them. The browser and the backtest run the same file, so the version I tested is the version you see.

Every plan meets the same safety cars and retirements, so the difference between two of them comes from the plans. A replay can easily peek at the future, so tests rewrite the rest of the race and check that the advice stays the same.

Settings came from 2023 and 2024, then were tried on 2025 and 2026. Several parts reused those later races, so they are new to each model but not to me.

## What went wrong

### The upgrades made the simulator worse

A late drop in tyre grip and measured overtaking were meant to make it more realistic. On ten 2025 races, the version with both was 2.27 places out, against 2.09 without. The cars were in the wrong order of speed, so easier passing just moved them to the wrong places faster. Adding each driver's recent race pace fixed the cause.

### It assumed nobody else would stop

The first pit wall moved one car and held the rest still. When rivals stopped on the same lap, the real place was 1.3 better than forecast on average. Each rival now has its own chance of stopping.

### Stops that were not stops

The timing source records a trip through the pit lane as a stop even when the car keeps its tyres. In Montreal in 2025 and Baku in 2026, the whole field was sent through behind a safety car. Leaving those out moved the pit wall's error from 0.99 to 1.02 places. It is a slightly worse score, and the right one.

### The undercut model was too hopeful about big gaps

It worked out the chance of success from the average gain and its scatter. For gaps over two seconds it said 37%, when only 24% worked. I replaced it with a model fitted directly to whether each attempt worked.

### The stand-in car got stuck

At first it could pass only if it was quicker by a fixed amount, so it sat behind slower cars and finished about 5 seconds too slow. I now add up the chance of passing lap by lap. The typical error is 3.7 seconds, with no lean either way.

### It ruled out what teams really did

The model may not plan a stint longer than anyone has managed. At some circuits the longest stint in 2023 and 2024 was short, so one-stop plans were banned. I noticed when it would not consider one at Suzuka in 2025. I fixed that after the first test. It moved the error from 1.39 to 1.36 places, so treat it as a repair rather than a proven gain.

The notes for each part list the rest.

## Limits

- Rivals don't react to you. They drive the race they really drove. A real rival would answer your stop.
- It only covers dry races. Weather, red flags and team orders are left out.
- Tyre degradation is a straight line, and every new set is treated as fresh. The data doesn't show which sets a team had left.
- It knows only the usual tyre rule, at least two types in a dry race. Two 2025 races were stricter: [Monte Carlo required three sets](https://www.formula1.com/en/latest/article.explained-what-is-the-new-two-stop-rule-for-the-monaco-grand-prix-and-how.1qropbdmR05S3BqgYsHtpE.html), and [Lusail allowed no set more than 25 laps](https://www.williamsf1.com/articles/307a7087-7f0c-48ef-be67-a3cb8112c68d/the-qatar-gp-25-lap-tyre-limit-explained). The control room lets you break both.
- Safety cars are an average chance, the same at every circuit. The simulator assumes that each lasts four laps and halves the cost of a stop. Real ones since 2023 lasted a median of 4 laps, and a stop under one cost 55% of the usual time.
- Teams choose when to stop, so the undercut results are not a fair sample. One exchange is typically 1.6 seconds away from the prediction.
- It replays past races. OpenF1 closes free access while a session is running.
- Nobody has tested the screens with users, so nothing here shows that they help anyone decide.

## Next steps

- Take in more of what decides a race, starting with weather, before [forecasting new ones](#why-there-are-no-2027-forecasts-yet).
- Let the model run every car to the flag and count how often its calls beat the team's.

## Sources

- [OpenF1](https://openf1.org/docs): timing, tyres and car data, sampled about 3.7 times a second, from 2023 on.
- Heilmeier and others, [Application of Monte Carlo Methods to Consider Probabilistic Effects in a Race Simulation](https://www.mdpi.com/2076-3417/10/12/4229) (2020): the published approach closest to this simulator.
- Heilmeier and others, [Virtual Strategy Engineer](https://www.mdpi.com/2076-3417/10/21/7805) (2020): neural networks that make pit stop decisions, trained on F1 timing data.
- [Rolex 24 race summaries, tyre and fuel figures](endurance/README.md#inputs): each input to the 24-hour model, with its source or marked as assumed.
- [IMSA terms of use](https://www.imsa.com/terms-of-use/): why no IMSA timing is used.

## Reproduce it

Install the repo as described in the [main README](../../README.md). You also need [Node](https://nodejs.org) 22 or later. Then, from this folder:

```bash
python pit-wall/fetch.py       # four seasons, about 20 minutes the first time
python undercut/run.py
node pit-wall/run.mjs
python simulator/run.py        # about 15 minutes
python simulator/stops_model.py
python endurance/run.py        # downloads nothing
python -m racelab.timing --export   # the checked timing store, about 15 minutes more
node live-race/run.mjs
python live-race/chances.py
node live-race/join.mjs
```

Each part's notes explain its options and list its result files. Timing data comes from [OpenF1](https://openf1.org).
