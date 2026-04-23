# FastAPI Integration Handoff

This document is for another developer or coding assistant setting up the FastAPI side of this project.

The Spring Boot backend receives MediaPipe landmark data from the React frontend, converts it to OpenPose-like JSON, and forwards it to FastAPI for inference.

## Project Paths

Spring backend:

```text
dashbord/converter
```

React frontend:

```text
dashbord/converter_front
```

Important Spring files:

```text
src/main/resources/application.yaml
src/main/java/com/e104/converter/domain/inference/controller/InferenceController.java
src/main/java/com/e104/converter/global/client/FastApiClient.java
src/main/java/com/e104/converter/domain/inference/service/KeypointConvertService.java
src/main/java/com/e104/converter/global/converter/MediaPipe2OpenPoseConverterV2.java
src/main/java/com/e104/converter/domain/inference/dto/OpenPoseResponseDTO.java
```

## Runtime Ports

Default ports used by the current setup:

```text
React Vite frontend: http://localhost:5173
Spring backend:      http://localhost:8080
FastAPI server:      http://localhost:8000
```

Spring reads the FastAPI base URL from:

```yaml
fastapi:
  url: http://localhost:8000
```

If the FastAPI server runs on another host or port, update:

```text
dashbord/converter/src/main/resources/application.yaml
```

or provide an environment/profile override.

## Spring Endpoints Called By Frontend

The React frontend calls Spring, not FastAPI directly.

### Single-frame inference

```http
POST http://localhost:8080/api/inference
```

Request body is MediaPipe-shaped data:

```json
{
  "poseLandmarks": [
    { "x": 0.5, "y": 0.3, "z": -0.01, "visibility": 0.99 }
  ],
  "leftHandLandmarks": [
    { "x": 0.45, "y": 0.6, "z": 0.0, "visibility": 0.0 }
  ],
  "rightHandLandmarks": [],
  "faceLandmarks": [],
  "videoWidth": 1920,
  "videoHeight": 1080
}
```

Spring converts this to OpenPose-like JSON and forwards it to FastAPI:

```http
POST {fastapi.url}/inference
```

### Recorded sequence inference

```http
POST http://localhost:8080/api/inference/record
```

Request body:

```json
{
  "frames": [
    {
      "poseLandmarks": [],
      "leftHandLandmarks": [],
      "rightHandLandmarks": [],
      "faceLandmarks": [],
      "videoWidth": 1920,
      "videoHeight": 1080
    }
  ]
}
```

Spring converts every frame to OpenPose-like JSON and forwards the list to FastAPI:

```http
POST {fastapi.url}/inference/record
```

Important: the body sent to FastAPI for `/inference/record` is a raw JSON array, not an object with a `frames` field.

## FastAPI Endpoints To Implement

The FastAPI app should expose these endpoints:

```http
POST /inference
POST /inference/record
```

Recommended minimal signatures:

```python
from typing import Any
from fastapi import FastAPI

app = FastAPI()

@app.post("/inference")
async def inference(frame: dict[str, Any]):
    return {"ok": True, "result": None}

@app.post("/inference/record")
async def inference_record(frames: list[dict[str, Any]]):
    return {"ok": True, "frame_count": len(frames), "result": None}
```

Spring returns the FastAPI response body directly to the frontend.

## JSON Shape Sent To FastAPI

Spring sends OpenPose-like JSON with snake_case keypoint fields.

Single frame example:

```json
{
  "version": 1.3,
  "people": [
    {
      "person_id": -1,
      "pose_keypoints_2d": [960.0, 324.0, 0.99],
      "face_keypoints_2d": [901.0, 210.0, 1.0],
      "hand_left_keypoints_2d": [700.0, 640.0, 1.0],
      "hand_right_keypoints_2d": [1100.0, 650.0, 1.0],
      "pose_keypoints_3d": [960.0, 324.0, -0.01, 0.99],
      "face_keypoints_3d": [901.0, 210.0, -0.02, 1.0],
      "hand_left_keypoints_3d": [700.0, 640.0, 0.0, 1.0],
      "hand_right_keypoints_3d": [1100.0, 650.0, 0.0, 1.0]
    }
  ]
}
```

The actual arrays are longer:

```text
pose_keypoints_2d:        25 * 3 = 75 numbers
face_keypoints_2d:        70 * 3 = 210 numbers
hand_left_keypoints_2d:   21 * 3 = 63 numbers
hand_right_keypoints_2d:  21 * 3 = 63 numbers

pose_keypoints_3d:        25 * 4 = 100 numbers
face_keypoints_3d:        70 * 4 = 280 numbers
hand_left_keypoints_3d:   21 * 4 = 84 numbers
hand_right_keypoints_3d:  21 * 4 = 84 numbers
```

2D arrays are packed as:

```text
[x0, y0, confidence0, x1, y1, confidence1, ...]
```

3D arrays are packed as:

```text
[x0, y0, z0, confidence0, x1, y1, z1, confidence1, ...]
```

For `/inference/record`, FastAPI receives:

```json
[
  {
    "version": 1.3,
    "people": [
      {
        "person_id": -1,
        "pose_keypoints_2d": [],
        "face_keypoints_2d": [],
        "hand_left_keypoints_2d": [],
        "hand_right_keypoints_2d": [],
        "pose_keypoints_3d": [],
        "face_keypoints_3d": [],
        "hand_left_keypoints_3d": [],
        "hand_right_keypoints_3d": []
      }
    ]
  }
]
```

## Snake Case Requirement

FastAPI receives snake_case OpenPose fields:

```text
person_id
pose_keypoints_2d
face_keypoints_2d
hand_left_keypoints_2d
hand_right_keypoints_2d
pose_keypoints_3d
face_keypoints_3d
hand_left_keypoints_3d
hand_right_keypoints_3d
```

Spring enforces this through `@JsonProperty` in `OpenPoseResponseDTO`.

`FastApiClient` also converts DTO objects through Jackson before sending:

```java
objectMapper.convertValue(body, Object.class)
```

That conversion is intentional. Do not remove it unless the FastAPI payload is verified to remain snake_case.

## Current Converter Version

The active Spring bean is:

```text
MediaPipe2OpenPoseConverterV2
```

Location:

```text
src/main/java/com/e104/converter/global/converter/MediaPipe2OpenPoseConverterV2.java
```

The old converter was kept as:

```text
MediaPipe2OpenPoseConverterV1
```

`V1` is not registered as a Spring bean.

`KeypointConvertService` injects `MediaPipe2OpenPoseConverterV2`, so FastAPI receives V2 output.

## Conversion Notes

Hand conversion is direct:

```text
OpenPose x = MediaPipe x * videoWidth
OpenPose y = MediaPipe y * videoHeight
confidence = 1.0
```

Hand indices are kept as-is:

```text
MediaPipe hand 0..20 -> OpenPose hand 0..20
```

Pose conversion maps MediaPipe pose landmarks to OpenPose BODY_25.

Face conversion maps MediaPipe FaceMesh landmarks to OpenPose face-70 using the `FACE_70` mapping in:

```text
src/main/java/com/e104/converter/global/constants/KeypointMappingConstants.java
```

## Running Locally

Start FastAPI first:

```bash
uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

Start Spring:

```bash
cd dashbord/converter
./gradlew bootRun
```

On Windows PowerShell:

```powershell
cd dashbord/converter
.\gradlew.bat bootRun
```

Start React:

```bash
cd dashbord/converter_front
npm run dev -- --host 127.0.0.1
```

## Quick Curl Checks

Check FastAPI directly:

```bash
curl -X POST http://localhost:8000/inference \
  -H "Content-Type: application/json" \
  -d '{"version":1.3,"people":[{"person_id":-1,"pose_keypoints_2d":[],"face_keypoints_2d":[],"hand_left_keypoints_2d":[],"hand_right_keypoints_2d":[],"pose_keypoints_3d":[],"face_keypoints_3d":[],"hand_left_keypoints_3d":[],"hand_right_keypoints_3d":[]}]}'
```

Check Spring-to-FastAPI sequence path:

```bash
curl -X POST http://localhost:8080/api/inference/record \
  -H "Content-Type: application/json" \
  -d '{"frames":[{"poseLandmarks":[],"leftHandLandmarks":[],"rightHandLandmarks":[],"faceLandmarks":[],"videoWidth":640,"videoHeight":360}]}'
```

The second command will make Spring convert the empty MediaPipe frame to an OpenPose-shaped frame and then call FastAPI `/inference/record`.

## Common Integration Problems

### FastAPI returns 422

Most likely the FastAPI endpoint schema does not match the body shape.

Remember:

```text
/inference receives one object
/inference/record receives a raw list of objects
```

If FastAPI expects `{"frames": [...]}` for `/inference/record`, it will reject Spring's current request.

Either change FastAPI to accept a list, or change `FastApiClient.inferenceAll` deliberately.

### Spring says FastAPI connection failed

Check:

```text
application.yaml fastapi.url
FastAPI port
FastAPI host binding
firewall/network if running across machines
```

If Spring runs in WSL and FastAPI runs on Windows, `localhost` may not mean the same network namespace. Use the reachable host IP.

### FastAPI receives camelCase fields

It should not. The intended fields are snake_case.

Check:

```text
OpenPoseResponseDTO @JsonProperty annotations
FastApiClient.toJsonBody(...)
```

### Hand left/right looks swapped

This can happen when MediaPipe handedness changes during crossed-hand motion. The converter currently trusts MediaPipe's `leftHandLandmarks` and `rightHandLandmarks` inputs.

For debugging, compare:

```text
predicted left vs label left
predicted right vs label right
```

against a swapped comparison:

```text
predicted left vs label right
predicted right vs label left
```

## Accuracy Dashboard Context

There is also an accuracy dashboard under the React app.

It compares:

```text
MediaPipe output -> Spring converter V2 -> generated OpenPose
```

against:

```text
static NIA/OpenPose *_keypoints.json labels
```

The dashboard can visualize generated OpenPose vs ground-truth OpenPose with overlay colors:

```text
Generated OpenPose: red
Ground truth OpenPose: cyan
```

This dashboard is useful for debugging coordinate shape before connecting a real model in FastAPI.

