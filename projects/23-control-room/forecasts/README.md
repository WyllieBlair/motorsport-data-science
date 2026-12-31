# Forecasts for 2027

_The full notes for one part of [Race strategy control room](../README.md)._

**Question:** do these models work on races nobody has seen?

**Answer:** not known. The models are frozen and the scripts work, but the forecasts are on hold, because the models leave out too much that decides a race, such as weather, car upgrades and team orders. No 2027 race has been forecast.

## Why freeze them?

Every race from 2023 to 2026 has been used to build or test these models. Even an honest test gets kinder each time it is repeated, because it shapes what is tried next. The 2027 races can't have shaped anything.

## What is frozen

| Forecast | Made | From |
|---|---|---|
| Finishing order | After qualifying, before the start | The [simulator](../simulator), with qualifying and earlier 2027 races |
| Finishing order at a quarter, half and three quarters | By replaying the race afterwards | The current [control room](../live-race) |
| The same | The same | The control room joined to the [pit stop model](../../20-pit-stop-prediction) |

The control room keeps what it learned from 2023 and 2024. The pit stop model and the simulator learned from all four seasons.

**What I expect:** no clear difference between the two control rooms at the flag, because there was none in 2023 and 2024.

## What keeps it honest

- **Fingerprints.** [`frozen/manifest.json`](frozen/manifest.json) has the SHA-256 fingerprint of every file a forecast depends on. The script stops if one has changed. To use the frozen code after later edits, check out the commit that added the manifest.
- **Plain numbers.** The pit stop model is saved as its splits and weights, so a newer version of a library can't change its answers.
- **In time.** A forecast is refused once the race has started, and can't be replaced. The time is also in the file, but the commit that adds it is the real evidence.
- **Misses count.** The score lists every finished race, including those with no forecast.
- **Replays are not live.** OpenF1 closes its free access while cars are on track. Forecasts during a race are made afterwards by the frozen code, using only the laps up to that point.

## Scores

Among the cars that finish: average places out against the starting grid, and how often the 80% range held. Each forecast keeps 400 of its simulated races, so they can be ranked again without the cars that retired. The scoring script is frozen too. For a podium, the Brier score of every car. During a race: average places out for both versions and for the running order.

## Limits

- **New circuits** have no earlier race to learn from, so they get no forecast and count as missed.
- **Wet races** get a forecast before the start, but not during the race.
- **The first race** relies on qualifying alone.

## Reproduce it

From this folder, with the repo installed as in the [main README](../../../README.md):

```bash
python forecast.py before 2027 Melbourne    # after qualifying
python forecast.py during 2027 Melbourne    # after the race
python score.py 2027
python forecast.py before 2026 "Yas Marina Circuit" --rehearse
```

The last line tries it on a past race. It is a check that the script runs and not a test, because the models have seen that race. [`freeze.py`](freeze.py) made the frozen files and won't run twice.
