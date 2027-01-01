# AI that plays out a race

**Question:** Can an AI learn how a race unfolds from lap times alone?

**Answer:** Mostly, yes. Trained on every F1 lap from 1996 to 2024, it was 1.5 places out on average for cars that finished in 2025 and 2026, against 2.0 for assuming the running order stays the same. It also came to track safety cars, which nobody had told it about.

![The race futures page, showing where Lando Norris finishes in 200 simulated races with two different pit stops](../../docs/assets/race-futures.png)

[Pause a race and play out its futures](../../docs/race-futures/index.html).

## Why it matters

A strategist choosing when to stop is choosing between two spreads of results, not two numbers. One call can be better on average and still have the worse bad day. To see that, you need a way to play the race out many times, with everything that could go wrong in it.

The usual way is a simulator with rules written by hand: so much tyre degradation, so much time lost in the pits, such a chance of a safety car. I have built [one of those](../23-control-room/README.md). This project asks whether a model can learn the rules by itself.

## How it plays a race

A chatbot writes a sentence by guessing the next word, adding it, and guessing again. This model does the same with laps. Going into each lap it looks at every car's race so far, then works down the running order. For each car it decides three things in turn:

1. Does it carry on, go into the pits or retire?
2. Does it finish the lap ahead of the car in front?
3. How long does the lap take?

Each answer is drawn at random from the chances the model gives, so the next car knows what the cars ahead have just done. Play that to the flag and you have one possible race. Play it 100 times and you have the spread.

It is given lap times, pit stops, retirements, the grid, qualifying times, recent results and the circuit. It is never told about tyres, safety cars, weather or who is driving.

Inside, it is a small transformer with 749,000 weights. Attention runs along each car's own history, then across the cars on the same lap, and two more layers write the lap in running order. It learned from 589,000 laps in 544 races, with recent seasons counting for more.

## How good are its forecasts?

I fixed every setting on 2023 and 2024, trained the final model, and then ran the test on all 47 races of 2025 and 2026 once.

![Average places out for the model and the running order, from four points in the race](../../docs/assets/race-transformer-scores.png "Shorter bars are better. Each pair is one point in the race, and only cars that finished are counted.")

It beat the running order in 45 of the 47 races, by 0.46 places a car (95% interval 0.38 to 0.54). The usual score for a forecast of places is the rank probability score. It marks the whole spread, by comparing the chance given to each place or better with what happened. Lower is better, and a single certain guess scores its places out. Over all 3,641 forecasts, including cars that retired, the model scored 1.47 and the running order 2.34. Some of that gap comes from admitting doubt, which the running order can't do.

Its chances also mean roughly what they say:

![How often podium and points finishes happened, against the chance the model gave](../../docs/assets/race-transformer-trust.png "A point on the dashed line means the model's chance was exactly right. Above it, the result happened more often than the model said.")

The harder comparison is with my own hand-built tools, which are told the tyre type and age. I scored them on the same cars at the same moments:

| Forecast | This model | Hand-built tool | Assuming nothing changes |
|---|---|---|---|
| Finishing place, 1,925 forecasts in 36 dry races | 1.30 out | 1.35, control room | 1.79 |
| Place a lap after a pit stop, 844 stops | 0.61 out | 0.87, pit wall page | 2.17 |

On finishing places the two are level: the gap of 0.05 could be luck (interval -0.03 to 0.13). It also depends on how a forecast is boiled down to one number. That row uses the middle of the model's futures. Its average is pulled down by the futures where the car breaks down, and scores 1.50, behind the control room. On pit stops it is clearly better, without ever seeing a tyre.

For the last column, the pit stop row assumes the usual drop in places.

## Judging a pit stop by its risk

On the [race futures page](../../docs/race-futures/index.html) you pick the lap for a driver's stop. The model plays the rest of the race 100 times with it, and 100 times with the stop the team made, using the same random draws. Every simulated race is a small square above the place it ended in, so the shape of the pile shows the risk. Pressing a column plays one of its races.

Under the chart are the numbers behind it:

- the likely range, which held the real result 87% of the time when it was meant to hold 80%
- the average of the worst one in ten
- how each choice does in futures where a safety car or something similar slows the field, and in the rest

The model decides everything else, including how rivals respond and when the car stops again.

## Did it work out what a safety car is?

Nobody told the model that safety cars exist. To find out whether it noticed them, I looked at the numbers it works with inside and tested whether a simple straight-line rule could read "the safety car is out" from them. The rule learned from 2015 to 2024 and was scored on 2025 and 2026.

| What the rule could read | Safety car laps found | Right when it said so |
|---|---|---|
| The trained model | 78% | 81% |
| The same network before training | 52% | 76% |
| Only how fast the field is going | 42% | 61% |

The untrained network is the check that matters, because even random sums of lap times carry some of the signal. Training added a lot on top. One single number inside the model follows the safety car closely by itself:

![One number inside the model during the 2025 Azerbaijan Grand Prix, jumping while the safety car is out](../../docs/assets/race-transformer-safety-car.png "The grey band is when the safety car was out. The race is the middle one by how well the number did, among races with a safety car.")

I picked that number on the earlier seasons. On the later ones it ranked a safety car lap above a normal one 97% of the time.

## What went wrong

### Its races were too lively

Cars in simulated races swapped places nearly twice as often as in real ones on quiet laps. I first gave the model a separate decision about passing. It got single laps right: with a gap of one to two seconds it said 0.9%, and 0.9% of real cars passed. In its own races that same gap led to a pass 2.5% of the time.

So the fault was in how small oddities build up. One strange lap makes the next one stranger. Chatbots have the same problem, and the same fix helped: leave out the least likely lap times when drawing. It is better, not solved.

### It could see the future

The first simulator let a car look at laps that had not happened yet when a race was started part way through. A test caught it. The test plays a race, reads it back as if it were real, and checks that both give the same chances.

### The browser disagreed with Python

The page runs its own copy of the model, written in JavaScript. On an invented race its total was slightly off. The JavaScript was right: my Python code was telling the model that 2023 was a season it had never seen, rather than treating it like the last one it knew. Fixing that corrected every simulation.

## Limits

- Safety cars are too rare in its races. The field slowed in 87% of real races and 54% of simulated ones. That count includes rain and red flags.
- A stop behind a slow field really costs about 3.5 seconds less than usual. In the model's races it saves almost nothing, so it undersells stopping under a safety car.
- It knows little about how pit stops differ between circuits. Its typical cost was 1.6 seconds out for a race.
- Places still change hands too often, by about a third over a whole race.
- It learned from calls that teams chose to make. Ask it about a stop no team would try, and it is guessing.
- Places are those on the road. Time penalties added after the flag are not counted, except in the comparison with the control room.
- 2025 and 2026 have now been used as the test. A changed model needs 2027 races.

## Next steps

- Tell it the tyres. OpenF1 has them from 2023, so the older seasons would have to be marked as unknown.
- Train it on its own simulated laps as well, so that it learns to recover from an odd one.
- Let a second model learn when to stop by racing inside this one.

## Sources

- [Jolpica F1](https://github.com/jolpica/jolpica-f1): lap times since 1996, pit stops since 2011, results and qualifying (CC BY-NC-SA 4.0). I worked out the stops before 2011 from slow laps, with a model that was right 91% of the time and found 82% of known stops.
- [OpenF1](https://openf1.org): the races on the interactive page.
- [RaceData](https://huggingface.co/datasets/tracinginsights/RaceData): when safety cars were out, used only to look inside the model (CC BY-NC-SA 4.0).
- Ekstrøm and others, [Evaluating one-shot tournament predictions](https://arxiv.org/abs/1912.07364): the rank probability score. I add it up over the places and don't divide by their number, so it reads in places.
- Philion and others, [Trajeglish: traffic modeling as next-token prediction](https://arxiv.org/abs/2312.04535): the same idea for cars on a road.
- Holtzman and others, [The curious case of neural text degeneration](https://arxiv.org/abs/1904.09751): leaving out the least likely choices.
- Li and others, [Emergent world representations](https://arxiv.org/abs/2210.13382): reading what a model has worked out from the numbers inside it.

## Reproduce it

Install the repo as described in the [main README](../../README.md), with `pip install -e ".[dev,races]"`, and build the results database with `python ../01-results-database/run.py`. Then from this folder:

```bash
python train.py --name final --until 2024 --check --recent 0.7 --dropout 0.15 --leader 2 --passing 1 --epochs 31
python evaluate.py --name final --years 2025 2026 --copies 100 --save test
python stop_test.py --name final --years 2025 2026 --save stops
python stop_cost.py --name final --years 2025 2026 --save stop-cost
python look_inside.py --name final --fit 2015 2024 --years 2025 2026 --save safety-car
python prerace.py && python export.py --name final
python against_control_room.py && python charts.py
```

Training takes about 25 minutes on four processor cores, and the first test about 10. The race data and model are in [`unfold.py`](../../src/racelab/unfold.py) and [`unfold_model.py`](../../src/racelab/unfold_model.py).
