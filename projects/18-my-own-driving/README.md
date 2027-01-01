# My own driving

Acque Minerali costs me 0.15 seconds a lap, more than any other corner at Imola.

**In short:** I split 30 of my own laps of Imola into eight corners. The fifth, Acque Minerali, cost the most: 0.15 seconds on average, because I rush into it. On my quickest laps I came off the throttle later there, touched the brake more lightly the first time and got back to full throttle sooner. The car has a pattern too: under braking its rear tyres slipped more than its front ones in 24 of 24 corner entries.

![Seconds lost or gained in each corner of Imola, split by cause](../../docs/assets/driving-style-causes.png "Blue is time lost and dark is time gained. The stronger the colour, the more it mattered.")

These are my own laps in a Porsche 911 Cup, in the iRacing simulator. Each is compared only with the quickest lap of its own session.

## Reading the driver and the car together

A lap time says how fast a driver was, but not why. A race engineer looks at two things together: what the driver did with the pedals and steering, and how the car answered. If the front tyres run out of grip first, the car pushes wide (understeer). If the rear ones do, it turns too much (oversteer). A simulator is a good place to practise this, because it records everything.

## Results

| Corner | Time lost | Laps that lost time | Where it came from | On the throttle, the car |
|---|---|---|---|---|
| 1 Tamburello | 0.14 s | 89% | No single cause: early lifting in one session, brake pressure in the other two | Pushes wide |
| 2 Villeneuve | 0.10 s | 89% | Arriving slower, in all three sessions | Pushes wide |
| 3 Tosa | 0.08 s | 81% | Arriving slower from Villeneuve, in two sessions | Slides |
| 4 Piratella | 0.05 s | 63% | Lifting and braking early, in all three | Pushes wide |
| 5 Acque Minerali | 0.15 s | 93% | Lifting and braking early, then late to full throttle, in all three | Slides |
| 6 Variante Alta | 0.05 s | 70% | Mixed | Slides |
| 7 Rivazza 1 | 0.04 s | 63% | Arriving slower, in all three | Slides |
| 8 Rivazza 2 | 0.05 s | 63% | Mixed, and quicker than the best lap in October | Close to balanced |

Acque Minerali costs me most, partly because I am late to full throttle. It is also a corner where the rear keeps slipping as the throttle goes on. That may be what makes me wait, but these laps cannot prove it.

## Where does the time go?

I used my three quickest sessions with at least five good laps, 30 laps in all. The 27 others are compared with the three quickest.

![Average time lost in each corner, for each of the three sessions](../../docs/assets/driving-style.png "The bars show which corners cost the most. The marks are single sessions, so marks close together mean a steady habit.")

**What went wrong at Acque Minerali.** The corner is braked for twice. In every session, the quickest lap started the first touch later and pressed more lightly:

| Session | Came off the throttle | First brake peak | Full throttle |
|---|---|---|---|
| 5 February, no. 1 | 6 m too early | 37% against 29% | At the same place |
| 5 February, no. 2 | 2 m too early | 35% against 30% | 8 m later |
| 1 October | 2 m too early | 27% against 22% | 4 m later |

The quickest laps were 1 to 2 km/h slower in the middle of the corner, but got the car pointed at the exit sooner.

![Speed, brake, throttle and time lost through Acque Minerali](../../docs/assets/driving-style-corner.png "Blue is the lap to copy. Where the dark line leaves it, my other laps did something different.")

ABS explains little of it. The quickest laps used it for 6.1 seconds a lap, against 6.0 for the others. It cost 3% to 6% of the car's slowing only above 70% of the pedal. The length of the line explains even less, and cost 0.02 seconds at most in any corner.

**Habits that go with time.** Across all 30 laps, allowing for fuel:

| Corner | Habit | Time in that corner |
|---|---|---|
| Acque Minerali | Full throttle 9 m later | 0.06 s slower (0.02 to 0.11) |
| Villeneuve | 2.6 km/h more at the slowest point | 0.06 s quicker (0.03 to 0.10) |
| Piratella | 2.3 km/h more at the slowest point | 0.04 s quicker (0.01 to 0.05) |
| Piratella | Braking 4.5 m earlier | 0.03 s slower (0.00 to 0.05) |
| Tosa | One more steering correction | 0.03 s slower (0.00 to 0.05) |

The brackets are 99% intervals. They are wide on purpose, because 80 pairs of habit and corner were tried.

[Full notes and code](driving-style).

## Does the car push wide or slide?

Both, depending on what my feet are doing. I measured it as extra steering: how much more or less the wheel is turned than the bend should need. Below zero means the rear is slipping more.

![Extra steering in each corner of Imola, on the brakes, off the pedals and feeding in the throttle](../../docs/assets/handling-balance.png "Bars to the left mean the rear is slipping more. Bars to the right mean the front is.")

Average degrees at the steering wheel, from 29 laps of the same three sessions:

| Corner | On the brakes | Off the pedals | Feeding in the throttle |
|---|---|---|---|
| 1 Tamburello | -10 | -5 | +9 |
| 2 Villeneuve | -9 | -2 | +15 |
| 3 Tosa | -19 | -21 | -22 |
| 4 Piratella | -13 | +2 | +15 |
| 5 Acque Minerali | -9 | -2 | -13 |
| 6 Variante Alta | -11 | -16 | -18 |
| 7 Rivazza 1 | -12 | -10 | -7 |
| 8 Rivazza 2 | -4 | -3 | +2 |

Textbook car dynamics fits well, though this data cannot prove the cause. On the brakes, weight moves onto the front tyres, so the nose turns in easily. On the throttle it moves back and the front goes light. But the rear tyres also drive the car, and in a slow corner such as Tosa the engine can use up their grip.

![Steering, pedals and forces through Piratella on the quickest lap](../../docs/assets/handling-balance-corner.png "Blue areas are where the rear was slipping more. Grey areas are where the front was.")

This is Piratella on my quickest lap. The dashed line is the steering this bend would need at a gentle speed. On the brakes I needed about half of that. Once the throttle went on, I needed about twice as much.

[Full notes and code](handling-balance).

## How much of the grip do I use?

Tyres have one budget to share between slowing and turning. Each dot is one moment, so a perfect driver would trace the edge of a rounded shape. The circles are forces equal to the car's own weight and twice that.

![Sideways and lengthways force at every moment of 29 laps](../../docs/assets/handling-balance-grip.png "The further a dot is from the middle, the harder the tyres are working. Its direction shows what they are doing.")

| Between 100 and 180 km/h | Grip regularly reached |
|---|---|
| Braking in a straight line | 1.93 |
| Half braking, half turning | 1.85 |
| Turning only | 1.96 |

I reached 4% to 6% less when mixing the two. That could be time to find in trail braking, or the car's own limit. Each extra 0.01 of average grip in corners went with a lap 0.09 seconds quicker (95% interval 0.03 to 0.15).

## Method

1. Choose fair laps. They come from [Garage 61](https://garage61.net), a service that stores drivers' telemetry, in one car on one layout. Laps more than 1.5% off their session's best are left out.
2. Split the lap into corners from dips in the typical speed, and place each braking and throttle point between samples.
3. Split the time lost by cause. Each metre of time lost goes to the extra distance travelled or to the pedal that differed there. The causes add up exactly.
4. Learn the steering. In gentle bends the tyres hardly slip, so the steering there shows how much lock each bend needs.
5. Compare the steering with what the bend needs, using how quickly the car is really rotating, and split each corner by the pedals.

The tests use made-up laps with known answers. The method placed braking and throttle points within 3 metres, blamed the right cause each time, and found a set amount of extra steering within 0.6 degrees.

## From made-up laps to real ones

I started with made-up laps, where I had chosen every braking point myself, then used real files to see what the made-up ones had missed. The first charts showed which corner lost time. I then split that time by cause, because knowing where is not enough to fix it.

Drivers say that a car "pushes" or "slides", and extra steering turns that feeling into a number. Both parts use the same laps, so the driver and the car can be read together. The code asks only for my own laps and publishes only measures and charts.

## What went wrong

### My first finding was wrong

The first version blamed heavy braking at Tamburello, from five laps against a best lap set in another session. The lap records later showed that those five came from a long run on a warmer track, with more fuel. I replaced the finding, and a lap is now only ever compared with laps from its own session.

### Real laps were messier than made-up ones

A file can hold a sample or two from the next lap. The throttle opens briefly at each downshift, which is not getting back on the power. In a chicane the wheel turns both ways, which counted as a correction. Each needed its own fix.

### The steering ratio could not be separated from the slide

Extra steering in a fast bend could mean that the car is pushing wide, or that my figure for the steering is wrong. So balance is measured against a gentle drive, not as an absolute number. With the gentle steering set 10% too high or too low, 23 or 24 of the 24 corner entries still came out below zero. The results on the throttle are less firm, and move by up to 9 degrees in tight corners such as Tosa.

### Kerbs and engine shake drowned the signal

Ordinary smoothing delays a signal, which would have moved the slide to the wrong part of the corner. I used a filter that removes the vibration without shifting anything in time.

### Too many habits to test

With 80 pairs of habit and corner, a few would look important by luck. I used wider 99% ranges and compared each corner only with itself.

## Limits

- One car, one track, one driver, in a simulator. The set-up of each session is not in the data.
- One quickest lap per session sets the standard, so its own quirks count too. A cause is more believable where all three sessions agree.
- Fuel: the quickest lap often had less on board, by 6 to 21 litres on average, which explains a little of the time lost in every corner.
- Slow arrival starts with the corner before, so a better exit from Tamburello may also help Villeneuve.
- A link between a habit and a quick lap does not prove a cause. The lap may brake later because it did something else well.
- Extra steering is measured against a gentle drive. Zero means balanced like a gentle drive, not perfect.

## Next steps

- Drive one session with two sets of laps: five as normal, then five coming off the throttle later for Acque Minerali with a lighter first touch of the brake.
- Drive two sessions that differ only in rear wing or anti-roll bar, and check that the balance moves the way the change should.

I have left out a comparison with a much quicker driver, because their track and weather would not match mine.

## Sources

- [Garage 61](https://garage61.net): my own laps, downloaded with my own account.
- Milliken and Milliken, [Race Car Vehicle Dynamics](https://saemobilus.sae.org/content/r-146/) (SAE): the standard text on grip, load and balance.
- Kegelman and others, [Insights into vehicle trajectories at the handling limits](https://ddl.stanford.edu/publications/journal/insights-vehicle-trajectories-handling-limits-analysing-open-data-race-car) (2017): how skilled drivers vary from lap to lap in real, older race cars.

## Reproduce it

Install the repo as described in the [main README](../../README.md). With a Garage 61 API application approved for `driving_data`, set your access token as `GARAGE61_TOKEN`, never save it in the repository, and from this folder run:

```bash
python driving-style/run.py --track "Dino Ferrari Grand Prix" --car "911 Cup (992.2)"
python handling-balance/run.py
```

It asks only for your own laps, and downloads each one once. The [notes](driving-style) explain how to use exported files instead. The method is in [`driving.py`](../../src/racelab/driving.py), [`breakdown.py`](../../src/racelab/breakdown.py) and [`balance.py`](../../src/racelab/balance.py).
