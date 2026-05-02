# 단어 Keypoint JSON 스키마 초안

결과 파일은 단어 기준으로 하나씩 저장합니다.

```text
data/words/{word}.json
```

최상위 구조는 아래 형태를 기준으로 합니다.

```json
{
  "schema_version": "sign-word-keypoints/v1",
  "word": "왼쪽",
  "sample": {}
}
```

각 단어 파일에는 대표 `sample` 하나만 유지합니다. 대표 sample 선택 우선순위는 아래와 같습니다.

```text
AIHub_F > corpus
```

각 sample에는 아래 정보를 포함합니다.

- `sample_id`
- `source`
- `segment`
- `keypoint_layout`
- `spaces`
- `render`
- `keypoints`
- `processing`

depth 관련 데이터는 의도적으로 분리합니다.

- `calibrated_3d`: AIHub 원본에 포함된 보정 3D입니다.
- `estimated_3d`: 나중에 2D-to-3D lifting 모델로 생성할 추정 3D입니다.
- `depth_hint`: 휴리스틱으로 생성한 렌더링 전용 pseudo depth입니다.
