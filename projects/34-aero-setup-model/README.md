# Aero and set-up model

Lower a front wing and it grips harder, until it is too low and starts to let go. Simple physics misses that turn, and a model can learn it.

**In short:** I trained a model on 235 airflow simulations of a front wing near the ground. On 45 wings it had never seen, its downforce was typically 0.3% from the full simulation and never more than 1%. Starting from the physics of frictionless air cut its error by about a third when it had only 10 to 20 simulations to learn from. It also made one test worse: wings lower than any it had learned from. A second model does the same for the drag and front and rear lift of whole cars. All of it comes from simulations, and none from a real race car.

![Downforce against height above the ground, from theory and from the model](../../docs/assets/aero-setup.png "Higher is more downforce. The gap between the lines is what friction takes away, and it grows as the wing gets lower. This wing is at 4 degrees with 4% curve and 12% thickness.")

[Move the wing yourself](../../docs/aero-setup/index.html).

## Why teams want this

Each car simulation used here took [about 40 hours on 1,536 processor cores](https://arxiv.org/abs/2408.11969), and Formula 1 limits how much of it each team may do. A model that answers at once can sort through thousands of ideas, so the slow simulations go to the few that deserve them. [IBM and Dallara](https://arxiv.org/abs/2604.18491) published work of this kind on a Le Mans prototype in 2026. The paper names no public copy of its data, so I used open simulations instead.

## How well does it do on wings it has never seen?

The first number in each pair is downforce error, the second is drag error. Both are averages, in percent.

| Test | Starting from the theory | Learning from simulations alone |
|---|---|---|
| 45 unseen wings of the usual kind | 0.3 / 0.3 | 0.3 / 0.3 |
| Closer to the ground than any it learned from | 2.2 / 3.0 | 1.0 / 1.4 |
| More curved than any it learned from | 0.4 / 0.3 | 0.4 / 0.5 |
| At a steeper angle than any it learned from | 0.6 / 0.6 | 0.4 / 0.7 |
| Thicker than any it learned from | 0.6 / 0.5 | 0.6 / 0.6 |

With plenty of simulations, the physics adds almost nothing. Both versions are already closer to the simulations than the simulations are to the truth: their author puts the uncertainty from the grid at 0.5% to 2.2% of downforce.

The physics earns its place when simulations are scarce.

![Downforce error against the number of simulations learned from](../../docs/assets/aero-few-simulations.png "Lower is better. Each line is the middle of 20 tries with different simulations, and the shading covers most of them.")

With 10 simulations the typical error falls from 6.6% to 4.3%. With 20 it falls from 3.0% to 1.8%. By 180 the two are nearly level.

It does harm close to the ground, and for a reason. Without friction the air can squeeze through any gap, so the theory promises more and more downforce as the wing drops. That is where it is most wrong, and the model leans on it. In that test the model was also too sure of itself: 83% of answers fell inside a range that should hold about 95%.

## Knowing when not to answer

In 24 of the 304 simulations the air never settled, because it kept breaking away from the wing. The theory can warn of this without knowing anything about friction. When it promises a downforce coefficient above 4.4, the air is being asked for more than it can give.

I set that limit on the learning wings. On the 48 test wings it caught all three that never settled, with four false alarms among the 45 that did. Three is too few to be sure, but on the learning wings it caught 20 of 21, with 11 false alarms in 235. The tool gives no answer past the limit.

## The same downforce, two ways

These five wings all make the same downforce at a height of 0.25 of their length. The model says that they would not behave the same on a moving car.

| Curve | Angle | Drag | Downforce lost by rising from 0.20 to 0.30 |
|---|---|---|---|
| 2% | 6.1° | 0.0284 | 8.2% |
| 3% | 5.2° | 0.0280 | 7.9% |
| 4% | 4.4° | 0.0286 | 6.8% |
| 5% | 3.7° | 0.0296 | 5.5% |
| 6% | 3.0° | 0.0310 | 3.8% |

A car rises and dips as it brakes and speeds up. The most curved wing loses less than half as much downforce as the flattest one, and pays for it with 9% more drag. A set-up engineer might take that trade on a bumpy circuit and refuse it at Monza. These are predictions, and I have not run simulations to check these five wings.

## Whole cars

The data has 484 simulated road cars. The second model learned from up to 434 of them, and the other 50 were kept for testing. Each is described by 16 numbers, and three of those are what a race engineer would call set-up: ride height, nose up or down, and the diffuser under the tail.

![What three set-up changes do to front lift, rear lift and drag](../../docs/assets/aero-car-setup.png "Bars to the left mean less lift or less drag. The thin lines show how much the answer differs from car to car.")

Tilting the nose is by far the strongest lever on balance. Going from 0.8 degrees down to 0.8 up adds 0.13 to the front lift coefficient and takes 0.04 off the rear, so the load moves to the back. Raising the car 80 mm adds 0.04 to drag, about 14%, and hardly moves the balance.

The publishers of the data set the tests, so I could not choose easy ones. Errors are in the same units as the chart.

| Test | Cars learned from | Drag | Front lift | Rear lift |
|---|---|---|---|---|
| 50 unseen cars | 400 | 0.003 | 0.003 | 0.004 |
| 50 unseen cars | 67 | 0.004 | 0.006 | 0.006 |
| 50 unseen cars | 11 | 0.014 | 0.037 | 0.032 |
| The 97 most unusual shapes | 339 | 0.003 | 0.005 | 0.005 |
| The 97 with most drag | 339 | 0.004 | 0.005 | 0.006 |

Guessing the average car every time gives errors of 0.026 for drag and 0.042 at each end. Drawing straight lines through 400 cars gives 0.005, 0.008 and 0.006, so the curves the model adds are worth having. Eleven cars are too few: there it does no better than the straight lines.

## How it works

1. The theory. A wing section is cut into 120 flat pieces. Each one pushes and spins the air by the amount that stops it flowing through the surface, and a mirror image below stands in for the ground. This is called a panel method, and gives downforce and pressure in milliseconds.
2. The learned part. A Gaussian process predicts a new case from how alike it is to the ones it has seen, and says how unsure it is. For downforce it learns only the share of the theory that survives friction.
3. What it is told. Height, angle, curve and thickness, with the theory's downforce and strongest suction.

I compared six ways of adding the physics, using the 235 learning wings only, and fixed the choice before touching the test wings. The browser runs its own copy of the same sums, and a test checks that both give the same answers.

## Problems I ran into

### The physics made the hardest test worse

I expected the theory to help most outside the range of the simulations, because physics should hold where data runs out. It did the opposite near the ground. The theory leaves out friction, and friction is what decides the answer there. I kept the result, and it is why the tool stops where the simulations do.

### The answers overwrote the truth

While building the page I saved the model's drag under the same name as the simulated drag. The page then compared the model with itself, and its drag looked perfect. The scores above were worked out separately and were never affected.

### No open race car data

I looked for simulations of a real racing car that may be reused, and found none. A larger set of [three-dimensional racing wings](https://arxiv.org/abs/2611.04571) has been described in a paper, but its download link is still to come.

## Limits

- Simulations, not measurements. [Wind tunnel tests](https://eprints.soton.ac.uk/21339/) of a different wing show the same rise and fall near the ground, but I have not checked these numbers against a tunnel.
- The wing is a flat slice, with no ends, no flap and no wheel behind it. It shows trends, not the load on a real car.
- The cars are road cars with wheels that don't turn, so the size of each effect will differ on a race car. For the standard car, the publishers' own comparison with a wind tunnel is about 0.02 out in drag and 0.05 in front lift.
- It cannot say how a set-up change alters lap time, or how it plays out at one corner of a real track. That needs a car's own aero map, which teams keep private.
- The model sees numbers that describe a shape, not the shape itself. It can't judge a part nobody has given a number to.
- It answers for steady air. A car over a kerb or behind another car is not steady.

## Next steps

Add the three-dimensional wings once they are published, and teach the theory about friction so that it stops misleading the model near the ground.

## Sources

- [groundeffect-ml](https://github.com/danielbruno77/groundeffect-ml) by Daniel Bruno: the 304 wing simulations and their accuracy checks, under the MIT licence. It includes its own prediction models, which are about as accurate as mine on the same 45 wings. The frictionless theory, the tests outside the range and the settling limit are my additions.
- [DrivAerML](https://huggingface.co/datasets/neashton/drivaerml) by Ashton and others ([paper](https://arxiv.org/abs/2408.11969)): the car simulations and official tests, under CC BY-SA 4.0. The car results here and the page's car model are shared under the same licence.
- Zerihan and Zhang, [Aerodynamics of a single element wing in ground effect](https://eprints.soton.ac.uk/21339/) (2000): the wind tunnel study behind this kind of wing.
- [Faster by Design](https://arxiv.org/abs/2604.18491) (2026): IBM and Dallara's model of a Le Mans prototype.

## Reproduce it

Install the repo as described in the [main README](../../README.md), then from the top folder:

```bash
python projects/34-aero-setup-model/run.py            # about three minutes on four cores
python projects/34-aero-setup-model/run.py --charts   # redraw the charts only
```

The first run downloads about a megabyte of results, not the full simulations. The shared code is in [`src/racelab/aero.py`](../../src/racelab/aero.py).
