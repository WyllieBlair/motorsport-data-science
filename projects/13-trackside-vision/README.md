# Trackside computer vision

**Question:** can gaps and racing lines be measured from video?

**Answer:** gaps, roughly. Racing lines, not yet. From one onboard camera, the distance to the car ahead was typically within 7% of GPS, or about 5 metres. Its sideways position was typically 1.3 metres out, which is too much to compare racing lines. A distance was available in half of the frames.

![Distance to the car ahead from the camera and from GPS, over three passes](../../docs/assets/trackside-vision.png)

## The footage

The video is from the [RACECAR dataset](https://github.com/linklab-uva/RACECAR_DATA), recorded by driverless Indy cars at Las Vegas Motor Speedway in January 2022. It is free to use for non-commercial work with credit. One recording has both a front camera and GPS for both cars, so every camera measurement can be checked.

![Three frames with the detected car, and the distance from the camera and from GPS](../../docs/assets/trackside-vision-frames.jpg)

*Frames from the RACECAR dataset (Kulkarni and others, 2023), [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/), cropped with boxes added. Each has a typical error for its distance, not the best one.*

## Results

The car's size and the camera's aim were set on the first two passes. These are the other three, up to 140 metres.

| Distance | Frames | With a distance | Typical error | Nine in ten within | Sideways error |
|---|---|---|---|---|---|
| Under 50 m | 100 | 47% | 8.5% | 14% | 0.7 m |
| 50 to 80 m | 129 | 71% | 7.6% | 14% | 1.3 m |
| 80 to 110 m | 453 | 46% | 6.4% | 18% | 1.8 m |
| 110 to 140 m | 104 | 35% | 4.5% | 10% | 1.7 m |
| **All** | **786** | **49%** | **6.8%** | **15%** | **1.3 m** |

- **In time:** the gap was typically within 0.2 seconds.
- **False alarms:** the detector reported a car in 11 of 600 frames where none was in view.
- **Against a guess:** always answering with the average distance from the first two passes was typically 12% out. It does better from 80 to 110 metres, because that average falls in that range.

## Method

1. **Detect:** EfficientDet-Lite2, a small network trained by Google on everyday photographs, looks for a vehicle. It was not trained on racing cars.
2. **Follow:** once a car is found, only the area around it is searched, and a sudden change of size is rejected.
3. **Convert to metres:** a car that looks half as big is twice as far away. The lens distortion is removed first.
4. **Smooth:** fit a line through the last two seconds of measurements. No later frames are used, so it could run live.
5. **Place it on the map:** add the distance and direction to the camera car's own GPS position, and compare with the other car's GPS.

## Limits

- **Onboard, not trackside:** the plan was a fixed camera, but no free footage with known positions was found.
- **One recording:** one track, one pair of cars and five passes. The three test passes are too few to say how it does elsewhere.
- **Loose boxes:** the box often misses the front wing or the top of the car, and that turns straight into distance error.
- **Missed frames come in bunches,** on stretches where the car is far away, in shadow or against the sun.
- **GPS is not perfect either,** and the two cars' clocks may differ slightly.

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

The method is in [`src/racelab/vision.py`](../../src/racelab/vision.py).
