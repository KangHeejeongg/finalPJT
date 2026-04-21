# 데이터 파이프라인 설계 의도

## AIHUB 데이터 구조 이해

AIHUB 한국어 수어 영상(dataSetSn=103)은 크게 두 종류:

| 종류 | 내용 | 우리가 쓰는 곳 |
|---|---|---|
| **문장(SEN)** | 자연어 문장을 수어로 표현한 영상 + keypoint + morpheme(글로스) | CTC 학습 keypoint, 글로스 레이블 |
| **단어(WORD)** | 단어 하나씩 5각도로 촬영한 영상 + morpheme | word_db 클립 추출 |

### zip 내부 경로가 zip마다 다른 이유
AIHUB가 배포 시기마다 내부 폴더 구조를 바꿨음.
`config.KEYPOINT_ZIP_PREFIX` 딕셔너리로 zip 파일 → 내부 prefix 매핑을 관리.

---

## word_db.json 빌드 흐름

```
[원천]01_real_word_video.zip      → F각도 클립 추출 → word_clips/{글로스}.mp4
[라벨]01_real_word_morpheme.zip   → 글로스 레이블 파싱  ↗
[라벨]01_real_sen_morpheme.zip    → 문장 글로스에서 추가 어휘 보충
[라벨]09_real_sen_morpheme.zip    ↗

→ word_db.json = {글로스: "word_clips/{글로스}.mp4"}
```

F각도(정면)만 추출하는 이유: Speech-to-Sign 재생 시 단일 앵글이 자연스럽기 때문.

### unified_db_builder가 생긴 이유
초기에 `word_db_builder.py`(단어용)와 `sentence_gloss_db_builder.py`(문장용)가 분리되어 있었는데,
어휘가 중복되고 관리 포인트가 두 개였음. `unified_db_builder.py` 하나로 통합.

---

## 글로스 어휘 파생 구조

```
word_db.json 키 목록
    → vocab.json         (CTC 출력 레이블, <blank>/<unk> 포함)
    → RAG 임베딩 인덱스   (ko-sroberta로 각 글로스 임베딩 → cache/gloss_embeddings.npz)
    → T5 k2g 학습 필터   (word_db에 있는 글로스만 target으로 사용)
```

모든 컴포넌트가 같은 어휘를 공유하므로, word_db가 바뀌면 `unified_db_builder` 재실행만으로 전체 갱신.

---

## GKSL 데이터 구조

```
GKSL-dataset/dataset/
  GKSL3k_original.csv    # 3,000쌍: 원본 NIA-2020 글로스-자연어 쌍
  GKSL13k_augmented.csv  # 13,000쌍: back-translation 등으로 증강
```

컬럼:
- `Gloss level Korean Sign Language (GKSL) sentence`: 글로스 시퀀스
- `Word level Korean Language (WKL) sentence`: 자연어 한국어

### 증강 데이터 처리 방침
원본 3K는 train/val 분리, 증강 13K는 train에만 사용.
이유: 증강 데이터는 원본 패턴을 기반으로 만들어져 val에 넣으면 과적합 측정이 불정확.

---

## keypoint 피처 설계

```
134차원 = pose(25×2) + hand_left(21×2) + hand_right(21×2)
```

- confidence 제외: 노이즈로 작용, 정보량 대비 손해
- x/y 좌표만: confidence 포함 시 (134→201차원) 모델 복잡도 증가 대비 효과 미미
- 정규화: 어깨 중심 상대좌표 + 어깨 너비 스케일링 → 카메라 거리/화면 위치 불변
