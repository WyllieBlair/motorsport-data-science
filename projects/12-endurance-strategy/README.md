# Endurance strategy under uncertainty

**Question:** how should a team in a 24-hour race plan fuel, tyres and drivers around safety car periods?

**Answer:** in simulated 24-hour races, by stopping under caution whenever at least 30% of the fuel has been used. That one rule saved about 4 minutes over ignoring cautions, and came within 6 seconds of the best possible policy. These are results from a model with some assumed inputs, not yet checked against real races.

![Seconds saved over 24 hours, by how much fuel is used before a caution stop](../../docs/assets/endurance-strategy.png)

## Why it matters

A stop costs less under caution, because the field is driving slowly behind the safety car. But nobody knows when the next caution will come. Stopping too early wastes a stop, and waiting too long wastes the caution.

## Results

Average over 1,000 simulated races, for a top-class car at the Rolex 24 at Daytona. Each plan is explained under Method:

| Plan | Seconds saved | Stops | Stops under caution |
|---|---|---|---|
| Best possible policy | 268 | 27.8 | 11.8 |
| Caution stop from 30% used | 262 | 28.1 | 12.1 |
| Caution stop from 50% used | 245 | 25.7 | 8.9 |
| Caution stop from 80% used | 131 | 23.6 | 4.2 |
| Ignore cautions | 0 | 23.1 | 1.2 |

Each saving is accurate to about 7 seconds. Ignoring cautions still means a few caution stops, when the tank happens to run out during one.

**What changes the answer.** Changing one assumption at a time, the best share of fuel used stayed between 20% and 50%:

| Assumption | Changed to | Best share | Seconds saved |
|---|---|---|---|
| Time lost by a caution stop | 5 or 30 seconds | 20% or 50% | 383 or 130 |
| Time lost in the pit lane | 20 or 45 seconds | 40% or 30% | 203 or 351 |
| Caution rate | half or 1.5 times | 30% or 40% | 150 or 325 |
| Tyre wear | 0.02 or 0.08 seconds | 30% | 257 or 273 |
| Tyre change | 12 or 30 seconds | 30% | 262 |
| Tyre sets | 16 or 25 | 30% | 266 or 236 |

The time lost by a caution stop matters most, and it is also the input with the least evidence behind it.

**If cautions come in bunches.** In Formula 1 a safety car is about [2.2 times as likely just after a restart](../08-safety-car-probability), with a range up to 3.4. Assuming the same here, with the same number of cautions in total, the 30% rule still does well, though it saves less:

| Just after a restart, a caution is | Best share | Seconds saved by it | Seconds saved by the 30% rule |
|---|---|---|---|
| Equally likely | 30% | 262 | 262 |
| 2.2 times as likely | 30% | 235 | 235 |
| 3.4 times as likely | 40% | 209 | 209 |

**Short fills are not worth much.** Allowing stops for a quarter, half or three quarters of a tank improves the best possible policy by about 4 seconds in 24 hours. Every stop already pays for the pit lane, so it makes sense to fill up.

**Drivers.** Chance that a fixed rota breaks the four-hour limit at least once in the race, with three or four drivers:

| Stints in a row | Longest drive in six hours, typical race | Chance of breaking the limit |
|---|---|---|
| 3 | 3.0 hours | 0.4% |
| 4 | 3.9 hours | 31% |
| 5 | 4.7 hours | Almost certain |

Four stints fit the limit on paper, but laps under caution use less fuel and take longer, which stretches the stints. A rota of four needs a plan for swapping early.

## Method

The model is a top-class (GTP) car at the Rolex 24 at Daytona.

1. **Draw cautions at random**, at the rate and average length seen in the 2022, 2023 and 2024 races. The pits are closed for the first lap of each one.
2. **Find the best policy.** Before every lap, the car can stay out, take fuel, or take fuel and tyres. Dynamic programming works backwards from the finish to find the choice with the lowest expected time loss for every mix of laps left, fuel, tyre age, new tyre sets and track status.
3. **Compare it with simple rules** over the same 1,000 simulated races. Each rule stops when the tank is empty, or under caution once a set share of the fuel is used.
4. **Check the drivers.** Fixed rotas are laid over the best policy's stops, to see how often one breaks the limit of four hours' driving in any six.

The tests check the policy against trying every possible plan in a short race, and its expected loss against simulated races.

## Inputs

| Input | Value | Source |
|---|---|---|
| Race length | 778 laps, the average for winners | Results: [2022](https://www.racing-reference.info/race-results/2022_Rolex_24_at_Daytona/TU), [2023](https://www.racing-reference.info/race-results/2023_Rolex_24_at_Daytona/TU), [2024](https://www.racing-reference.info/race-results/2024_Rolex_24_at_Daytona/TU) |
| Cautions | 47 over the three races, averaging 6.3 laps | Same pages |
| Full tank | 31 laps: 50 minutes, assuming 97 seconds a lap | [RACER](https://racer.com/2024/01/27/tire-limits-force-rethinks-on-rolex-24-strategy) |
| Full refuel | 40 seconds | [RACER](https://racer.com/2023/01/27/virtual-energy-will-determine-gtp-pit-stop-time) |
| Tyre sets | 20 for the race, of 21 with qualifying | [RACER](https://racer.com/2024/01/27/tire-limits-force-rethinks-on-rolex-24-strategy) |
| Driving limit | 4 hours in any 6 | [Grande Prêmio](https://grandepremio.com/en/endurance/max-verstappen-can-drive-for-13-hours-at-daytona-the-rule-that-matters-most-limits-him-to-four/) |
| Fuel used under caution | Half as much per lap | Assumed |
| Time lost by a caution stop | 15 seconds | Assumed |
| Time lost in the pit lane | 30 seconds | Assumed |
| Tyre change, while refuelling | 20 seconds | Assumed |
| Tyre wear | 0.04 seconds per lap | Assumed |
| Stopping while the pits are closed | 30 seconds extra | Assumed |

## Limits

- **Not tested on real races, and the cost of a caution stop is not measured.** Both need lap-by-lap IMSA timing. [IMSA's website terms](https://www.imsa.com/terms-of-use/) restrict collecting its data automatically and building models from it, and the public copy found was taken from the same place. So this project uses only published summary figures.
- **One car, no rivals.** Track position is a fixed cost, so the model misses traffic, class battles and what other teams do.
- **Cautions are equally likely all race in the main results.** The check for bunching borrows its numbers from Formula 1, not endurance racing.
- **Every stop fills the tank** in the main results, apart from the last.
- **Left out:** wave-bys, weather, repairs, damage, and differences between drivers.

## Next steps

Add rivals, so that track position after a caution stop comes from the model instead of an assumed cost. Replaying real races has to wait for a timing source with suitable terms.

## Reproduce it

Install the repo as described in the [main README](../../README.md), then from this folder:

```bash
python run.py
```

It takes about a minute and downloads nothing. The model is in [`src/racelab/endurance.py`](../../src/racelab/endurance.py).
