import * as THREE from 'three';

import type { ViewerFrame } from './avatarTypes';

export type ArmCorrectionSide = 'left' | 'right';

export type ArmCorrectionMetrics = {
  locals: {
    palm: {
      up: number;
    };
    wrist: {
      forward: number;
      up: number;
    };
  };
  shoulderWidth: number;
  torsoFrame: {
    correctionForwardRaw?: THREE.Vector3;
    forward: THREE.Vector3;
  };
  torsoRisk: number;
};

export type ArmCorrectionResult = {
  elbowForwardNorm: number;
  wristForwardNorm: number;
};

export const computeArmCorrectionFeaturesFromFrame = (
  _frameData: ViewerFrame,
  _handSide: ArmCorrectionSide,
): ArmCorrectionMetrics | null => null;

export const evaluateCorrectionProfile = (
  _correctionProfile: unknown,
  _metrics: ArmCorrectionMetrics,
  _correctionMode: unknown,
): ArmCorrectionResult => ({
  elbowForwardNorm: 0,
  wristForwardNorm: 0,
});
