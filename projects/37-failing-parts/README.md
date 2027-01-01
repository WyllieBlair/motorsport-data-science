# Failing parts from vibration

A bearing often starts to shake hours before it fails. The hard part is knowing when to believe it.

**In short:** I compared an LSTM, a neural network that reads measurements in order, with much simpler alarms on bearings that were run until they failed. On 18 bearings none of them had seen, the LSTM and a plain limit on overall vibration each caught 11 in time. The LSTM's alarm usually came a little earlier. A simple distance that uses all the same measurements gave the same verdict as the LSTM on every one of the 18.

![Where each alarm sounded in the lives of 18 bearings](../../docs/assets/failing-parts.png "Marks to the right of the dashed line, but not at the very end, are what you want. The two alarms mostly agree.")

[Set the alarm yourself, and hear a bearing fail](../../docs/bearing-alarm/index.html).

## Why a race team would care

Many parts on a race car are replaced after a set distance, whether they are worn or not. That is wasteful if the part had plenty left, and no protection if it fails early. Seven of the bearings here ran under the same load and speed, and lasted between 2.4 and 7.8 hours. A set distance short enough to save the worst one would throw away two thirds of the best.

Watching the part's condition instead is called condition monitoring, and acting on it is predictive maintenance. This project is about the alarm at the centre of it. My [sensor project](../11-sensor-anomaly-detection/README.md) asks whether a reading can be trusted. This one trusts the reading and asks whether the part can be.

## The bearings

There is no open vibration data from race cars, so I used laboratory tests. The data covers 63 bearings on seven rigs, with 153,178 recordings over 227 days of running. The rigs overload the bearings so that they fail in hours or days.

The 16 from Paderborn University are the closest to a car, because their speed and load kept changing at random. Vibration rises with speed, so a fast moment can look like a fault. Most of the others turned at a steady speed.

I chose every setting on 45 bearings: all those from three rigs and every other one from Paderborn. The other 18 were for a single test at the end. Eleven of those came from rigs that the alarms had never met. I saved the limits to the repository before running the test.

## What each alarm watches

Each recording is boiled down to 57 numbers: how strong the vibration is overall and at 16 ranges of frequency, and how strongly it beats at 40 multiples of the shaft's speed. Each bearing's first recordings say what is normal for it, usually the first 15 minutes, or the first day on the slower tests. This is the commissioning window.

| Alarm | What it watches |
|---|---|
| Overall vibration | How far the level (RMS) has risen above new, in standard deviations |
| All measurements | The typical distance of all 57 numbers from new, after allowing for speed and load |
| LSTM | How badly the network rebuilds the last 30 recordings, having learned only from healthy bearings |

The network squeezes those 30 recordings into eight numbers and tries to rebuild them. It gets good at what healthy bearings do, including how they settle when new, and bad at anything else. This is an LSTM autoencoder, with 55,681 weights. I trained three from different starting points and averaged them.

An alarm sounds when the score stays over its limit for five recordings in a row, each smoothed over the last five. All three use the same rule.

## Did the LSTM do better?

An alarm counts as in time if the bearing has used at least half its life and has at least ten recordings left. Ten recordings is two minutes on the quickest rig and ten hours on the slowest, because each rig recorded at its own pace.

| Alarm | In time | Too early | Too late or never |
|---|---|---|---|
| Overall vibration | 11 | 1 | 6 |
| All measurements | 11 | 2 | 5 |
| LSTM | 11 | 2 | 5 |
| Overall vibration, with the common limit of three standard deviations | 7 | 7 | 4 |

The first three rows are level. The clearest difference is the last one. Setting the limit with care mattered more than the choice of method.

The LSTM did have one small advantage. On the 12 bearings where both it and the overall limit sounded, it was first on nine.

I also tried two other LSTMs. One forecasts the next recording, and one was shown whole lives and learned to say whether a bearing was past half of its own. On the 45 they caught 28 and 25, against 27 for both the LSTM above and overall vibration, and 32 for all measurements together. On the 18 they caught 10 each.

## Where should the limit go?

![Alarms that came too late against alarms that came too early, as the limit changes](../../docs/assets/failing-parts-limits.png "Closer to the bottom left corner is better. Each dot is one limit, tried on the 45 learning bearings. Lowering the limit moves along a line to the right.")

Every alarm has to trade one mistake for the other. I chose the limit with the most alarms in time after taking away one for each that came too early, because an alarm nobody believes is soon ignored. A part that could hurt the driver would deserve a lower limit, and more wasted parts.

On the 45 learning bearings the simple distance was the best of the three. That lead disappeared on the 18, which is why the test needed bearings that had played no part in choosing.

## What was wrong with the bearing?

Vibration can also say which part is damaged. Each time a ball rolls over a pit, it knocks. How often that happens depends only on the bearing's shape and the shaft's speed. For a pit in the outer ring of the Paderborn bearings, it should be 8.65 knocks for each turn of the shaft. Engineers call this the ball pass frequency of the outer race (BPFO), and find it in the envelope spectrum.

![Beats for each turn of the shaft in bearing B09, when new and at the end](../../docs/assets/failing-parts-beats.png "The dashed lines are where the shape of the bearing says an outer ring fault should be. The line for the new bearing is almost flat along the bottom.")

In the last minutes of bearing B09 the strongest beat is at 8.64. When the laboratory took it apart, they found damage to the outer ring and the balls. I looked at ten recordings from each bearing, and not all of them were this clear. I picked B09 for the chart because it was. The interactive page does this check for every bearing that has a sound, and says so when no part stands out.

B09 is also one of the alarms marked too early. Its vibration doubled after about a tenth of its life and never went back down, so the alarm was probably right and the bearing simply lasted another ten hours. Nobody opened it up at that moment, so I can't be sure, and I left the verdict as it was.

## Why some were missed

- Three of the five bearings that the LSTM missed came from one rig, at UNSW Sydney. They turned at 360 turns a minute, far slower than the rest, and their vibration only about doubled by the end. On one of them the alarm did sound, but with seven recordings left or fewer.
- The other two of those failed within about a day, so most of their lives went on learning what normal was. One never left its commissioning window, so no alarm could have sounded. That is a fault in my rule, and I found it only after the test.
- The last two gave almost no sign until their final few recordings.

## Problems I ran into

### The LSTM was blind on four bearings

UNSW's data doesn't give the load, and that gap turned every number the LSTM and the simple distance saw into nothing. An alarm that sees nothing stays silent, so the first test looked like four honest misses. I noticed only when the interactive page refused to open the file. Fixing it gave both methods one more bearing in time, 11 instead of 10. The limits had been chosen on other bearings and didn't change. The code now stops if a method can't see.

### One bearing's speed was recorded at half its real value

In one recording of bearing B04 the rig was set to 1,602 turns a minute, and the measured column says 800. The raw vibration has its strongest slow peak at 27 times a second, which matches 1,602. The published measurements had used the wrong one, so the beats were in the wrong places and the slow warm-up had been left in. I corrected both. It was one of the learning bearings.

### 152 GB was too much to download

Zenodo limits how fast anyone can download, and the whole set would have taken more than a day. Another research group had published measurements of every recording, so I used those. To check them, I read ten raw recordings from each bearing out of the middle of the large files and repeated the sums. All 155 that could be compared agreed to five decimal places.

### Nobody knows when the damage began

The tests record when a bearing failed, but not when it started to. So I can't count false alarms in the strict sense. Half of its life is my own line, and B09 shows where it is unfair.

## Limits

- These are bearings on test rigs, overloaded to fail quickly. A wheel bearing on a race car would also feel kerbs, gear changes and the engine, and would usually wear more slowly.
- Eighteen bearings are few. They can show that the LSTM is not far better. They can't show that the methods are equal.
- Each alarm needs a healthy start to learn from. A part that is already damaged when fitted would look normal to it.
- Every bearing here failed. I have not tested how often an alarm would sound on parts that stay healthy for a whole season.
- The 18 have now been used. A changed method needs new bearings.

## Next steps

Shorten the commissioning window for slow machines, and test that on new bearings. After that, feed the network the raw vibration instead of the 57 numbers, which is where a neural network has the most room to find something I didn't measure.

## Sources

- Raszka and Grycz, [Cross-rig transfer of remaining useful life models for rolling bearings: data and code](https://zenodo.org/records/25391974) (2026): the measurements of all 63 bearings, under CC BY 4.0. They come from the [NASA](https://www.nasa.gov/intelligent-systems-division/discovery-and-systems-health/pcoe/pcoe-data-set-repository/) (FEMTO and IMS), [XJTU-SY](https://zenodo.org/records/24373802), Ferrara ([1](https://doi.org/10.17632/htk59pp5wx.2), [2](https://doi.org/10.17632/zz8hpyx939.2)), [UNSW](https://doi.org/10.17632/h4df4mgrfb.3), [KAIST](https://doi.org/10.17632/5hcdd3tdvb.6) and Paderborn bearing tests.
- Aimiyekagbon, [Run-to-failure data set of ball bearings subjected to time-varying load and speed conditions](https://zenodo.org/records/10868257) (2024): the Paderborn recordings, under CC BY 4.0. The sounds on the interactive page are made from them, from one of the two sensors and resampled. The [paper](https://doi.org/10.36001/phme.2024.v8i1.4101) is by Javanmardi and others.
- Wang, Lei, Li and Li, [A hybrid prognostics approach for estimating remaining useful life of rolling element bearings](https://doi.org/10.1109/TR.2018.2882682) (2020): the paper behind the XJTU-SY tests.

## Reproduce it

Install the repo as described in the [main README](../../README.md), with `pip install -e ".[dev,races]"` for PyTorch, then from the top folder:

```bash
python projects/37-failing-parts/run.py --choose   # about 4 minutes on four cores
python projects/37-failing-parts/run.py --test --page
python projects/37-failing-parts/recordings.py     # raw recordings, sounds and the check
python projects/37-failing-parts/run.py --charts
```

The first run downloads 132 MB, and `recordings.py` about 350 MB more. The shared code is in [`vibration.py`](../../src/racelab/vibration.py) and the networks are in [`vibration_model.py`](../../src/racelab/vibration_model.py).
