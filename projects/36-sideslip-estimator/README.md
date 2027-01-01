# Sideslip estimator

A car can be sliding before the driver feels it, and most race cars have no sensor that says so.

**In short:** I built an extended Kalman filter that estimates sideslip, the angle between where a car points and where it is going, 60 times a second. It uses only steering, speed, yaw rate and acceleration. I tested it on 24 dry laps of six circuits it had never seen. In the corners its typical error was 0.6 degrees, against 1.6 for assuming the car never slides, and the true angle was inside its stated range 97% of the time. In the rain the error rose to 1.0 degrees, and two simpler methods did slightly better.

![Sideslip through one lap of Suzuka, the true angle against the filter's estimate](../../docs/assets/sideslip-lap.png "Blue should lie on black. This is the dry test lap with the middle error, so half were better and half were worse.")

The laps are my own, in a Porsche 911 Cup in the iRacing simulator. The simulator records where the car is and where it points, which gives the true angle. The filter never sees either.

## Why not just measure it?

There is a sensor for sideslip: an optical one that watches the road go by. A [review of the methods](https://www.mdpi.com/2076-3417/8/3/355) lists its cost, its reliability and how hard it is to fit as reasons it stays on test cars, and says that racing rules often ban it. So teams estimate the angle instead.

It is worth the trouble. Front and rear sideslip show which end of the car runs out of grip first, and how much is left. That helps with set-up, with looking after tyres, and with coaching a driver who slides more than is useful.

## How close does it get?

I compared six ways of finding the angle. Each was set up on the same practice laps, and then scored once on the test laps. Errors are root mean square in corners, in degrees.

| Method | Six dry circuits | Rain |
|---|---|---|
| Assume no slip | 1.61 | 2.54 |
| Adding up the sensors | 1.11 | 1.21 |
| Linear filter, with tyres that never run out of grip | 0.95 | 0.90 |
| Machine learning, with no physics | 0.76 | 0.83 |
| Extended filter that learns the grip | 0.63 | 1.02 |
| Extended filter with the grip fixed at dry | 0.59 | 1.46 |

![Typical error of six methods, in the dry and in the rain](../../docs/assets/sideslip-methods.png "Shorter bars are better. Each dot is one session of four laps.")

Real tyre curves are worth having in the dry. The linear filter missed by 1.6 degrees at Zandvoort, and the extended one by 0.8.

Learning the grip is a trade. It cost 0.04 degrees in the dry and saved 0.44 in the rain. I would keep it, because a filter that is badly wrong when the weather changes is hard to trust.

The machine learning model deserves some caution in the rain. It learned from rain laps at Hockenheim, and both rain tests are also at Hockenheim, so it had seen those corners in the wet. The filters had been tuned on the same laps, but they know nothing about circuits.

An engineer often wants one number from a corner: the largest angle. Over 331 dry corners the filter was typically within 0.6 degrees of it, and within 1 degree in 80% of them.

## It notices the rain

Nobody tells the filter that the track is wet. It starts every lap expecting a dry one.

![Grip estimated by the filter through dry and rain laps](../../docs/assets/sideslip-grip.png "Each line is the middle of all laps, and the shading covers most of them. The rain laps drop within the first corner.")

After the first corner it had cut its estimate by about 30%. It settled at 72% of dry grip in the middle of the rain laps, and stayed between 97% and 101% on the six dry circuits. It can only learn in corners, because a car on a straight asks nothing of its tyres sideways. The dip in the middle of the rain lap is probably the filter blaming the track for something else, since the track itself does not change that much.

## Would it work with real sensors?

Simulator sensors are perfect. So I spoiled them by amounts that seemed plausible for a race car, and ran the quickest lap of each dry circuit again.

| Sensors | Error, degrees |
|---|---|
| Perfect | 0.62 |
| Yaw rate 0.2 degrees a second out | 0.62 |
| Sideways force 0.1 m/s² out | 0.62 |
| Steering wheel 1 degree off centre | 0.63 |
| Speed 1% out | 0.59 to 0.66 |
| All four, with random noise added | 0.60 to 0.66 |

Small faults hardly matter next to what the tyre model gets wrong. I chose these sizes myself. They don't come from a particular car, and a loose sensor or a wheel that locks would be much worse.

## How it works

1. Add up the motion. Sideways force, less the part that only turns the car's path, is how quickly the slide is growing. This is right from moment to moment, but small errors pile up within seconds.
2. Ask the tyres. For a given slide, a Magic Formula tyre model says how hard each axle should push. If the sensors disagree, the slide must be different. This never drifts, but it is only as good as the model.
3. Weigh the two. The Kalman filter keeps track of how unsure it is about each, and mixes them accordingly. It is an extended one because tyre force does not grow in a straight line, so the slope has to be worked out again at every step.

It tracks four things at once: sideways speed, yaw rate, how much the road leans, and how much grip there is. Each step uses only the past, as it would have to in a moving car.

The tyre model was fitted to 12 dry laps of Sebring, Road Atlanta and Interlagos, where the true angle was known. A team could do the same on a test day with the optical sensor fitted. Its settings came from those laps plus others at Watkins Glen and Hockenheim, including rain. They were fixed before I ran the test.

## Problems I ran into

### The car that would not stop sliding at Watkins Glen

On the practice laps, the filter kept reading about a degree too high in the long, fast corners at Watkins Glen. Two things were wrong, and both were mine.

I had taken the vertical force sensor to include downforce. It doesn't: air pressing a car onto its tyres does not make it accelerate upwards. The tyres were carrying more load at speed than the model knew, so downforce became a separate part of the fit.

That was not enough. The track there is banked, so gravity helps to turn the car. The filter had been told that a road's lean changes very slowly, and it explained the difference as sliding. Letting the lean change faster took the error from about 1.2 degrees to 0.7.

### A spin that never happened

Real tyres push less once they slide far enough. With that in the model, one set of sensor readings has two explanations: a small slide, or a spin. Now and then the filter chose the spin and stayed there, tens of degrees out.

I tried holding the force level past its peak, and that was worse. On a level curve, a bigger slide changes nothing, so the sensors can't correct it. What worked was limiting how sharply the curve bends over, which costs a little accuracy and removed the runaways from the practice laps.

### The slowest corner in the rain

One rain lap had an error of 2.3 degrees, nearly all of it at the Hockenheim hairpin. Slip angles divide by speed, so I had stopped the speed going below 54 km/h to keep them steady. In the wet the car really is slower than that there. Lowering the floor to 18 km/h fixed it.

### No sensors, no answer

I also ran the tyre model alone, with the steering and speed but no corrections. Every practice lap ended in a spin at the first corner. A race car near its limit is only stable because the driver keeps catching it, and a model that can't feel the car can't copy that.

## Limits

- It is a simulator. The "true" angle is the simulator's own, and real tyres heat up, wear and deform in ways that its tyres may not.
- One car and one driver. Another car would need its own tyre fit.
- I assumed that 40% of the weight sits on the front wheels. Porsche's figures don't give it, and these laps can't show it. The fitted numbers absorb any error, so they describe this model and not the real car.
- The rain results come from one circuit, and eight laps.
- The stated range is a little too narrow in the rain. It held the true angle 91% of the time there instead of 95%.
- Each lap starts from nothing. In a real run the filter would carry on from the lap before, and would already know the grip.
- These test laps are now used up. Any later version needs new ones.

## What I would do next

Give the front and rear tyres their own grip. One number for both can't tell worn rear tyres from a wet track, and that difference is what an engineer would want to see.

## Sources

- My own laps, from [Garage 61](https://garage61.net). The lap files stay private, and only charts and measures are published.
- Chindamo, Lenzo and Gadola, [On the Vehicle Sideslip Angle Estimation](https://www.mdpi.com/2076-3417/8/3/355) (2018): the review of methods, and why the sensor is rare.
- Liao and Borrelli, [An adaptive approach to real-time estimation of vehicle sideslip, road bank angles and sensor bias](https://arxiv.org/abs/1905.08881) (2019): estimating the lean of the road along with the slide.
- Toschi and others, [Guess the Drift with LOP-UKF](https://arxiv.org/abs/2405.05668) (2024): a similar filter on a driverless Dallara, checked against an optical sensor.
- [Technical data of the 2026 Porsche 911 Cup](https://51gt3.com/en/article/100790/porsche-911-cup-generation-992-2-model-year-2026-technical-data): the wheelbase.

## Reproduce it

This needs your own laps on Garage 61, set up as in the [driving style notes](../18-my-own-driving/driving-style/README.md), and your own list of sessions in `sessions.py`. Then, from the top folder:

```bash
python projects/36-sideslip-estimator/tune.py           # choose the settings, about a minute
python projects/36-sideslip-estimator/run.py            # score the test laps and draw the charts
python projects/36-sideslip-estimator/run.py --charts   # redraw the charts from saved results
```

The shared code is in [`src/racelab/sideslip.py`](../../src/racelab/sideslip.py). Its tests use a made-up car whose slide is known exactly.
