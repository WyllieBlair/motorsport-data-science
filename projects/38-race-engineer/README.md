# Race engineer

Add rear wing and the car should be quicker round the corners. Add it on its own and the front starts to slide instead.

**In short:** This is a race car you can set up and drive in the browser. The circuit is a 3D Interlagos built from a laser survey, and one model of the car works out every lap, in qualifying, in a dry race and in two races it really rained in. On 14 real qualifying laps it had not seen, the model was typically within 1% on lap time and 8 km/h on speed. No team publishes what a set-up change is worth, so that part can't be checked against real cars.

![The race engineer page: a blue Formula 1 car on a grey 3D model of Interlagos, beside the sliders that set it up](../../docs/assets/race-engineer.png "The blue car has your set-up. The track is green where it gains on the set-up you started with and red where it loses.")

[Set up the car and drive it](../../docs/race-engineer/index.html).

## Why an engineer needs one model

My earlier projects each answer one question. One finds [what makes a lap fast](../09-what-makes-a-lap-fast/README.md), one predicts [what the air does to a wing](../34-aero-setup-model/README.md) and one plans [pit stops](../23-control-room/README.md). An engineer has to answer them together, because a wing that is quick in qualifying also has to carry a full tank of fuel and worn tyres on Sunday.

So everything here runs on one car. Move the front wing and the air under it is worked out again, which changes the downforce, which changes every corner of the lap, which changes all 71 laps of the race.

## How the circuit was measured

| What you see | Where it comes from | How well it agrees |
|---|---|---|
| Edges, hills and banking of the road | São Paulo's laser survey of 2017, about 900 points at every place on the track | Heights within 0.3 m of Formula 1 cars' own position data, once a steady offset is removed |
| Kerbs | Brightness of the same survey | 22 kerbs, with where each begins and ends read from the picture of the road |
| Where there is grass, tarmac, concrete or painted run-off | The survey plane's camera, which gave every point a colour | One kind for each half metre of ground, as it was in 2017 |
| Colours of the ground and kerbs | Formula 1's own photos of the 2024 to 2026 races, used only to look at | One colour for each kind of ground and three for the kerbs, read from a few photos and rounded |
| Barriers | Thin walls that stand up from the ground in the same survey | 8.8 km, each with its measured height. The survey can't tell a guard rail from a wall |
| Trees | The same survey | 500 trees with their real place, height and width. Half the points find 85% of the same trees |
| Land around it | The Copernicus satellite height map | Blended into the track's own heights near the road |
| Buildings and lake | OpenStreetMap, with 98 roof heights from the survey | Real outlines. Where no height is known, 5 m is assumed |

The track climbs and falls by 43 metres. The cars and the survey measured that separately, and they agree.

The banking is good to about a quarter of a point of slope: fitting it to two halves of the survey gives almost the same answer. The track has been resurfaced since 2017, so I can't confirm that every corner still tilts the same way.

The survey also showed that the track outline I started with was typically 2.2 m from the real road. The picture combines the two: the outline gives the smooth shape of the road, and the survey gives its place and width. The drawn edge is typically 5 cm from the surveyed one. The lap model still uses the old outline, for a reason given below.

## How the car works

The car has two axles. In a corner, under braking and on the throttle, whichever axle runs out of grip first sets the limit. That is what makes the set-up matter. With a single point for a car, as in my earlier model, more downforce always helps and there is nothing to balance.

| Setting | What it does in the model | How well founded it is |
|---|---|---|
| Front wing angle and height | Downforce from the model that learned from airflow simulations, near the ground | Tested, on a flat slice of a simple wing |
| Rear wing angle | Downforce and drag from textbook wing theory | Theory only, and it never stalls |
| Braking at the front | Braking stops growing when either end reaches its grip | Physics, with the height of the car's mass assumed |
| Fuel | Weight | Checked against real races below |
| Tyres | Grip and wear measured from races at Interlagos | Measured, at this circuit only |

Aero balance, the share of the downforce on the front axle, starts equal to the share of the weight there. The 2022 rules leave the weight almost no room to move: at least 44.5% at the front and 54% at the rear. The real balance is a team secret, so I assumed the starting car is balanced.

The rear wing's size is a secret too. I worked back to it from real data. Opening the flap, which cars did on two straights here until 2025, cut the drag of the fitted car by about a quarter. Wing theory then says how hard the wing was working.

## The five rooms

**Garage.** The car comes apart into twelve pieces. Each one says what it does on a real car and what this model does with it, including when the answer is nothing.

**Circuit.** Your car drives against the one you started with. Under the picture are its speed, throttle and brake, next to Norris's real ones.

**Wind tunnel.** Arrows show the downforce on each axle and the drag at any speed. The charts try every angle of both wings and give the lap time for each.

**Strategy.** Three plans run side by side, in the dry or in the rain of 2026. In the 2024 rain nobody used dry tyres, so only the set-up can change.

**Learning.** A computer driver that taught itself to lap the circuit. You choose how many hours of practice it has had and watch what it could do by then.

## How the driver learned

Nobody showed it a racing line, a lap or a list of corners. Twenty times a second it is told its speed, its angle, how far away the white lines are and where the road goes for the next 290 metres, and it answers with the steering and the pedals. It earns a point for every metre it covers. Leaving the track or spinning costs points, and more at high speed. This is reinforcement learning, with a method called proximal policy optimisation and a small network of two layers of 64.

The lap model can't steer, so the driver has a car of its own. It has the same grip, downforce, drag and power, but its tyres slide, its wheels can lock and it can spin. An attempt ends when the whole car is over a white line, which is how Formula 1 judges it, or when it slides by more than 15 degrees.

| | First driver | Second driver |
|---|---|---|
| Practice before its first flying lap | 218 hours | 123 hours |
| That first flying lap | 1:14.34 | 1:21.88 |
| Flying lap after 956 hours | 1:10.26 | 1:10.64 |
| Still on the track after five minutes, out of 100 random starts | 99 | 95 |

The lap model's own lap is 1:09.52. The two drivers began with different random numbers and are otherwise the same, which shows how much of the result is luck. The page shows the first one. Its six attempts were chosen by a rule fixed beforehand: no practice, the first save, the last before a whole lap, the first flying lap, half way from there, and the end.

The hours are added up over 2,048 cars that practise at once. Both drivers together took about 20 minutes on a computer with four processor cores.

The four rooms share one car. When you move between them the camera swings round it, so you never lose sight of what you changed. Anyone who asks their device for less motion gets a plain cut instead.

## How well does the lap match real ones?

I fitted the car to Lando Norris's 2025 pole lap. Then I ran it on 14 other laps, the three fastest drivers from each of five sessions between 2023 and 2025.

![Real and modelled speed on a lap the model had not seen](../../docs/assets/race-engineer-lap.png "The closer the two lines, the better. The model is much too quick through the long right-hander just after 2 km, called Ferradura.")

| Session | Laps | Typical miss on lap time | Typical miss on speed |
|---|---|---|---|
| 2025 sprint qualifying | 3 | 0.1% | 7.3 km/h |
| 2025 qualifying | 2 | 0.3% | 6.6 km/h |
| 2024 sprint qualifying | 3 | 0.4% | 8.0 km/h |
| 2023 sprint qualifying | 3 | 1.7% | 8.3 km/h |
| 2023 qualifying | 3 | 0.7% | 8.3 km/h |

The model was fitted at the same circuit it was tested on, so this says it suits Interlagos and nothing about other tracks. Its biggest misses are on the 2023 sprint laps, where it is more than a second too quick. It knows about the air that day but not the grip of the track.

**Do the hills help?** A little. The same model on a flat Interlagos missed by 8.3 km/h on those 14 laps, against 7.8 with the hills.

**Does fuel cost the right amount?** In the races I measured, cars gained 0.029 seconds a lap as fuel burned off. The model says 0.027. The car was not fitted to that number, though the grip it has in the race was matched to real race pace. I did have to assume 100 kg of fuel at the start.

**Are the pedals right?** The page works out how much throttle and brake the lap needs. I didn't tune that. On the same 14 laps it agrees with the real driver about full throttle on 90% of the lap and about braking on 93%. Its braking points are typically 10 m from the real ones. It is flat out for 61% of the lap and real drivers for 69%, because they use more throttle in the middle of corners.

## What the set-ups show

Move one wing and the other end of the car usually complains. From the starting set-up, a degree more front wing costs a quarter of a second, because the rear can't keep up. Six degrees more rear wing gains 0.6 seconds, and in the model the front tyres then become the limit in far more of the corners. Moving the front wing up with it is worth a little more.

The search always asks for the most rear wing on offer. I don't believe that. The flap hides the extra drag on the straights in qualifying, which is real, but the model never lets the wing stall, which is not. Real teams stop sooner.

It also wants about 65% of the braking at the front. The likely reason is that heavy braking takes weight off the rear while the car is still turning, which leaves the rear tyres little to spare.

Two sizes in the model are assumed: how much of the downforce comes from the front wing, and how high the car's mass sits. I changed both by about a fifth. The advice barely moved: still the most rear wing, with 64% to 66% of the braking at the front.

## How the rain works

Nobody publishes how wet a track was. What can be measured is how quick the cars were. For every lap of the 2024 and 2026 races I took the lap times of cars with a clear road, removed the weight of their fuel, and worked out the grip that would give that time.

One grip number wasn't enough. On 16 wet laps the speed was typically 12.8 km/h out. Two changes brought that to 8.8 on the same laps, which were kept back for testing: the smoother line real cars take up the climb to the finish, where my drawn line had a kink, and 37% more of the tyre's grip used for acceleration on intermediates. I don't know the real cause of the second one. It came out nearly the same on full wet tyres, which were not used to find it.

Then I checked the pit stops. For 40 real tyre changes in 2026, the model's gain or loss was typically 4 seconds from what happened, and the worst was 30. So two plans a few seconds apart are a tie.

There is no slider for rain, because anything between those two races would be a guess.

**The hard tyre** is there too, but only 48 race laps on it were usable. It was 0.4 seconds a lap slower than the medium when new, with a likely range from 0.03 to 1.2. Its wear couldn't be measured, so it borrows the medium's. The search for the quickest plan leaves it out.

## How I built it

The lap comes first. Each bend has a highest speed for each axle, then one sweep forwards adds the engine and one backwards adds the brakes. It takes under a millisecond, so the page can work out a new lap while a slider is still moving. Race lap times are read from a small table of whole laps at different fuel loads and grip, which gives all 71 laps at once.

The car, the land and the air were built separately against one agreed plan of measurements, axes and functions, and then joined. The car is drawn from code to the sizes in the rules. It is not any team's.

Every line of air in the front wing view is calculated. The theory treats the wing as 120 short panels with a mirror image under the road, and the lines follow the speed it gives at each point. Nine checks cover it, including that no air passes through the road or the wing.

## Problems I ran into

### Better measurements didn't make a better lap

Going over a crest should make a car light. When I added that, the speed error on unseen laps grew from about 8 to 10 km/h. I blamed the heights, which came from car positions and are only good to about a metre.

The laser survey is far more precise, so I tried again, and the error was still 10 km/h. My explanation was wrong. The likely reason is that the model has no suspension, so it feels every crest at once and in full.

Banking on its own was worse as well, 8.2 against 7.8. The surveyed outline, hills, crests and banking together gave 7.5. That is a small gain, measured on laps I had already looked at several times, so I don't trust it. The survey is in the picture and not in the lap.

### The fit was quick in the wrong places

The first fitted car matched the speed trace and was still 0.7 seconds slow over the lap it was fitted to. Large misses were counted gently, and they all leaned the same way. Adding the lap time itself to the fit fixed that.

### Making it look real without making it up

Everything you see beside the track was measured. The kerbs repeat yellow, green and blue, as they do in Formula 1's photos of the 2025 and 2026 races. The 2017 survey showed only yellow and green. The blue may have been painted later, or the survey may have been too coarse to catch it. It does give the length of the pattern, about 2.5 metres, and a photo of a car beside a kerb agrees. Two things are simpler than the real ones. The photos show low steps on the outer half of some kerbs, while mine are flat because the survey measured them level with the road. The order of the colours also differs between kerbs, and I use one order for all of them.

At first I drew the ground in the survey's own colours. They are pale, and at every edge they run into each other, so on a good screen the grass came out in rainbow patches. Now the survey only decides what each half metre is made of, and every kind of ground has one colour from recent photos. Dry grass and bare soil both count as grass. Places the camera saw in shadow take whatever lies around them. The run-off inside the second corner was teal and green in 2017 and is dark blue in the photos, so I changed that one by hand. Where the blue ends towards the first corner is a guess.

The grain of the tarmac and the patches on a wet road are not measured. They are patterns I made, and they only change how the light falls.

Shade is worked out before the page loads. I looked at the car from 220 directions and counted how much of the sky each point can see. That gives the dark gaps under the floor and behind the wheels at no cost to a phone. If a phone still struggles, the page lowers the sharpness of the picture first, then that of the shadows.

### The survey was right but rough

The survey measures each edge of the road on its own every 5 metres, so an edge can jump by half a metre from one point to the next. Used directly, it made the track limits lumpy and knocked the cars from side to side.

The older outline had the opposite problem: a smooth shape, up to 6 metres from where the road really is. So I kept its shape and moved it slowly across to where the survey saw the road. The edges are now smoother than in either source, and tests check both the edges and the path of the cars.

### The land had cliffs in it

The first picture of the land had walls hundreds of metres high, because the first height of each row was stored wrongly. The road was missing as well, since its triangles faced down.

### A building stood on the track

Some map buildings are found by software in aerial photos, and one of them sat on the racing line. I kept only the ones people had drawn.

### The cameras lost the car

Trackside cameras are placed by testing sight lines round the real hills and buildings. The first set lost the car behind the grandstand for a third of one stretch. Moving where one camera hands over to the next raised the worst stretch to 92% visible.

### The driver found a loophole

In the first version the driver slowed down for corners by throwing the car sideways at 300 km/h. My car let it, because it kept its full downforce while sliding, which a real one would not. Ending the attempt at 15 degrees of slide made it learn to brake.

After that, some drivers still drove flat out into the first corner every time. Going off cost the same at any speed, so braking a little gained them nothing. Making a fast mistake cost more than a slow one fixed it.

## Limits

- Nobody outside a team can check what these set-up changes are really worth. Use the page to see how the parts of a car pull against each other, not to set up a real one.
- The front wing is a flat slice of a simple wing. A real one has several parts and swirling air at its tips.
- Most of a Formula 1 car's downforce comes from its floor. Ride height matters a great deal there, and no open data shows how much, so the floor can't be adjusted here.
- There is no suspension or tyre temperature.
- The driver that taught itself learned this car, not a real one. How fast its steering moves, how far it turns and what counts as a spin are my assumptions. It sees its exact speed and position, which no person does, and the road is the same every lap.
- In slow corners the car is too quick. At the slowest point of the six slowest corners it is typically 15 km/h faster than Norris's pole lap. The model does work out whether the front or rear tyres run out of grip first, but that rests on assumed sizes and no open data can check it, so the page no longer shows it.
- Both cars follow the same racing line whatever the set-up. It was worked out as the quickest for the car in my earlier project. I searched again with this car and found 0.13 seconds, with the line moving 7 cm on average, too little to refit everything for. If the car could put its wheels up to a metre further over the white lines on each side, which the rules allow, the model would find 1.4 seconds. It would also match the real pole lap less well, unless the car was fitted again.
- The lap model thinks the road is level from side to side, though the picture shows the real banking.
- No race has traffic. Safety cars appear only where they really came out in 2024.
- The rain can't be changed, and grip on a wet lap is the same all the way round.
- The car is from the rules used until 2025. In 2026 the flap was replaced by wings that move at both ends.

## Next steps

- Add a stall to the rear wing, once there is open data on a wing with a flap.
- Let the racing line change with the set-up, using the line finder from [what makes a lap fast](../09-what-makes-a-lap-fast/README.md).
- Test the surveyed road again on laps from a season the model has never seen.

## Sources

- [OpenF1](https://openf1.org/docs): laps, speed and car positions, CC BY-NC-SA 4.0.
- [TUM racetrack database](https://github.com/TUMFTM/racetrack-database): the outline the lap model drives.
- Formula 1, photos of the São Paulo Grand Prix in [2025](https://media.formula1.com/image/upload/c_fit,w_2400/q_auto/v1740000001/trackside-images/2025/F1_Grand_Prix_of_Brazil___Practice__Sprint_Qualifying/2245526610.webp) and [2026](https://media.formula1.com/image/upload/c_fit,w_2400/q_auto/v1740000001/trackside-images/2026/F1_Grand_Prix_of_Brazil___Practice/2303869236.webp): the colours of the kerbs. The photos themselves are not copied here.
- Prefeitura de São Paulo, [GeoSampa laser survey, 2017](https://registry.opendata.aws/pmsp-lidar/): road, kerbs, trees and roofs, GPL 3. `survey.json`, `barriers.json` and `ground.webp` in `docs/race-engineer/` are made from it and have the same licence.
- [OpenStreetMap](https://www.openstreetmap.org/copyright): buildings, the lake and the check on the track, © OpenStreetMap contributors, through [Overture Maps](https://overturemaps.org) and Daylight. The land file made from it is under the Open Database License.
- [Copernicus DEM GLO-30](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM): land heights, produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved.
- Perantoni and Limebeer, [Optimal control for a Formula One car with variable parameters](https://ora.ox.ac.uk/objects/uuid:db0437cc-0b4f-495d-96d5-524ea4bfda5e/files/m0745125c68504d40553beb40568db35a) (2014): how the driver's tyres slide and how easily its car turns.
- Schulman and others, [Proximal policy optimization algorithms](https://arxiv.org/abs/1707.06347) (2017): the learning method.
- [On learning racing policies with reinforcement learning](https://arxiv.org/html/2504.02420v2) (2025): the idea of paying the driver for distance covered.
- FIA, [2022 technical regulations](https://www.fia.com/sites/default/files/2022_formula_1_technical_regulations_-_iss_4_-_2021-04-30.pdf): wheelbase, width and the split of the weight.
- Mercedes, [Downforce in Formula One, explained](https://www.mercedesamgf1.com/news/feature-downforce-in-formula-one-explained): where the downforce comes from.
- Milliken and Milliken, [Race Car Vehicle Dynamics](https://saemobilus.sae.org/content/r-146/) (SAE): grip, load and balance.
- [three.js](https://threejs.org): the 3D drawing, MIT licence.

## Reproduce it

```bash
node projects/38-race-engineer/circuit.mjs                          # puts the hills on the track
NODE_USE_ENV_PROXY=1 node projects/38-race-engineer/laps.mjs        # real laps from OpenF1, about two minutes
node projects/38-race-engineer/fit.mjs                              # fits and tests the car, then writes what the page uses
node projects/38-race-engineer/pedals.mjs                           # the real pedals, and the check on the model's
NODE_USE_ENV_PROXY=1 node projects/38-race-engineer/wet.mjs         # rain and hard tyres
python projects/38-race-engineer/survey.py                          # road, kerbs and trees from the laser survey
PYTHONPATH=src python projects/38-race-engineer/line.py             # is the racing line the quickest for this car
python projects/38-race-engineer/ground.py                          # ground colours and barriers from the same survey
node projects/38-race-engineer/shade.mjs                            # shade on the car, after any change to its shape
python projects/38-race-engineer/land.py                            # land and buildings, about ten minutes the first time
python projects/38-race-engineer/plot.py
python projects/38-race-engineer/driver/learn.py 1                  # teaches a driver, about 20 minutes, then the same with 2. Needs torch and a C compiler
python projects/38-race-engineer/driver/stages.py                   # tests both and keeps the attempts for the page
```
