import * as THREE from 'three';

import type { ViewerFrame } from './avatarTypes';
import { datasetToWorld, getKeypoint3D, remapClamped } from './keypointUtils';

export const FACE_MODES = ['natural', 'faithful'] as const;
export const DEFAULT_FACE_MODE = 'natural';

export type FaceMode = (typeof FACE_MODES)[number];

export type HeadPose = {
  headPitch: number;
  headRoll: number;
  headYaw: number;
  neckPitch: number;
  neckRoll: number;
  neckYaw: number;
};

export type HeadFaceResult = {
  headPose: HeadPose;
  morphs: Record<string, number>;
};

export type TorsoBasis = {
  forward: THREE.Vector3;
  side: THREE.Vector3;
  up: THREE.Vector3;
};

const WORLD_UP = new THREE.Vector3(0, 1, 0);
const WORLD_FORWARD = new THREE.Vector3(0, 0, 1);
const WORLD_SIDE = new THREE.Vector3(1, 0, 0);

const safeNormalize = (vector: THREE.Vector3, fallback: THREE.Vector3) => {
  if (vector.lengthSq() < 1e-8) {
    return fallback.clone();
  }

  return vector.normalize();
};

export const buildTorsoBasisFromPose3D = (pose3d: readonly number[]): TorsoBasis => {
  const neck = getKeypoint3D(pose3d, 1);
  const leftShoulder = getKeypoint3D(pose3d, 5);
  const rightShoulder = getKeypoint3D(pose3d, 2);
  const leftHip = getKeypoint3D(pose3d, 12);
  const rightHip = getKeypoint3D(pose3d, 9);

  const shoulderSide = datasetToWorld(rightShoulder.clone().sub(leftShoulder));
  const hipCenter = leftHip.clone().add(rightHip).multiplyScalar(0.5);
  const rawUp = datasetToWorld(neck.clone().sub(hipCenter));
  const side = safeNormalize(shoulderSide, WORLD_SIDE);
  const up = safeNormalize(rawUp, WORLD_UP);
  const forward = safeNormalize(new THREE.Vector3().crossVectors(side, up), WORLD_FORWARD);
  const correctedSide = safeNormalize(new THREE.Vector3().crossVectors(up, forward), WORLD_SIDE);

  return {
    forward,
    side: correctedSide,
    up,
  };
};

const emptyMorphs = () => ({
  browInnerUp: 0,
  browOuterUpLeft: 0,
  browOuterUpRight: 0,
  eyeBlinkLeft: 0,
  eyeBlinkRight: 0,
  jawOpen: 0,
  mouthOpen: 0,
});

export const computeHeadFaceStrategy = (
  frameData: ViewerFrame,
  options: { faceCalibration?: unknown; mode?: FaceMode } = {},
): HeadFaceResult => {
  void options;

  const face2d = frameData.people.face_keypoints_2d;
  const face3d = frameData.people.face_keypoints_3d;
  const leftEye = face2d.length ? face2d.slice(36 * 3, 42 * 3) : [];
  const rightEye = face2d.length ? face2d.slice(42 * 3, 48 * 3) : [];
  const mouthTop = face2d[51 * 3 + 1] ?? 0;
  const mouthBottom = face2d[57 * 3 + 1] ?? mouthTop;
  const mouthOpen = remapClamped(Math.abs(mouthBottom - mouthTop), 0.01, 0.07);
  const eyeSignal = (leftEye.length + rightEye.length + face3d.length) > 0 ? 1 : 0;

  return {
    headPose: {
      headPitch: 0,
      headRoll: 0,
      headYaw: 0,
      neckPitch: 0,
      neckRoll: 0,
      neckYaw: 0,
    },
    morphs: {
      ...emptyMorphs(),
      eyeBlinkLeft: 0.08 * eyeSignal,
      eyeBlinkRight: 0.08 * eyeSignal,
      jawOpen: mouthOpen * 0.35,
      mouthOpen: mouthOpen * 0.45,
    },
  };
};
