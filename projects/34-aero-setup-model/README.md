# Aero and set-up model

Lower a front wing and it grips harder, until it is too low and starts to let go. Simple physics misses that turn, and a model can learn it.

**In short:** I trained a model on 235 airflow simulations of a front wing near the ground. I then locked in its predictions for 100 new wings and ran the simulations myself. Inside the range it had learned, its downforce was typically 0.1% to 0.4% from the simulation and never more than 1.5%. Lower than that range it was about 1% out, and 4% at worst. It starts from the physics of air with friction, so it has less to learn. Letting it choose its own simulations as well, it needed about 20 to get within 1%, where a model without physics needed about 40 picked at random. A second model maps the drag and front and rear lift of whole cars as they rise, dip and tilt. All of it comes from simulations, and none from a real race car.

![Downforce against height above the ground, from theory and from the model](../../docs/assets/aero-setup.png "Higher is more downforce. Friction closes most of the gap between theory and simulation, and the model learns the rest. This wing is at 4 degrees with 4% curve and 12% thickness.")

[Move the wing yourself](../../docs/aero-setup/index.html).

## What a race team would want from it

Each car simulation used here took [about 40 hours on 1,536 processor cores](https://arxiv.org/abs/2408.11969), and Formula 1 limits how much wind tunnel and simulation work each team may do. [IBM and Dallara](https://arxiv.org/abs/2604.18491) published a model of this kind for a Le Mans prototype in 2026. Their paper says the balance over the whole range of ride heights matters at least as much as the best single number, and names knowing how sure a model is as work still to do.

So after the first version I added what a team would ask next: how sure is it, can it pick the better of two designs, which simulation should we run next, and what does the whole map look like? The paper names no public copy of its data, so I used open simulations instead.

## How well does it do on wings it has never seen?

The first number in each pair is downforce error, the second is drag error. Both are averages, in percent.

| Test | Theory with friction | Theory without friction | Simulations alone |
|---|---|---|---|
| 45 unseen wings of the usual kind | 0.28 / 0.30 | 0.25 / 0.29 | 0.29 / 0.31 |
| Closer to the ground than any it learned from | 0.8 / 2.0 | 1.0 / 2.1 | 1.9 / 1.4 |
| More curved than any it learned from | 0.3 / 0.3 | 0.3 / 0.3 | 0.5 / 0.5 |
| At a steeper angle than any it learned from | 0.4 / 0.5 | 0.4 / 0.6 | 0.5 / 0.7 |
| Thicker than any it learned from | 0.6 / 0.6 | 0.5 / 0.5 | 0.6 / 0.6 |

On ordinary wings with plenty of simulations, the starting point hardly matters. All three are closer to the simulations than the simulations are to the truth: their author puts the uncertainty from the grid at 0.5% to 2.2% of downforce.

Close to the ground, where a front wing works hardest, physics more than halves the downforce error. The first version of this page had the opposite result, 2.2% with physics, because its theory promised ever more downforce as the gap closed. Drag there is still better without the physics.

The physics also earns its place when simulations are scarce.

![Downforce error against the number of simulations learned from](../../docs/assets/aero-few-simulations.png "Lower is better. Each line is the middle of 20 tries with different simulations, and the shading covers most of them.")

With 10 simulations the typical error falls from 8.1% to 4.1%. With 20 it falls from 3.5% to 1.3%.

The 45 wings and the car tests were already used once, for the first version. I chose the friction theory on the learning wings alone, but a second look at the same exam proves less than a fresh one.

## A fresh test: 100 wings nobody had simulated

So I set a new one. I chose 100 wings, saved the predictions [in public](https://github.com/WyllieBlair/motorsport-data-science/commit/87878cb9e71f6e838d327c9af9025aa8f5cede6b) and only then ran the simulations, with the data author's own set-up. Four of the published wings came first, to check that my simulations agree with theirs. They did, to within 0.3% on downforce and 0.2% on drag.

| New wings | Settled | Downforce error | Worst | Drag error | Inside the likely range |
|---|---|---|---|---|---|
| Across the whole range | 38 of 40 | 0.2% | 1.4% | 0.2% | 36 of 38 |
| Close to the ground, 0.08 to 0.12 | 30 of 30 | 0.4% | 1.0% | 0.3% | 26 of 30 |
| Lower than any it learned from, 0.06 to 0.08 | 20 of 20 | 1.0% | 4.0% | 0.8% | 15 of 20 |
| The same downforce, two ways (below) | 10 of 10 | 0.1% | 0.4% | 0.1% | 10 of 10 |

The likely range is for downforce. It is too narrow close to the ground, and more so below the range.

A model without any physics scored 0.3%, 0.5%, 1.6% and 0.2% on downforce. So the physics helps most at the lowest heights, as it did before. Leaving friction out of the theory made almost no difference this time, which means friction matters less than the first test suggested. Below the range, the model without physics was slightly better on drag again.

## Which design is better?

A team rarely needs the exact number. It needs to know which of two parts to build. The 45 unseen wings make 990 pairs, and the model put the wrong wing ahead on downforce in 3 of them and on drag in 4. In every one of those the two wings were less than 1% apart.

The fresh test makes 4,753 pairs. Downforce was the wrong way round in 28, and 5 of those were wings more than 1% apart. Drag was wrong in 10, all less than 1% apart.

To see what 1% is worth, I took the [lap time model](../09-what-makes-a-lap-fast/lap-time-simulation/README.md) from another project here. There, 1% more downforce from the whole car gains 0.11 to 0.20 seconds a lap, depending on the circuit, and 1% less drag gains 0.04 to 0.14. A front wing is only part of a car, so 1% of its downforce is worth less than that.

## How sure is it?

Each answer comes with a likely range that should hold the truth about 95% of the time. For downforce it held 43 of the 45 unseen wings. For drag it held 39, which is a little too confident.

Outside what it has learned, trust the range less. Closer to the ground it held the downforce of 84% of wings, and the drag of only 38%. A team should treat a prediction there as a reason to run the simulation, not a replacement for it.

## Which simulation should run next?

The model can point to the wing it is least sure of. I let it start with 8 simulations and add four at a time, either its own picks or random ones, and repeated that 12 times.

![Downforce error against simulations run, for three ways of choosing them](../../docs/assets/aero-next-simulation.png "Lower is better. The thin line marks 1%. The blue line gets there with about half the simulations.")

With the physics and its own picks, the typical error is 1.0% after 20 simulations. Without either, it is still 4.1% there and takes a little over 40 to reach 1%. Most of that saving comes from the physics. Choosing well adds more later on: at 40 simulations it cuts the error from 0.7% to 0.4%.

## Knowing when not to answer

In 24 of the 304 simulations the air never settled, because it kept breaking away from the wing. The theory can warn of this without knowing anything about friction. When it promises a downforce coefficient above 4.4, the air is being asked for more than it can give.

I set that limit on the learning wings. On the 48 test wings it caught all three that never settled, with four false alarms among the 45 that did. Three is too few to be sure, but on the learning wings it caught 20 of 21, with 11 false alarms in 235. In the fresh test it warned about four wings. Two of them never settled, and the 96 it passed all did. The tool gives no answer past the limit.

## The same downforce, two ways

These five wings all make the same downforce at a height of 0.25 of their length. The model says that they would not behave the same on a moving car.

| Curve | Angle | Drag | Downforce lost by rising from 0.20 to 0.30 |
|---|---|---|---|
| 2% | 6.0° | 0.0284 | 8.1% |
| 3% | 5.2° | 0.0280 | 7.8% |
| 4% | 4.3° | 0.0284 | 6.9% |
| 5% | 3.6° | 0.0295 | 5.5% |
| 6% | 3.0° | 0.0311 | 3.9% |

A car rises and dips as it brakes and speeds up. The most curved wing loses less than half as much downforce as the flattest one, and pays for it with 10% more drag. A set-up engineer might take that trade on a bumpy circuit and refuse it at Monza. I have since simulated all five at both heights. The flattest wing lost 8.4% and the most curved 3.7%, so the trade is real in the simulations too.

## Whole cars

The data has 484 simulated road cars. The second model learned from up to 434 of them, and the other 50 were kept for testing. Each is described by 16 numbers, and three of those are what a race engineer would call set-up: ride height, nose up or down, and the diffuser under the tail.

![What three set-up changes do to front lift, rear lift and drag](../../docs/assets/aero-car-setup.png "Bars to the left mean less lift or less drag. The thin lines show how much the answer differs from car to car.")

Tilting the nose is by far the strongest lever on balance. Going from 0.8 degrees down to 0.8 up adds 0.13 to the front lift coefficient and takes 0.04 off the rear, so the load moves to the back. Raising the car 80 mm adds 0.04 to drag, about 14%, and hardly moves the balance.

A car never holds one height or angle for long, so teams work from an aero map: every force at every [front and rear ride height](https://fenix.tecnico.ulisboa.pt/downloadFile/845043405586592/MiguelCarreira_ExtendedAbstract.pdf). This is one unseen car's map from the model.

![Front lift, rear lift and drag of one car across front and rear ride heights](../../docs/assets/aero-map.png "Each line joins set-ups with the same force, and stronger blue means less lift or drag. Sloping lines mean the tilt of the car matters, and near-upright ones, as for drag, mean only the front height does. The corners are empty because no simulated car was tilted that far.")

On this car, going from 20 mm up at the front and down at the rear to the reverse, as hard braking might, takes 0.12 off the front lift coefficient and adds 0.04 at the rear. The [tool](../../docs/aero-setup/index.html) draws the same map for all 50 unseen cars.

Teams give balance as the percentage of downforce on the front axle. That doesn't work for these road cars, because their front and rear lift add up to almost nothing. I show front lift minus rear lift instead.

The publishers of the data set the tests, so I could not choose easy ones. Errors are in the same units as the chart.

| Test | Cars learned from | Drag | Front lift | Rear lift |
|---|---|---|---|---|
| 50 unseen cars | 400 | 0.003 | 0.003 | 0.004 |
| 50 unseen cars | 67 | 0.004 | 0.006 | 0.006 |
| 50 unseen cars | 11 | 0.014 | 0.037 | 0.032 |
| The 97 most unusual shapes | 339 | 0.003 | 0.005 | 0.005 |
| The 97 with most drag | 339 | 0.004 | 0.005 | 0.006 |

Guessing the average car every time gives errors of 0.026 for drag and 0.042 at each end. Drawing straight lines through 400 cars gives 0.005, 0.008 and 0.006, so the curves the model adds are worth having. Given two unseen cars whose drag differs by at least 0.01, the model always picked the right one. For lift it was right more than 99% of the time. Eleven cars are too few: there it does no better than the straight lines.

## How it works

1. The theory. A wing section is cut into 120 flat pieces. Each one pushes and spins the air by the amount that stops it flowing through the surface, and a mirror image below stands in for the ground. This is called a panel method.
2. Friction. Air sticks to the wing and builds a slow layer that thickens towards the back. The layer pushes the rest of the air outwards, which weakens the pull, so the two are worked out in turns until they agree. This is Head's method, and the two steps together take a few hundredths of a second in the browser.
3. The learned part. A Gaussian process predicts a new case from how alike it is to the ones it has seen, and says how unsure it is. For downforce it learns only the ratio between the simulation and the theory.
4. What it is told. Height, angle, curve and thickness, with the theory's downforce and the thickness of its slow layer. For drag it also gets the theory's drag.

On its own, the theory with friction misses downforce by 21% on average and drag by 6%. Without friction it misses downforce by 94%. I compared ways of adding the physics on the 235 learning wings only. The browser runs its own copy of the same sums, and a test checks that both give the same answers.

## Problems I ran into

### The physics made the hardest test worse

I expected the theory to help most outside the range of the simulations, because physics should hold where data runs out. In the first version it did the opposite near the ground. That theory left out friction, and friction is what decides the answer there. Adding it turned the result round for downforce, though not for drag.

### The theory would not hold still

With friction in, the page and Python disagreed by up to half a percent. Rounding a wing's height in the sixth digit changed the answer by as much as 2%, because the outer air and the slow layer kept chasing each other and never settled. Making each correction smaller towards the end fixed it. On unseen wings that took the average error from 0.32% to 0.28%.

### The answers overwrote the truth

While building the page I saved the model's drag under the same name as the simulated drag. The page then compared the model with itself, and its drag looked perfect. The scores above were worked out separately and were never affected.

### No open race car data

I looked for simulations of a real racing car that may be reused, and found none. A larger set of [three-dimensional racing wings](https://arxiv.org/abs/2611.04571) has been described in a paper, but its download link is still to come.

## Limits

- Simulations, not measurements. [Wind tunnel tests](https://eprints.soton.ac.uk/21339/) of a different wing show the same rise and fall near the ground, but I have not checked these numbers against a tunnel.
- The wing is a flat slice, with no ends, no flap and no wheel behind it. The ground under it does move, as it would on track. It shows trends, not the load on a real car.
- The cars are road cars, simulated over still ground with wheels that don't turn. The authors list [moving ground and turning wheels](https://arxiv.org/html/2408.11969v2) as future work. Air under a real car behaves differently, so the size of each effect will differ on a race car. For the standard car, the publishers' own comparison with a wind tunnel is about 0.02 out in drag and 0.05 in front lift.
- It cannot say how a set-up change alters lap time, or how it plays out at one corner of a real track. The lap time figures above turn a whole car's downforce into seconds, but a real answer needs the team's own aero map, which is private.
- The car data gives a ride height and a nose angle, and doesn't say which point the car tilts about. I took the middle of the wheelbase to turn them into front and rear heights. Another point would shift the map.
- It has never been checked against a car on track. Teams spend much of their effort on that link, and no open data covers it.
- The model sees numbers that describe a shape, not the shape itself. It can't judge a part nobody has given a number to.
- It answers for steady air. A car over a kerb or behind another car is not steady.

## Next steps

Make the likely range wider where the model has less to go on, then add the three-dimensional wings once they are published.

## Sources

- [groundeffect-ml](https://github.com/danielbruno77/groundeffect-ml) by Daniel Bruno: the 304 wing simulations and their accuracy checks, under the MIT licence. It includes its own prediction models, which are about as accurate as mine on the same 45 wings. The theory, the choice of simulations, the tests outside the range and the settling limit are my additions.
- [DrivAerML](https://huggingface.co/datasets/neashton/drivaerml) by Ashton and others ([paper](https://arxiv.org/abs/2408.11969)): the car simulations and official tests, under CC BY-SA 4.0. The car results here and the page's car model are shared under the same licence.
- Zerihan and Zhang, [Aerodynamics of a single element wing in ground effect](https://eprints.soton.ac.uk/21339/) (2000): the wind tunnel study behind this kind of wing.
- Head, [Entrainment in the turbulent boundary layer](https://reports.aerade.cranfield.ac.uk/handle/1826.2/3720) (1958): the method for the slow layer.
- [Faster by Design](https://arxiv.org/abs/2604.18491) (2026): IBM and Dallara's model of a Le Mans prototype.

## Reproduce it

Install the repo as described in the [main README](../../README.md), then from the top folder:

```bash
python projects/34-aero-setup-model/run.py            # about four minutes on four cores
python projects/34-aero-setup-model/run.py --charts   # redraw the charts only
python projects/34-aero-setup-model/fresh.py score    # score the fresh test from the saved simulations
```

Running the fresh simulations again needs Docker, gmsh and about 75 minutes. [`fresh.py`](fresh.py) says how. The first run downloads about a megabyte of results, not the full simulations. The shared code is in [`src/racelab/aero.py`](../../src/racelab/aero.py).
