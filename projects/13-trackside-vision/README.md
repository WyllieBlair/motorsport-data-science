# Trackside computer vision

**Question:** can gaps and racing lines be measured from video?

**Answer:** gaps, roughly. Racing lines, not yet. From one onboard camera, the distance to the car ahead was typically within 7% of GPS, or about 6 metres. Its sideways position was typically 1.3 metres out, which is too much to compare racing lines. A distance was available in 88% of the frames.

![Distance to the car ahead from the camera and from GPS, over three passes](../../docs/assets/trackside-vision.png)

## Why it matters

Teams have GPS for their own cars, but video is everywhere. If gaps could be measured from pictures, any footage would become data.

## The footage

The video is from the [RACECAR dataset](https://github.com/linklab-uva/RACECAR_DATA), recorded by driverless Indy cars at Las Vegas Motor Speedway in January 2022. It is free to use for non-commercial work with credit. One recording has both a front camera and GPS for both cars, so every camera measurement can be checked.

![Three frames with the detected car, and the distance from the camera and from GPS](../../docs/assets/trackside-vision-frames.jpg)

*Frames from the RACECAR dataset (Kulkarni and others, 2023), [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/), cropped with boxes added. Each has a typical error for its distance, not the best one.*

## Results

The car's size and the camera's aim were set on the first two passes. These are the other three, up to 140 metres.

| Distance | Frames | With a distance | Typical error | Nine in ten within | Sideways error |
|---|---|---|---|---|---|
| Under 50 m | 100 | 86% | 8.5% | 20% | 0.8 m |
| 50 to 80 m | 129 | 96% | 5.2% | 12% | 0.8 m |
| 80 to 110 m | 453 | 92% | 8.2% | 20% | 1.8 m |
| 110 to 140 m | 104 | 62% | 4.6% | 13% | 1.3 m |
| **All** | **786** | **88%** | **7.0%** | **17%** | **1.3 m** |

- **In time:** the gap was typically within 0.2 seconds.
- **False alarms:** the detector reported a car in 13 of 600 frames where none was in view. The score needed to start following a car was raised after seeing these frames, so expect a few more elsewhere.
- **First version:** one look at each car instead of six gave a distance in 49% of frames, with a similar typical error of 6.8%.
- **Against a guess:** always answering with the average distance from the first two passes was typically 10% out. It does better from 80 to 110 metres, because that average falls in that range.

## Can it keep up with the camera?

Yes, with a trade-off. The camera takes about eight pictures a second, so a live system has 127 milliseconds for each. Times are for following one car on four processor cores, without a graphics card. Searching the whole picture for a new car takes longer.

| Setting | Time a frame | With a distance | Typical error | Nine in ten within | False alarms in 600 |
|---|---|---|---|---|---|
| Larger network, six looks (used above) | 153 ms | 88% | 7.0% | 17% | 13 |
| Smaller network, six looks | 60 ms | 74% | 4.7% | 16% | 46 |
| Larger network, two looks | 51 ms | 64% | 7.3% | 21% | 7 |

The smaller network, EfficientDet-Lite0, is fast enough and just as accurate when it finds the car. It finds it less often, and raises over three times as many false alarms. Its lower typical error may partly come from missing the harder frames.

## Method

1. **Detect:** EfficientDet-Lite2, a small network trained by Google on everyday photographs, looks for a vehicle. It was not trained on racing cars.
2. **Look closer:** six looks at the same spot, at three zooms, plain and mirrored. At least two must see the car, and the middle box is used.
3. **Follow:** once a car is found, only the area around it is searched, and a sudden change of size is rejected.
4. **Convert to metres:** a car that looks half as big is twice as far away. The lens distortion is removed first.
5. **Smooth:** fit a line through the last two seconds of measurements, which also covers short gaps. No later frames are used.
6. **Place it on the map:** add the distance and direction to the camera car's own GPS position, and compare with the other car's GPS.

## Limits

- **Onboard, not trackside:** the plan was a fixed camera, but no free footage with known positions was found.
- **One recording:** one track, one pair of cars and five passes. The three test passes are too few to say how it does elsewhere.
- **Loose boxes:** the box often misses the front wing or the top of the car, and that turns straight into distance error.
- **Errors come in long runs, not at random.** For about 15 seconds of pass 3 the camera read roughly 20% too far. The car was seen squarely from behind there, which makes it look narrower. Correcting for the viewing angle was tried and did not help.
- **GPS is not perfect either,** and the two cars' clocks may differ slightly.

## Next steps

- **Done:** a setting fast enough for live use, with its speed measured.
- **Tried, a side camera:** the same recording has cameras facing sideways, which could time the moment one car draws level with another. On 146 frames with the car within 45 metres, the detector reported a car in 102, once the camera car's own wheel was painted out. But the direction it gave differed from GPS by about 19 degrees within ten metres, and the difference changed from pass to pass. The camera's lens distortion was not known, and nothing showed whether the camera or GPS was wrong, so it is not used.
- **Not possible yet, a trackside camera:** it needs free footage from a fixed camera with known car positions. None was found. Race broadcasts are copyrighted, so they are not used.
- **Still open, a detector trained on racing cars:** this footage shows one car on one track, so training on it would teach the network that car and not racing cars in general. Of the nine two-car recordings in the dataset, this is the only one with pictures and GPS for both.

## Reproduce it

Install the repo as described in the [main README](../../README.md). The analysis runs from the saved detections:

```bash
python run.py
```

To repeat the detection, install the extra tools with `pip install -e "../..[vision]"`, then download the [recording](https://racecar-dataset.s3.us-west-2.amazonaws.com/RACECAR-ROS2/S5/M-MULTI-SLOW-KAIST/M-MULTI-SLOW-KAIST.db3) (30 GB) and the [network](https://storage.googleapis.com/mediapipe-models/object_detector/efficientdet_lite2/float32/latest/efficientdet_lite2.tflite) (23 MB):

```bash
python extract.py M-MULTI-SLOW-KAIST.db3
python detect.py efficientdet_lite2.tflite
```

The faster settings add a name and the zooms to use, such as `python detect.py efficientdet_lite0.tflite lite0 3,4,5` or `python detect.py efficientdet_lite2.tflite two 4`. The smaller network is [here](https://storage.googleapis.com/mediapipe-models/object_detector/efficientdet_lite0/float32/latest/efficientdet_lite0.tflite).

The method is in [`src/racelab/vision.py`](../../src/racelab/vision.py).
