# Handling balance

_The full notes for one part of [My own driving](../README.md)._

**Question:** does my Porsche push wide or slide, and where in the corner?

**Answer:** both, depending on what my feet are doing. In 29 laps of Imola in the iRacing simulator, the Porsche 911 Cup needed less steering than the bend should on 24 of 24 corner entries (eight corners, three sessions). That means its rear tyres were slipping more than its front ones. On the throttle it pushed wide at Tamburello, Villeneuve and Piratella, but kept sliding at Tosa, Acque Minerali, Variante Alta and Rivazza 1.

![Extra steering in each corner of Imola, on the brakes, off the pedals and feeding in the throttle](../../../docs/assets/handling-balance.png)

## Why it matters

Balance is the first thing a driver and a race engineer talk about. If the front tyres run out of grip first, the car pushes wide (understeer). If the rear ones do, it turns too much (oversteer). The fix for one makes the other worse, so an engineer has to know which happens, and in which part of the corner.

## One corner up close

![Steering, pedals and forces through Piratella on the quickest lap](../../../docs/assets/handling-balance-corner.png)

This is Piratella on my quickest lap. The dashed line is the steering this bend would need at a gentle speed. On the brakes I needed about half of that, because the car was turning in by itself. Once the throttle went on, I needed about twice as much.

## Results

Average extra steering, in degrees at the steering wheel. Below zero means the rear is slipping more.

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

**Why would it do that?** Textbook car dynamics fits well, though this data cannot prove the cause:

- **On the brakes,** weight moves onto the front tyres. They grip more and the rear ones less, so the nose turns in easily.
- **On the throttle,** weight moves back and the front tyres go light, so the car pushes wide.
- **But the rear tyres also drive the car.** In a slow corner such as Tosa there is enough push from the engine to use up their grip, so the rear keeps slipping.

## How much of the grip do I use?

![Sideways and lengthways force at every moment of 29 laps](../../../docs/assets/handling-balance-grip.png)

Each dot is one moment. Braking is at the bottom, and left and right turns are at the sides. Tyres have one budget to share between slowing and turning, so a perfect driver would trace the edge of a rounded shape.

| Between 100 and 180 km/h | Grip regularly reached |
|---|---|
| Braking in a straight line | 1.93 |
| Half braking, half turning | 1.85 |
| Turning only | 1.96 |

Grip here is tyre force divided by the weight on the car at that moment. I reached 4% to 6% less when mixing the two than when doing one at a time. That could be time to find in trail braking, or it could be the car's own limit.

**Does using more grip make a lap quicker?** Yes, in these laps. Each extra 0.01 of average grip in corners went with a lap 0.09 seconds quicker (95% interval 0.03 to 0.15), allowing for the session and fuel load.

## Method

1. **Laps:** the same three sessions as the [driving style analysis](../driving-style), from [Garage 61](https://garage61.net). They hold 60 samples a second, including the car's own force and rotation sensors.
2. **Smooth** away vibration from kerbs and the engine, without shifting anything in time.
3. **Learn the steering.** In gentle bends the tyres hardly slip, so the steering there shows how much lock each bend needs.
4. **Compare.** Extra steering is the angle of the wheel minus what the bend needs, using how quickly the car is really rotating.
5. **Split each corner** by the pedals, and take the middle value for each session.

## How I built it

1. **Turn a feeling into a number.** Drivers say that a car "pushes" or "slides". I measured it as extra steering: how much more or less the wheel is turned than the bend should need.
2. **Let the car show what it needs.** The steering ratio is not in the data. In gentle bends the tyres hardly slip, so those stretches show how much lock each bend takes.
3. **Use the car's own sensors.** The files hold forces and rotation 60 times a second. That shows how the car really turned, instead of guessing from its path.
4. **Split by the pedals.** Balance on the brakes and on the throttle are different problems with different fixes, so one average per corner would hide both.
5. **Reuse the same laps** as the driving style project, so the two can be read together.

## Problems I ran into

### The steering ratio could not be separated from the slide

Extra steering in a fast bend could mean that the car is pushing wide, or that my figure for the steering is wrong. These laps cannot tell the two apart. So balance is measured against a gentle drive, not as an absolute number. I then set the gentle steering 10% too high and too low. The result on the brakes held, with 23 or 24 of 24 corner entries still below zero. The others moved more, and the page says which.

### Kerbs and engine shake drowned the signal

Raw force readings jump with every kerb. Ordinary smoothing delays a signal, which would have moved the slide to the wrong part of the corner. I used a filter that removes the vibration without shifting anything in time.

### The road changes the grip too

In a dip or on banking the road pushes harder on the tyres, so they can grip more. That is the road's doing, not the driver's. I divide the force by the weight on the car at that moment, using the vertical sensor, and a test checks it.

## How far can it be trusted?

- **Known answers:** the tests drive made-up laps with a set amount of extra steering, and the method finds it within 0.6 degrees.
- **If the gentle steering were wrong:** it is learned in wide bends and applied to tight ones. With it set 10% too high or too low, 23 or 24 of the 24 corner entries still came out below zero. The results on the throttle and off the pedals are less firm, and in tight corners such as Tosa they move by up to 9 degrees.
- **A second sign:** GPS shows the nose pointing 1 to 2 degrees further into the turn than the car is travelling in the typical corner. That is normal for a car near its limit, and the measure reads almost zero on straights.

## Limits

- **One car, one track, one driver.** Balance depends on set-up, tyres and fuel, and the set-up of each session is not in the data.
- **Extra steering is relative.** Zero means balanced like a gentle drive, not perfect.
- **Reaching less grip is not always a mistake.** Bumps, tyre temperature and brake balance all limit what is possible.
- **It is a simulator,** so this describes iRacing's model of the car.
- **More grip and quicker laps go together,** but 29 laps cannot show which one causes the other.

## Next steps

Drive two sessions that differ only in rear wing or anti-roll bar, and check that the balance moves the way the change should.

## Reproduce it

Set up Garage 61 as described in the [driving style analysis](../driving-style), then from this folder:

```bash
python run.py
```

It asks only for your own laps and downloads each one once. Lap files are never published. Results are in [`results`](results), and the method is in [`src/racelab/balance.py`](../../../src/racelab/balance.py).
