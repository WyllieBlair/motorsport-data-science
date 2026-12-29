# Race pace report

**Question:** who was really quickest once pit laps, safety cars and outliers are removed?

**Answer:** often not the winner. In 19 dry 2024 races, the winner had the quickest underlying pace in seven. Most races were too close to call: the winner was clearly quickest in three, and clearly beaten on pace in one.

![The winner's pace against the quickest other driver in 19 races of 2024](../../docs/assets/race-pace.png)

## Why it matters

Winning can come from strategy, a good start or a rival's bad luck. Teams want to know how fast each car really was, because that says more about the next race.

## Results

The quickest driver of each race, on three measures of pace. Bold marks the winner.

| Race | Winner | All laps | Clean laps | Adjusted |
|---|---|---|---|---|
| Sakhir | VER | **VER** | **VER** | **VER** |
| Melbourne | SAI | **SAI** | **SAI** | LEC |
| Suzuka | VER | **VER** | NOR | **VER** |
| Shanghai | VER | **VER** | **VER** | **VER** |
| Miami | NOR | **NOR** | **NOR** | LEC |
| Imola | VER | NOR | **VER** | NOR |
| Monte Carlo | LEC | HAM | HAM | NOR |
| Catalunya | VER | **VER** | PER | NOR |
| Spielberg | RUS | PIA | VER | VER |
| Hungaroring | PIA | NOR | PER | NOR |
| Spa-Francorchamps | HAM | RUS | **HAM** | VER |
| Zandvoort | NOR | **NOR** | **NOR** | **NOR** |
| Monza | LEC | **LEC** | PIA | PIA |
| Baku | PIA | SAI | **PIA** | PER |
| Singapore | NOR | **NOR** | **NOR** | **NOR** |
| Austin | LEC | **LEC** | SAI | **LEC** |
| Mexico City | SAI | **SAI** | NOR | NOR |
| Las Vegas | RUS | **RUS** | HAM | HAM |
| Yas Marina Circuit | NOR | **NOR** | **NOR** | **NOR** |
| **Winner quickest** | | **13** | **10** | **7** |

- **All laps** is the average of the whole race, pit stops and safety cars included. It mostly repeats the result.
- **Clean laps** is the median once pit laps, safety cars and outliers are gone. It still favours drivers on newer tyres or with less fuel.
- **Adjusted** also allows for tyre compound, tyre age, fuel and traffic. The chart above uses this one.

Verstappen was clearly quickest in Sakhir and Shanghai, and Norris in Zandvoort. Spielberg is the one race where the winner was clearly not the quickest: Russell won after Verstappen and Norris collided, but Verstappen's pace was 0.35 seconds a lap better.

## Across the season

![Average gap to the quickest driver for each driver in 2024](../../docs/assets/race-pace-season.png)

Norris had the best average pace, 0.16% of a lap behind the quickest driver, or about 0.15 seconds. He was quickest in eight of the 19 races, and Verstappen in five. Drivers measured in fewer than 15 races are left out.

## Method

1. **Choose races:** leave out wet races (Montreal, Silverstone and Interlagos), and races where tyre wear cannot be told apart from fuel burn (Jeddah and Lusail).
2. **Clean:** use the rules from the [tyre degradation model](../04-tyre-degradation), which drop first laps, pit laps, laps not run under green and laps over 3% slower than the driver's median. This keeps 18,077 of 21,384 laps. A driver needs 15 clean laps to be ranked.
3. **Adjust:** the tyre model gives each driver a pace level, comparing them on the same tyre, tyre age and race lap, and in clear air.
4. **Measure the doubt:** refit the model 1,000 times on resampled ten-lap blocks. A gap is called clear when its 95% interval does not include zero.

## Does the adjustment help?

A fair measure of pace should give similar gaps in both halves of a race. For each driver, the adjustment was learned from the other drivers only.

| Measure | Average change in a driver's gap between halves |
|---|---|
| Clean laps | 0.40 s |
| Adjusted | 0.24 s |

The adjusted gaps were steadier in all 19 races. The tests also simulate a race with known driver pace and check that the model recovers it.

## Limits

- **Pace shown, not pace available:** a leader with a safe gap slows down to save tyres, so winners can look slower than they could have gone.
- **Driver and car together:** this does not separate the two.
- **Traffic is roughly measured:** only a gap under 1.5 seconds at the finish line counts, so being held up elsewhere is missed. This matters most in Monte Carlo.
- **Intervals are approximate:** each driver has only a few stints, and the rival is picked for being quickest, which slightly favours the rival.
- **Lusail was a borderline exclusion:** the cut-off was set after seeing how well each race could be separated. Including it would add a race that Verstappen won with the quickest pace, but not clearly.
- **Gaps in the data:** laps with a missing time, or halted by a red flag, are left out of the all-laps average for everyone.

## Next steps

Repeat the report for 2023 and 2025, and use the pace levels as an input to the [driver versus car project](../05-driver-vs-car).

## Reproduce it

Install the repo as described in the [main README](../../README.md), then from this folder:

```bash
python run.py
```

The first run downloads the season, which takes a few minutes. Add `--year` for another season. Every driver's pace in every race is in [`results/pace.csv`](results/pace.csv), and the measures are in [`src/racelab/pace.py`](../../src/racelab/pace.py).
