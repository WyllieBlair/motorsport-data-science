# Car network attack detector

Any computer on a car's network can claim to be the brakes, and the others will believe it.

**In short:** A detector that learns normal traffic can catch most fakes, if they are added beside the real messages. All 29 recorded attacks that sent fakes on one car were caught, within 4 seconds. On a second car, with attacks added by code, it caught 196 of 200 when fakes were added but only 39 of 200 when they replaced the real messages. False alarms came every three to six minutes, far too often for a car on the road.

![Which check caught which attack](../../docs/assets/car-network-attacks.png "Blue means caught, with how many attacks and how quickly. Grey means missed.")

[Attack the car yourself](../../docs/fool-the-car/index.html).

## Why a car believes what it hears

The computers in most cars talk over a shared network called the CAN bus. A message says which kind it is, but nothing proves who sent it. Anyone who gets onto the network can claim to be the speedometer or the brakes, and the rest of the car will believe it.

Race cars use the same kind of network. The recordings here are all from road cars, because I found no public recordings of attacks on a race car.

## Results

Three checks listen to the traffic: timing (does a sender speak too often?), range (is a value impossible?) and agreement (does it fit what the rest of the car says?). Researchers call it a fabrication attack when fakes are added beside the real messages, and a masquerade attack when they take their place.

| First car, recorded attacks | Recordings | Timing | Range | Agreement | Any check |
|---|---|---|---|---|---|
| Fakes added beside the real messages | 16 | 16 | 7 | 12 | 16 |
| Fakes in place of the real messages | 13 | 1 | 7 | 13 | 13 |

I used 11 of these recordings while building the detector and kept 18 aside to test it. All 18 were caught. The split was not perfect: an early trial had already shown me scores for four of the 18, and I changed how alarms are counted after the first test.

The hijacked reverse light shows why the third check is needed. "On" and "off" are both normal values, and they arrive at the normal rate, so both rules miss it in all six recordings where the real messages were replaced. The agreement check caught all six, because another part of the car still knew which gear it was in.

| Second car, attacks added by code | Attacks | Timing | Range | Agreement | Any check |
|---|---|---|---|---|---|
| Fakes added beside the real messages | 200 | 196 | 7 | 35 | 196 |
| Fakes in place of the real messages | 200 | 0 | 7 | 36 | 39 |

Each of these attacks held one signal, picked at random, at the wrong value for 20 seconds. Only 40 of the 200 were on a signal with a trusted witness. The agreement check caught 30 of those 40. The rest of the car simply has nothing to say about most signals, which is the real limit.

## False alarms

| Normal driving kept aside | Minutes | False alarms | One every |
|---|---|---|---|
| First car, four drives | 48 | 17 | 3 minutes |
| Second car, a different day | 95 | 16 | 6 minutes |

Alarms within a minute of each other count as one, and so does one that keeps sounding. In the first car's drives the range check started 13 alarms, the agreement check 18 and the timing check 2.

The second car had more than three hours to learn from and the first just over two. That may explain part of the difference, but they are also different cars.

## How it listens

The detector never sees an attack while it learns. It learns only from normal driving, then runs three checks:

1. Timing. Is a sender new, or heard more often than it ever is normally? This is a simple rule.
2. Range. Is a value outside anything that sender normally sends? This is a simple rule too.
3. Agreement. Does a message fit what the rest of the car is saying? This is machine learning. For each on or off signal that changes slowly, the detector finds up to five witnesses: other senders whose signals usually move with it. A small decision tree for each witness predicts the signal. An alarm sounds if the prediction is wrong for long enough.

Every check uses only the past, so it could run live.

## How I built it

The recordings hold up to about 2,400 messages a second, with no names for what they mean. I marked the fakes from the notes published with each attack.

Timing and range came first, because a rule that works is easier to trust than a model. For the alarm levels, each normal drive was left out in turn, to see how far a new drive strays from the others. The agreement check asks several other senders one at a time, so an alarm can name the two that disagree.

The first car's results shaped the way alarms are counted, so I froze the design and tried it on a car it had never seen. The interactive page runs the whole detector, and a test checks that it raises the same alarms as the Python version.

## What went wrong

### The range rule cried wolf

My first range rule raised an alarm for any value it had not seen. On drives it had not learned from, that gave 118 false alarms in about two hours. Temperatures and distance counters simply differ from day to day. The rule now accepts what is there when the drive starts, and allows each value to stray as far as past drives did.

### The first machine learning model was drowned out

I first gave a large model every signal in the car at once. It was slow, and even the reverse light was predicted badly, although another sender repeats that light almost perfectly. Giving each prediction only the few signals that move with it fixed that.

### The car repeated the lie

When the reverse light was faked, the sender that normally repeats it began to repeat the fake. My model relied on it and saw nothing wrong. That is why each witness is now asked separately, so that one unaffected witness is enough.

### An old alarm hid a new one

In my first test on the recordings kept aside, some attacks looked as if they were caught at once. In fact a false alarm was already sounding when they began. I now count only alarms that start during the attack. I changed this after seeing those results, which is the main reason for the test on a second car.

### A third of the second car's data was blank

The archive's copy of the second dataset starts with 180 MB of zeros, and all its recorded attacks were in that part. I recovered three full days of normal driving from the rest, and each file passed its checksum. The attacks on that car had to be added by code instead.

## Limits

- The false alarm rate is far too high for real use. An alarm every few minutes would soon be ignored.
- The recorded attacks are few and similar: 29 recordings of six kinds, all on one car. The versions where fakes replace real messages were made by the dataset's authors, who removed the real messages afterwards.
- With this many false alarms, one can land inside an attack by luck. For the hijacked reverse light the alarms named related signals each time, so luck is unlikely there.
- The attacks on the second car were added by code. The rest of that car doesn't react to them, as a real one would.
- The dataset has four more recordings of a hidden attack on the accelerator. They have no normal part to compare with, so I left them out of the results, although alarms sounded in all four.
- A slow trickle of fakes can slip past all three checks, as the interactive page shows.
- It only raises an alarm. It doesn't block anything.

## Next steps

Learn from many more hours of normal driving and measure how quickly the false alarms fall.

## Sources

- Verma and others, [ROAD dataset](https://zenodo.org/records/10462796) and [paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC10802965/), which also names the two kinds of attack.
- Rajapaksha and others, [CAN-MIRGU dataset](https://archive.ics.uci.edu/dataset/1035/can-mirgu).
- [Security Issues in Controller Area Networks in Automobiles](https://arxiv.org/pdf/1711.05824): why messages carry no proof of their sender.
- Miller and Valasek, [Remote Exploitation of an Unaltered Passenger Vehicle](https://ioactive.com/remote-exploitation-of-an-unaltered-passenger-vehicle) (2015): a real car attacked from far away through this network.

## Reproduce it

Install the repo as described in the [main README](../../README.md). Download `road.zip` from [Zenodo](https://zenodo.org/records/10462796) and unpack it into `data/can/`. Then, from this folder:

```bash
python run.py
python export.py       # the interactive page's data
python second_car.py   # needs the second dataset, see the notes in the file
```

The checks are in [`src/racelab/intrusion.py`](../../src/racelab/intrusion.py).

The first car is from the [ROAD dataset](https://zenodo.org/records/10462796) by Verma and others at Oak Ridge National Laboratory ([paper](https://arxiv.org/abs/2012.14600)). The second is from [CAN-MIRGU](https://archive.ics.uci.edu/dataset/1035/can-mirgu) by Rajapaksha and others at Robert Gordon University. Both are licensed CC BY 4.0. The page's half-minute of traffic is cut from ROAD and repacked.
