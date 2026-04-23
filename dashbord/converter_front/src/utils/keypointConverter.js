/**
 * MediaPipe Holistic results → OpenPose 1.3 JSON 변환
 * A단계: 프론트에서 직접 변환
 * C단계: Spring API 호출 결과로 교체 예정
 */

// OpenPose 25개 ← MediaPipe 인덱스 매핑 테이블
const POSE_MAP = [
  { mp: 0  },          //  0: Nose
  { calc: [11, 12] },  //  1: Neck       ← (LShoulder + RShoulder) / 2
  { mp: 12 },          //  2: RShoulder
  { mp: 14 },          //  3: RElbow
  { mp: 16 },          //  4: RWrist
  { mp: 11 },          //  5: LShoulder
  { mp: 13 },          //  6: LElbow
  { mp: 15 },          //  7: LWrist
  { calc: [23, 24] },  //  8: MidHip     ← (LHip + RHip) / 2
  { mp: 24 },          //  9: RHip
  { mp: 26 },          // 10: RKnee
  { mp: 28 },          // 11: RAnkle
  { mp: 23 },          // 12: LHip
  { mp: 25 },          // 13: LKnee
  { mp: 27 },          // 14: LAnkle
  { mp: 5  },          // 15: REye
  { mp: 2  },          // 16: LEye
  { mp: 8  },          // 17: REar
  { mp: 7  },          // 18: LEar
  { mp: 31 },          // 19: LBigToe
  { mp: 17 },          // 20: LSmallToe  ← 근사값
  { mp: 29 },          // 21: LHeel
  { mp: 32 },          // 22: RBigToe
  { mp: 18 },          // 23: RSmallToe  ← 근사값
  { mp: 30 },          // 24: RHeel
];

// MediaPipe 478개 중 OpenPose 70개 위치 인덱스
const FACE_70 = [
  // 윤곽선 17개
  127, 234, 93, 58, 172, 136, 149, 148, 152,
  377, 400, 378, 379, 365, 397, 288, 361,
  // 눈썹 10개 (좌5 + 우5)
  70, 63, 105, 66, 107, 336, 296, 334, 293, 300,
  // 코 9개
  168, 197, 5, 4, 75, 97, 2, 326, 290,
  // 눈 12개 (좌6 + 우6)
  33, 160, 158, 133, 153, 144, 362, 385, 387, 263, 373, 380,
  // 입술 20개
  61, 185, 40, 39, 37, 0, 267, 269, 270, 409,
  291, 375, 321, 405, 314, 17, 84, 181, 91, 146,
  // 동공 2개
  468, 473,
];

/** 두 랜드마크의 중간점을 픽셀 좌표(좌우 반전)로 반환: [x, y, c] */
function midpoint(lms, i, j, W, H) {
  const a = lms?.[i];
  const b = lms?.[j];
  if (!a || !b) return [0, 0, 0];
  return [
    +((1 - (a.x + b.x) / 2) * W).toFixed(3),
    +((a.y + b.y) / 2 * H).toFixed(3),
    +((a.visibility + b.visibility) / 2).toFixed(4),
  ];
}

/** MediaPipe Pose 33개 → OpenPose 25개, 플랫 배열 [x, y, c × 25] */
function convertPose(landmarks, W, H) {
  const flat = [];
  for (const entry of POSE_MAP) {
    if (entry.calc) {
      flat.push(...midpoint(landmarks, entry.calc[0], entry.calc[1], W, H));
    } else {
      const lm = landmarks?.[entry.mp];
      flat.push(
        lm ? +((1 - lm.x) * W).toFixed(3) : 0,
        lm ? +(lm.y * H).toFixed(3) : 0,
        lm ? +(lm.visibility ?? 1).toFixed(4) : 0,
      );
    }
  }
  return flat;
}

/** MediaPipe Hand 21개 → OpenPose 21개, 인덱스 동일하므로 단위 변환만 */
function convertHand(landmarks, W, H) {
  const flat = [];
  for (let i = 0; i < 21; i++) {
    const lm = landmarks?.[i];
    flat.push(
      lm ? +((1 - lm.x) * W).toFixed(3) : 0,
      lm ? +(lm.y * H).toFixed(3) : 0,
      lm ? 1 : 0,  // Hand는 visibility 없음 → 검출 시 1.0
    );
  }
  return flat;
}

/** MediaPipe Face 478개 → OpenPose 70개 선별 */
function convertFace(landmarks, W, H) {
  const flat = [];
  for (const idx of FACE_70) {
    const lm = landmarks?.[idx];
    flat.push(
      lm ? +((1 - lm.x) * W).toFixed(3) : 0,
      lm ? +(lm.y * H).toFixed(3) : 0,
      lm ? 1 : 0,
    );
  }
  return flat;
}

/**
 * MediaPipe results → OpenPose 1.3 JSON
 *
 * @param {object} results - MediaPipe Holistic 결과
 * @param {number} videoWidth
 * @param {number} videoHeight
 * @returns {object} OpenPose JSON
 */
export function convertToOpenPose(results, videoWidth, videoHeight) {
  const W = videoWidth;
  const H = videoHeight;

  return {
    version: 1.3,
    people: [{
      person_id: -1,
      pose_keypoints_2d:       convertPose(results.poseLandmarks, W, H),
      face_keypoints_2d:       convertFace(results.faceLandmarks, W, H),
      hand_left_keypoints_2d:  convertHand(results.leftHandLandmarks, W, H),
      hand_right_keypoints_2d: convertHand(results.rightHandLandmarks, W, H),
    }],
  };
}
