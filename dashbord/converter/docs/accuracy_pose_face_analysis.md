# Pose/Face Accuracy Analysis

## Context

This note analyzes the current dashboard result without changing code.

The current evaluation compares:

1. browser MediaPipe Holistic output
2. Spring `MediaPipe2OpenPoseConverter` converted OpenPose-style output
3. original NIA/OpenPose `*_keypoints.json` label data

Accuracy is currently calculated as a PCK-like metric:

- only label keypoints with confidence `> 0` are evaluated
- predicted keypoints with confidence `<= 0` are counted as missed
- a keypoint is considered correct if the 2D pixel distance is within `20px`
- part accuracy = matched keypoints / total valid label keypoints
- overall accuracy is weighted by the number of evaluated keypoints

Current result summary:

| Metric | Average |
| --- | ---: |
| Overall accuracy | 77.07% |
| Pose accuracy | 43.81% |
| Face accuracy | 79.33% |
| Left hand accuracy | 94.36% |
| Right hand accuracy | 91.85% |
| MPJPE | 52.01 px |

## Main Observation

Hands are very high, especially left hand at `94.36%` and right hand at `91.85%`.

Face is stable around `79%`, but still lower than hands.

Pose is much lower at `43.81%`.

This suggests the pipeline is not completely broken. If width/height scaling, frame pairing, or left/right orientation were globally wrong, hand accuracy would also collapse. The problem is more likely localized to pose mapping, pose confidence/visibility, OpenPose-vs-MediaPipe definition differences, and face landmark index compatibility.

## Likely Causes For Low Pose Accuracy

### 1. BODY_25 and MediaPipe pose definitions are not exactly equivalent

The converter maps MediaPipe's 33 pose landmarks to OpenPose BODY_25 using `POSE_MAP`.

Some points are direct mappings, but some OpenPose points do not exist exactly in MediaPipe:

- `Neck` is calculated as midpoint of left/right shoulders
- `MidHip` is calculated as midpoint of left/right hips
- foot-related points are approximated from MediaPipe foot landmarks

Even when the mapping is logically reasonable, OpenPose labels and MediaPipe predictions may place points at slightly different anatomical definitions. With a strict `20px` threshold, small systematic offsets can become many misses.

This especially affects pose because body keypoints are sparse. A few consistently shifted joints can drop the pose percentage quickly.

### 2. Pose confidence uses MediaPipe `visibility`, not OpenPose confidence

For pose, the converter writes:

```java
result.add(lm.getVisibility());
```

The evaluator only requires predicted confidence `> 0`, so most visible landmarks are included. However, MediaPipe `visibility` is not the same semantic value as OpenPose confidence.

This does not directly lower accuracy when visibility is positive, but it makes the converted output less OpenPose-like. If later thresholds or FastAPI behavior depend on confidence magnitude, pose may behave differently from real OpenPose.

### 3. OpenPose labels may be generated from the original image resolution or slightly different frame crop

The converter turns normalized MediaPipe coordinates into pixels using:

```java
x = normalizedX * videoWidth
y = normalizedY * videoHeight
```

If the displayed/decoded video dimensions differ from the dimensions used to create the label JSON, pose points can shift by enough pixels to miss the `20px` threshold.

Hands can still look good in this situation if hands occupy a smaller local area and MediaPipe/OpenPose happen to agree more tightly there, but pose, especially shoulders/hips/feet, can suffer.

Recommended check, without changing logic:

- compare `videoEl.videoWidth/videoHeight` with the image/video size used by NIA labels
- inspect several label coordinates for nose, shoulders, hips, wrists against converted coordinates

### 4. Frame alignment may be good enough globally, but pose is more sensitive to temporal mismatch

The evaluator pairs frames by index scaling:

```java
predictedIndex = round(labelIndex * (predictedCount - 1) / (labelCount - 1))
```

In the copied result, `Compared frames == Label frames` for every row, so frame counts match. Still, exact decoded timestamps can differ slightly from label extraction timestamps.

Hands may remain accurate when motion is slow or localized, while pose can drop if shoulders, arms, or torso move between sampled frames. A 1-frame mismatch can easily exceed `20px` for larger body joints.

### 5. OpenPose BODY_25 foot mappings are probably weak

Current mappings include:

- OpenPose `LSmallToe` mapped from MediaPipe index `17`
- OpenPose `RSmallToe` mapped from MediaPipe index `18`

MediaPipe pose indices `17` and `18` are around pinky/finger landmarks in the pose model, not necessarily a clean equivalent to BODY_25 small toe points depending on the exact MediaPipe pose index interpretation. If these are wrong, foot keypoints will consistently fail.

Because BODY_25 has 25 points, several bad foot/ear/eye mappings can significantly reduce pose accuracy.

Recommended check:

- compute pose accuracy excluding foot keypoints
- compute per-keypoint pose accuracy for BODY_25 indices
- inspect whether failures concentrate on toes, heels, ears, or calculated neck/hip

## Likely Causes For Face Being Lower Than Hands

### 1. MediaPipe face mesh 478-to-OpenPose-70 mapping may not match OpenPose face-70 order exactly

The converter uses `FACE_70`, a selected list of MediaPipe FaceMesh indices, and outputs them as OpenPose face-70.

This is the biggest face-specific risk.

OpenPose face-70 has a particular landmark order:

- jawline
- eyebrows
- nose
- eyes
- mouth

MediaPipe FaceMesh uses a different topology and different landmark definitions. Even if selected points visually look close, the exact index order and anatomical point definition may not match OpenPose's 70 landmarks.

The face result around `79%` suggests the mapping is partially correct, but not perfect.

### 2. Face threshold is strict relative to landmark density

Face landmarks are dense and close together. A `20px` threshold sounds forgiving, but face points around eyelids, mouth, nose bridge, and jawline can differ systematically between OpenPose and MediaPipe.

If the selected FaceMesh point is consistently near but not exactly the OpenPose point, it may pass for larger face areas and fail around detailed regions.

### 3. Face confidence is hard-coded to `1.0`

The converter always sets face confidence to `1.0` when landmarks exist:

```java
result.add(1.0);
```

This means every mapped face point is evaluated as predicted. If MediaPipe returns a face mesh but some points are inaccurate, they still count. This can lower face accuracy compared to a detector that suppresses uncertain points.

Hands also use `1.0`, but hand topology has a direct 21-point correspondence, so the hard-coded confidence is less harmful there.

## Why Hands Are Much Higher

Hands are probably high because MediaPipe Hands has 21 landmarks and OpenPose hand format also uses 21 landmarks. The topology and order are much closer than pose BODY_25 or face-70.

In other words:

- hand: MediaPipe 21 -> OpenPose hand 21, mostly direct
- pose: MediaPipe 33 -> OpenPose BODY_25, mixed direct/calculated/approximate
- face: MediaPipe 478 -> OpenPose face 70, selected subset with topology mismatch risk

So the score pattern is internally consistent.

## The One Suspicious Outlier

`NIA_SL_WORD1518_REAL01_F` has:

- Overall accuracy: `76.51%`
- Face accuracy: `79.17%`
- Left hand accuracy: `100.00%`
- Right hand accuracy: `84.56%`
- MPJPE: `139.07 px`

The accuracy is not catastrophic, but MPJPE is extremely high compared with the other videos around `46-48px`.

This usually means a subset of keypoints is very far away while many points still pass the threshold. Possible causes:

- one body part is flipped or badly localized for some frames
- a few face/pose landmarks jump to wrong positions
- label frame and predicted frame are aligned by count but not by actual content
- one person/face detection momentarily drifts

Recommended check:

- inspect per-part MPJPE for this video, not only overall MPJPE
- inspect a few frames where distance is largest

## Most Useful Next Diagnostics

No code changes are suggested here, but these diagnostics would isolate the cause:

1. Add per-keypoint accuracy for pose BODY_25 indices.
2. Add per-face-region accuracy: jaw, eyebrow, nose, eyes, mouth.
3. Compare one frame visually by overlaying converted predicted points and label points.
4. Test pose accuracy excluding foot keypoints.
5. Test face accuracy with a larger threshold such as `30px` or `40px` only for analysis.
6. Verify label image/video resolution against `videoEl.videoWidth` and `videoEl.videoHeight`.
7. Verify whether OpenPose labels were generated on mirrored or original video orientation.

## Current Best Guess

The low pose score is most likely caused by a combination of:

- BODY_25 vs MediaPipe pose landmark definition mismatch
- weak or approximate foot/extra BODY_25 mappings
- strict `20px` threshold for body joints
- possible small frame/timestamp or resolution differences

The face score is most likely caused by:

- imperfect MediaPipe FaceMesh 478-to-OpenPose face-70 index mapping
- different landmark definitions between FaceMesh and OpenPose
- all detected face points being emitted with confidence `1.0`

The current results do not suggest a total coordinate-system failure, because both hands are consistently high.

