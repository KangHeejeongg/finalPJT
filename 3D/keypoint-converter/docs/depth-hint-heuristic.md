# Depth Hint 휴리스틱 초안

`depth_hint`는 프론트 뷰 렌더링을 위한 pseudo depth입니다. 실제 3D 복원이 아닙니다.

좌표 규칙:

```text
z가 클수록 카메라에 가까움
```

초기 v1 규칙:

1. 부위별 기본 depth를 부여합니다.
2. 손 중심이 몸통 polygon 안에 들어오면 해당 손과 연결된 손목/팔꿈치를 앞으로 이동합니다.
3. 손 중심이 얼굴 bounding box 안에 들어오면 해당 손을 얼굴보다 앞으로 이동합니다.
4. 양손 bounding box가 겹치면 화면상 더 크게 보이는 손을 앞으로 둡니다.
5. confidence가 낮은 keypoint는 이전 프레임의 depth를 유지합니다.
6. EMA 방식으로 시간축 smoothing을 적용합니다.

권장 출력 구조:

```json
{
  "depth_hint": {
    "pose": { "shape": [42, 25, 2], "values": [] },
    "face": { "shape": [42, 70, 2], "values": [] },
    "left_hand": { "shape": [42, 21, 2], "values": [] },
    "right_hand": { "shape": [42, 21, 2], "values": [] }
  }
}
```

각 값의 의미:

```text
[z, confidence]
```
