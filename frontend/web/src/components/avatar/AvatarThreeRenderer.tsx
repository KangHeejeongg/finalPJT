import { useEffect, useRef } from 'react';
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';

import { createAvatarModelInstance } from '@/lib/avatar-renderer/avatarModelCache';
import type { ViewerFrame } from '@/lib/avatar-renderer/avatarTypes';
import { computeHeadFaceStrategy, DEFAULT_FACE_MODE } from '@/lib/avatar-viewer/lib/head-face-strategies.js';
import {
  applyTorsoCollisionCorrection,
  blendDirections,
  computeCanonicalWristTarget,
  computeCorrectedArmPoints,
  computeSharedTorsoMotion,
  createHandRigAppliers,
  detectFaceHandProximity,
  detectTwoHandContact,
  getKeypoint3D,
  getKeypoint3DConfidence,
  pointDirection,
  solveTwoBoneArmIkDirections,
} from '@/lib/avatar-viewer/viewer/body-motion.js';
import { createRigController } from '@/lib/avatar-viewer/viewer/rig-controller.js';

type AvatarThreeRendererProps = {
  frame: ViewerFrame;
  frameIndex: number;
  onReady?: () => void;
};

type PendingFrame = {
  frame: ViewerFrame;
  frameIndex: number;
};

type RendererRuntime = {
  applyFrameData: (frame: ViewerFrame, frameIndex: number) => void;
  dispose: () => void;
};

type MorphMesh = THREE.Mesh & {
  morphTargetDictionary?: Record<string, number>;
  morphTargetInfluences?: number[];
};

type AvatarRigState = {
  bindMorphValues?: Record<string, number>;
  bindRotations: Map<string, THREE.Quaternion>;
  bindWorldPositions?: Map<string, THREE.Vector3>;
  bindWorldQuaternions?: Map<string, THREE.Quaternion>;
  boneAliases?: Record<string, string>;
  bones: Map<string, THREE.Bone>;
  morphAliases?: Record<string, string>;
  morphMeshes: MorphMesh[];
  morphValues: Record<string, number>;
  supportedMorphNames: Set<string>;
};

type RuntimeAvatarState = AvatarRigState & {
  faceHandProximity: {
    left: { active: boolean; forwardDelta: null | number; strength: number };
    right: { active: boolean; forwardDelta: null | number; strength: number };
  };
  renderMeshes: THREE.Mesh[];
  torsoCollision: {
    left: { active: boolean; pushWorld: THREE.Vector3 };
    right: { active: boolean; pushWorld: THREE.Vector3 };
  };
  twoHandContact: { active: boolean; minDistance: null | number; strength: number };
};

type TunableMaterial = THREE.Material & {
  emissive?: THREE.Color;
  emissiveIntensity?: number;
  emissiveMap?: THREE.Texture | null;
  envMapIntensity?: number;
  metalness?: number;
  roughness?: number;
};

const ENABLE_TORSO_POSE = false;
const ENABLE_HEAD_POSE = false;
const FIXED_SHOULDER_ARM_TARGET_WEIGHT = 0.72;
const TORSO_FORWARD_TILT_SCALE = 0;
const TORSO_COLLISION_OPTIONS = Object.freeze({
  elbowRatio: 0.35,
  enterForward: 0.13,
  exitForward: 0.18,
  maxPush: 0.24,
  smoothing: 0.28,
  targetForward: 0.16,
});
const TWO_HAND_CONTACT_OPTIONS = Object.freeze({
  enterDistance: 0.08,
  exitDistance: 0.14,
});
const CONTACT_SHOULDER_ARM_TARGET_WEIGHT = 0.98;
const TWO_HAND_IK_WEIGHT = 0.95;
const TORSO_CONTACT_IK_WEIGHT = 0.72;
const FACE_HAND_SHOULDER_ARM_TARGET_WEIGHT = 0.98;
const FACE_HAND_IK_WEIGHT = 0.82;
const FACE_HAND_PROXIMITY_OPTIONS = Object.freeze({
  enterScore: 0.18,
  exitScore: 0.08,
  fullForward: 0.42,
  minForward: 0.12,
  sideRadius: 0.32,
  upRadius: 0.36,
});
const LIGHTING_SETUP = Object.freeze({
  ambient: 1.65,
  exposure: 0.78,
  fill: 0.8,
  fillColor: 0xf2f0ee,
  fillPosition: [ -3.2, 1.7, 2.5 ],
  groundColor: 0xe3d8d2,
  key: 0.62,
  keyColor: 0xfffbf6,
  keyPosition: [ 2.2, 2.8, 3.7 ],
  rim: 0.08,
  rimColor: 0xffffff,
  rimPosition: [ -2.2, 2.1, -2.6 ],
  skyColor: 0xffffff,
  toneMapping: THREE.NeutralToneMapping ?? THREE.LinearToneMapping,
});
const RENDER_FIT_SETTINGS = Object.freeze({
  clothShadowLift: 0.02,
});
const MATERIAL_TUNING = Object.freeze({
  clothEnvIntensity: 0.12,
  clothRoughness: 0.86,
  eyeEnvIntensity: 0.38,
  hairEnvIntensity: 0.18,
  hairRoughness: 0.72,
  skinEnvIntensity: 0.18,
  skinRoughness: 0.68,
});

const MAN03_BONE_ALIASES = Object.freeze({
  Spine1: 'DEF-spine002',
  Spine2: 'DEF-spine004',
  Neck: 'DEF-spine005',
  Head: 'DEF-spine006',
  LeftShoulder: 'ORG-shoulderL',
  LeftArm: 'DEF-upper_armL',
  LeftForeArm: 'DEF-forearmL',
  LeftHand: 'DEF-handL',
  LeftHandThumb1: 'DEF-thumb01L',
  LeftHandThumb2: 'DEF-thumb02L',
  LeftHandThumb3: 'DEF-thumb03L',
  LeftHandIndex1: 'DEF-f_index01L',
  LeftHandIndex2: 'DEF-f_index02L',
  LeftHandIndex3: 'DEF-f_index03L',
  LeftHandMiddle1: 'DEF-f_middle01L',
  LeftHandMiddle2: 'DEF-f_middle02L',
  LeftHandMiddle3: 'DEF-f_middle03L',
  LeftHandRing1: 'DEF-f_ring01L',
  LeftHandRing2: 'DEF-f_ring02L',
  LeftHandRing3: 'DEF-f_ring03L',
  LeftHandPinky1: 'DEF-f_pinky01L',
  LeftHandPinky2: 'DEF-f_pinky02L',
  LeftHandPinky3: 'DEF-f_pinky03L',
  RightShoulder: 'ORG-shoulderR',
  RightArm: 'DEF-upper_armR',
  RightForeArm: 'DEF-forearmR',
  RightHand: 'DEF-handR',
  RightHandThumb1: 'DEF-thumb01R',
  RightHandThumb2: 'DEF-thumb02R',
  RightHandThumb3: 'DEF-thumb03R',
  RightHandIndex1: 'DEF-f_index01R',
  RightHandIndex2: 'DEF-f_index02R',
  RightHandIndex3: 'DEF-f_index03R',
  RightHandMiddle1: 'DEF-f_middle01R',
  RightHandMiddle2: 'DEF-f_middle02R',
  RightHandMiddle3: 'DEF-f_middle03R',
  RightHandRing1: 'DEF-f_ring01R',
  RightHandRing2: 'DEF-f_ring02R',
  RightHandRing3: 'DEF-f_ring03R',
  RightHandPinky1: 'DEF-f_pinky01R',
  RightHandPinky2: 'DEF-f_pinky02R',
  RightHandPinky3: 'DEF-f_pinky03R',
});

const MAN03_MORPH_ALIASES = Object.freeze({
  browInnerUp: 'A01_Brow_Inner_Up',
  browDownLeft: 'A02_Brow_Down_Left',
  browDownRight: 'A03_Brow_Down_Right',
  browOuterUpLeft: 'A04_Brow_Outer_Up_Left',
  browOuterUpRight: 'A05_Brow_Outer_Up_Right',
  eyeBlinkLeft: 'A14_Eye_Blink_Left',
  eyeBlinkRight: 'A15_Eye_Blink_Right',
  eyeSquintLeft: 'A16_Eye_Squint_Left',
  eyeSquintRight: 'A17_Eye_Squint_Right',
  eyeWideLeft: 'A18_Eye_Wide_Left',
  eyeWideRight: 'A19_Eye_Wide_Right',
  jawOpen: 'A25_Jaw_Open',
  jawForward: 'A26_Jaw_Forward',
  jawLeft: 'A27_Jaw_Left',
  jawRight: 'A28_Jaw_Right',
  mouthFunnel: 'A29_Mouth_Funnel',
  mouthPucker: 'A30_Mouth_Pucker',
  mouthLeft: 'A31_Mouth_Left',
  mouthRight: 'A32_Mouth_Right',
  mouthRollUpper: 'A33_Mouth_Roll_Upper',
  mouthRollLower: 'A34_Mouth_Roll_Lower',
  mouthClose: 'A37_Mouth_Close',
  mouthSmileLeft: 'A38_Mouth_Smile_Left',
  mouthSmileRight: 'A39_Mouth_Smile_Right',
  mouthFrownLeft: 'A40_Mouth_Frown_Left',
  mouthFrownRight: 'A41_Mouth_Frown_Right',
  mouthUpperUpLeft: 'A44_Mouth_Upper_Up_Left',
  mouthUpperUpRight: 'A45_Mouth_Upper_Up_Right',
  mouthLowerDownLeft: 'A46_Mouth_Lower_Down_Left',
  mouthLowerDownRight: 'A47_Mouth_Lower_Down_Right',
  mouthPressLeft: 'A48_Mouth_Press_Left',
  mouthPressRight: 'A49_Mouth_Press_Right',
  mouthStretchLeft: 'A50_Mouth_Stretch_Left',
  mouthStretchRight: 'A51_Mouth_Stretch_Right',
  mouthOpen: 'Mouth_Open',
});

const createMorphValues = (): Record<string, number> => ({
  browDownLeft: 0,
  browDownRight: 0,
  browInnerUp: 0,
  browOuterUpLeft: 0,
  browOuterUpRight: 0,
  eyeBlinkLeft: 0,
  eyeBlinkRight: 0,
  eyeSquintLeft: 0,
  eyeSquintRight: 0,
  eyeWideLeft: 0,
  eyeWideRight: 0,
  jawForward: 0,
  jawLeft: 0,
  jawOpen: 0,
  jawRight: 0,
  mouthClose: 0,
  mouthFrownLeft: 0,
  mouthFrownRight: 0,
  mouthFunnel: 0,
  mouthLeft: 0,
  mouthLowerDownLeft: 0,
  mouthLowerDownRight: 0,
  mouthOpen: 0,
  mouthPressLeft: 0,
  mouthPressRight: 0,
  mouthPucker: 0,
  mouthRight: 0,
  mouthRollLower: 0,
  mouthRollUpper: 0,
  mouthSmileLeft: 0,
  mouthSmileRight: 0,
  mouthStretchLeft: 0,
  mouthStretchRight: 0,
  mouthUpperUpLeft: 0,
  mouthUpperUpRight: 0,
});

const createAvatarState = (): RuntimeAvatarState => ({
  bindMorphValues: {},
  bindRotations: new Map(),
  bindWorldPositions: new Map(),
  bindWorldQuaternions: new Map(),
  boneAliases: MAN03_BONE_ALIASES,
  bones: new Map(),
  faceHandProximity: {
    left: { active: false, forwardDelta: null, strength: 0 },
    right: { active: false, forwardDelta: null, strength: 0 },
  },
  morphAliases: MAN03_MORPH_ALIASES,
  morphMeshes: [],
  morphValues: createMorphValues(),
  renderMeshes: [],
  supportedMorphNames: new Set(),
  torsoCollision: {
    left: { active: false, pushWorld: new THREE.Vector3() },
    right: { active: false, pushWorld: new THREE.Vector3() },
  },
  twoHandContact: { active: false, minDistance: null, strength: 0 },
});

const isMorphMesh = (object: THREE.Object3D): object is MorphMesh => (
  object instanceof THREE.Mesh &&
  Boolean(object.morphTargetDictionary) &&
  Boolean(object.morphTargetInfluences)
);

const materialName = (material: TunableMaterial, mesh: THREE.Mesh) => (
  `${material.name || ''} ${mesh.name || ''}`.toLowerCase()
);

const materialKind = (material: TunableMaterial, mesh: THREE.Mesh) => {
  const name = materialName(material, mesh);

  if (name.includes('eye') || name.includes('cornea')) {
    return 'eye';
  }
  if (
    name.includes('teeth') ||
    name.includes('tongue') ||
    name.includes('nail') ||
    name.includes('eyelash')
  ) {
    return 'detail';
  }
  if (name.includes('skin') || name.includes('body') || name.includes('arm') || name.includes('leg')) {
    return 'skin';
  }
  if (name.includes('hair')) {
    return 'hair';
  }
  if (
    name.includes('cloth') ||
    name.includes('look') ||
    name.includes('shirt') ||
    name.includes('pants') ||
    name.includes('pant') ||
    name.includes('jeans') ||
    name.includes('shoes') ||
    name.includes('sneaker') ||
    name.includes('coverall')
  ) {
    return 'cloth';
  }

  return 'avatar';
};

const suppressUnmappedEmissive = (material: TunableMaterial) => {
  if (!material.emissive || material.emissiveMap) {
    return;
  }

  const emissiveStrength = Math.max(material.emissive.r, material.emissive.g, material.emissive.b);

  if (emissiveStrength < 0.5) {
    return;
  }

  material.emissive.setRGB(0, 0, 0);
  material.emissiveIntensity = 0;
};

const applyViewerMaterialSettings = (mesh: THREE.Mesh) => {
  const materials = Array.isArray(mesh.material) ? mesh.material : [mesh.material];

  materials.filter(Boolean).forEach((material) => {
    const tunableMaterial = material as TunableMaterial;
    const kind = materialKind(tunableMaterial, mesh);

    suppressUnmappedEmissive(tunableMaterial);

    if (kind === 'cloth') {
      tunableMaterial.roughness = MATERIAL_TUNING.clothRoughness;
      tunableMaterial.envMapIntensity = MATERIAL_TUNING.clothEnvIntensity;
      if (tunableMaterial.emissive) {
        tunableMaterial.emissive.setRGB(
          RENDER_FIT_SETTINGS.clothShadowLift,
          RENDER_FIT_SETTINGS.clothShadowLift,
          RENDER_FIT_SETTINGS.clothShadowLift,
        );
        tunableMaterial.emissiveIntensity = 1;
      }
    } else if (kind === 'hair') {
      tunableMaterial.roughness = MATERIAL_TUNING.hairRoughness;
      tunableMaterial.envMapIntensity = MATERIAL_TUNING.hairEnvIntensity;
    } else if (kind === 'skin') {
      tunableMaterial.roughness = MATERIAL_TUNING.skinRoughness;
      tunableMaterial.envMapIntensity = MATERIAL_TUNING.skinEnvIntensity;
    } else if (kind === 'eye') {
      tunableMaterial.envMapIntensity = MATERIAL_TUNING.eyeEnvIntensity;
    }

    if (kind !== 'hair') {
      tunableMaterial.metalness = 0;
    }

    tunableMaterial.needsUpdate = true;
  });
};

const disposeMaterial = (material: THREE.Material | THREE.Material[]) => {
  if (Array.isArray(material)) {
    material.forEach((item) => item.dispose());
    return;
  }

  material.dispose();
};

const disposeObjectTree = (
  object: THREE.Object3D,
  options: { disposeGeometry?: boolean } = {},
) => {
  const disposeGeometry = options.disposeGeometry ?? true;

  object.traverse((child) => {
    if (!(child instanceof THREE.Mesh)) {
      return;
    }

    if (disposeGeometry) {
      child.geometry.dispose();
    }
    disposeMaterial(child.material);
  });
};

const setRendererSize = (
  container: HTMLDivElement,
  camera: THREE.PerspectiveCamera,
  renderer: THREE.WebGLRenderer,
) => {
  const width = Math.max(container.clientWidth, 1);
  const height = Math.max(container.clientHeight, 1);

  camera.aspect = width / height;
  camera.updateProjectionMatrix();
  renderer.setSize(width, height);
};

const hasReliableHandBasis = (handPoints: readonly number[], minConfidence = 0.05) => (
  [0, 5, 9, 13].every((index) => getKeypoint3DConfidence(handPoints, index) >= minConfidence)
);

const createThreeRuntime = (container: HTMLDivElement, onReady?: () => void): RendererRuntime => {
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(28, 1, 0.1, 100);
  const renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true });
  const controls = new OrbitControls(camera, renderer.domElement);
  const avatarState = createAvatarState();
  const {
    applyBoneQuaternion,
    applyMorphMap,
    captureBindPose,
    rememberBone,
    rememberMorphMesh,
    reportMissingAliases,
    resetPose,
  } = createRigController(avatarState);
  const pmremGenerator = new THREE.PMREMGenerator(renderer);
  const roomEnvironmentTexture = pmremGenerator.fromScene(new RoomEnvironment(), 0.04).texture;

  let animationFrame: number | null = null;
  let disposed = false;
  let modelLoaded = false;
  let pendingFrame: PendingFrame | null = null;
  let lastFrameIndex: number | null = null;

  pmremGenerator.dispose();
  camera.position.set(0, 1.42, 2.28);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = LIGHTING_SETUP.toneMapping;
  renderer.toneMappingExposure = LIGHTING_SETUP.exposure;
  scene.environment = roomEnvironmentTexture;
  container.appendChild(renderer.domElement);
  setRendererSize(container, camera, renderer);

  controls.target.set(0, 1.42, 0);
  controls.enableDamping = true;
  controls.enablePan = false;

  const ambientLight = new THREE.HemisphereLight(
    LIGHTING_SETUP.skyColor,
    LIGHTING_SETUP.groundColor,
    LIGHTING_SETUP.ambient,
  );
  const keyLight = new THREE.DirectionalLight(LIGHTING_SETUP.keyColor, LIGHTING_SETUP.key);
  keyLight.position.set(
    LIGHTING_SETUP.keyPosition[0],
    LIGHTING_SETUP.keyPosition[1],
    LIGHTING_SETUP.keyPosition[2],
  );
  const fillLight = new THREE.DirectionalLight(LIGHTING_SETUP.fillColor, LIGHTING_SETUP.fill);
  fillLight.position.set(
    LIGHTING_SETUP.fillPosition[0],
    LIGHTING_SETUP.fillPosition[1],
    LIGHTING_SETUP.fillPosition[2],
  );
  const rimLight = new THREE.DirectionalLight(LIGHTING_SETUP.rimColor, LIGHTING_SETUP.rim);
  rimLight.position.set(
    LIGHTING_SETUP.rimPosition[0],
    LIGHTING_SETUP.rimPosition[1],
    LIGHTING_SETUP.rimPosition[2],
  );
  scene.add(ambientLight, keyLight, fillLight, rimLight);

  const resetTorsoCorrectionState = () => {
    avatarState.torsoCollision.left.active = false;
    avatarState.torsoCollision.left.pushWorld.set(0, 0, 0);
    avatarState.torsoCollision.right.active = false;
    avatarState.torsoCollision.right.pushWorld.set(0, 0, 0);
    avatarState.faceHandProximity.left.active = false;
    avatarState.faceHandProximity.left.forwardDelta = null;
    avatarState.faceHandProximity.left.strength = 0;
    avatarState.faceHandProximity.right.active = false;
    avatarState.faceHandProximity.right.forwardDelta = null;
    avatarState.faceHandProximity.right.strength = 0;
    avatarState.twoHandContact.active = false;
    avatarState.twoHandContact.minDistance = null;
    avatarState.twoHandContact.strength = 0;
  };

  const getBindParentDirection = (boneName: string, childName: string) => {
    const bone = avatarState.bones.get(boneName);
    const bindBonePosition = avatarState.bindWorldPositions?.get(boneName);
    const bindChildPosition = avatarState.bindWorldPositions?.get(childName);

    if (!bone || !bindBonePosition || !bindChildPosition) {
      return null;
    }

    const bindWorldDirection = bindChildPosition.clone().sub(bindBonePosition);

    if (bindWorldDirection.lengthSq() < 1e-8) {
      return null;
    }

    const parentBindQuaternion = bone.parent
      ? avatarState.bindWorldQuaternions?.get(bone.parent.name)
      : null;

    if (parentBindQuaternion) {
      bindWorldDirection.applyQuaternion(parentBindQuaternion.clone().invert());
    }

    return bindWorldDirection.normalize();
  };

  const getBindWorldDirection = (boneName: string, childName: string) => {
    const bindBonePosition = avatarState.bindWorldPositions?.get(boneName);
    const bindChildPosition = avatarState.bindWorldPositions?.get(childName);

    if (!bindBonePosition || !bindChildPosition) {
      return null;
    }

    const bindWorldDirection = bindChildPosition.clone().sub(bindBonePosition);

    return bindWorldDirection.lengthSq() > 1e-8 ? bindWorldDirection.normalize() : null;
  };

  const getBindWorldLength = (boneName: string, childName: string) => {
    const bindBonePosition = avatarState.bindWorldPositions?.get(boneName);
    const bindChildPosition = avatarState.bindWorldPositions?.get(childName);

    return bindBonePosition && bindChildPosition
      ? bindBonePosition.distanceTo(bindChildPosition)
      : undefined;
  };

  const avatarToDatasetScale = (pose: readonly number[]) => {
    const avatarLeftShoulder = avatarState.bindWorldPositions?.get('LeftArm');
    const avatarRightShoulder = avatarState.bindWorldPositions?.get('RightArm');

    if (!avatarLeftShoulder || !avatarRightShoulder) {
      return 1;
    }

    const datasetShoulderWidth = getKeypoint3D(pose, 5).distanceTo(getKeypoint3D(pose, 2));
    const avatarShoulderWidth = avatarLeftShoulder.distanceTo(avatarRightShoulder);

    return datasetShoulderWidth > 1e-5 && avatarShoulderWidth > 1e-5
      ? avatarShoulderWidth / datasetShoulderWidth
      : 1;
  };

  const fixedShoulderArmDirection = (
    armBoneName: string,
    forearmBoneName: string,
    shoulderPoint: THREE.Vector3,
    elbowPoint: THREE.Vector3,
    targetWeight = FIXED_SHOULDER_ARM_TARGET_WEIGHT,
  ) => {
    const keypointDirection = pointDirection(shoulderPoint, elbowPoint);
    const bindDirection = getBindWorldDirection(armBoneName, forearmBoneName);

    if (!bindDirection) {
      return keypointDirection;
    }

    return blendDirections(bindDirection, keypointDirection, targetWeight);
  };

  const solveAvatarArmIkDirections = (
    sidePrefix: 'Left' | 'Right',
    shoulderPoint: THREE.Vector3,
    elbowPoint: THREE.Vector3,
    wristPoint: THREE.Vector3,
    pose: readonly number[],
  ) => solveTwoBoneArmIkDirections(shoulderPoint, elbowPoint, wristPoint, {
    forearmLength: getBindWorldLength(`${sidePrefix}ForeArm`, `${sidePrefix}Hand`),
    scale: avatarToDatasetScale(pose),
    upperLength: getBindWorldLength(`${sidePrefix}Arm`, `${sidePrefix}ForeArm`),
  });

  const blendIkDirection = (
    fkDirection: THREE.Vector3,
    ikDirection: THREE.Vector3 | undefined,
    weight: number,
  ) => {
    if (!ikDirection || weight <= 0) {
      return fkDirection;
    }

    return blendDirections(fkDirection, ikDirection, THREE.MathUtils.clamp(weight, 0, 1));
  };

  const setBoneTowardDirection = (
    boneName: string,
    childName: string,
    targetDirectionWorld: THREE.Vector3,
    options: { bindBlend?: number; smoothing?: number } = {},
  ) => {
    const smoothing = options.smoothing ?? 1;
    const bindBlend = options.bindBlend ?? 0;
    const bone = avatarState.bones.get(boneName);
    const child = avatarState.bones.get(childName);
    const bindRotation = avatarState.bindRotations.get(boneName);

    if (!bone || !child || !bindRotation || !bone.parent) {
      return;
    }

    const bindParentDirection = getBindParentDirection(boneName, childName) ??
      child.position.clone().normalize().applyQuaternion(bindRotation);
    const parentWorldQuaternion = bone.parent.getWorldQuaternion(new THREE.Quaternion());
    const targetParentDirection = targetDirectionWorld
      .clone()
      .applyQuaternion(parentWorldQuaternion.invert())
      .normalize();
    const blendedParentDirection = bindBlend > 0
      ? targetParentDirection
        .clone()
        .multiplyScalar(Math.max(0, 1 - bindBlend))
        .add(bindParentDirection.clone().multiplyScalar(bindBlend))
        .normalize()
      : targetParentDirection;
    const offset = new THREE.Quaternion().setFromUnitVectors(
      bindParentDirection.normalize(),
      blendedParentDirection,
    );

    applyBoneQuaternion(boneName, offset.multiply(bindRotation.clone()), smoothing);
  };

  const setBoneTowardDirectionFromParentSpace = (
    boneName: string,
    bindParentDirection: THREE.Vector3,
    targetDirectionWorld: THREE.Vector3,
    options: { smoothing?: number } = {},
  ) => {
    const smoothing = options.smoothing ?? 1;
    const bone = avatarState.bones.get(boneName);
    const bindRotation = avatarState.bindRotations.get(boneName);

    if (!bone || !bindRotation || !bone.parent) {
      return;
    }

    const parentWorldQuaternion = bone.parent.getWorldQuaternion(new THREE.Quaternion());
    const targetParentDirection = targetDirectionWorld
      .clone()
      .applyQuaternion(parentWorldQuaternion.invert())
      .normalize();
    const offset = new THREE.Quaternion().setFromUnitVectors(
      bindParentDirection.clone().normalize(),
      targetParentDirection,
    );

    applyBoneQuaternion(boneName, offset.multiply(bindRotation.clone()), smoothing);
  };

  const {
    applyFingerChainsFromFrame,
    setHandOrientationFromFrame,
  } = createHandRigAppliers({
    applyBoneQuaternion,
    avatarState,
    scene,
    setBoneTowardDirection,
    setBoneTowardDirectionFromParentSpace,
  });

  const resizeObserver = new ResizeObserver(() => {
    setRendererSize(container, camera, renderer);
  });
  resizeObserver.observe(container);

  const renderLoop = () => {
    if (disposed) {
      return;
    }

    controls.update();
    renderer.render(scene, camera);
    animationFrame = window.requestAnimationFrame(renderLoop);
  };

  let readyFrameRequest: number | null = null;
  // 느린 환경(Jetson SwiftShader CPU 렌더 + RAM 부족)에서는 GLTF 로드 후 frame 0가
  // 실제 화면에 paint될 때까지 PC보다 훨씬 오래 걸린다. rAF callback은 디바이스 부하에
  // 비례해 지연되므로, rAF 카운트를 늘리면 PC에선 거의 인지 안 되고 느린 환경에선
  // 자연스럽게 더 긴 시간으로 보정된다.
  const READY_RAF_COUNT = 8;
  const notifyReadyAfterPaint = () => {
    let remaining = READY_RAF_COUNT;
    const waitNextFrame = () => {
      if (disposed) {
        readyFrameRequest = null;
        return;
      }
      remaining -= 1;
      if (remaining <= 0) {
        readyFrameRequest = null;
        onReady?.();
        return;
      }
      readyFrameRequest = window.requestAnimationFrame(waitNextFrame);
    };
    readyFrameRequest = window.requestAnimationFrame(waitNextFrame);
  };

  const applyFrameData = (frame: ViewerFrame, frameIndex: number) => {
    if (!modelLoaded) {
      pendingFrame = { frame, frameIndex };
      return;
    }

    const pose = frame.people.pose_keypoints_3d;
    const leftHand = frame.people.hand_left_keypoints_3d;
    const rightHand = frame.people.hand_right_keypoints_3d;
    const face = frame.people.face_keypoints_3d;
    const shouldResetContinuity = lastFrameIndex !== null && Math.abs(frameIndex - lastFrameIndex) > 1;

    if (shouldResetContinuity) {
      resetTorsoCorrectionState();
    }
    lastFrameIndex = frameIndex;

    resetPose();
    scene.updateMatrixWorld(true);

    const leftShoulder = getKeypoint3D(pose, 5);
    const leftElbow = getKeypoint3D(pose, 6);
    const leftCanonicalWrist = computeCanonicalWristTarget(getKeypoint3D(pose, 7), leftHand);
    const rightShoulder = getKeypoint3D(pose, 2);
    const rightElbow = getKeypoint3D(pose, 3);
    const rightCanonicalWrist = computeCanonicalWristTarget(getKeypoint3D(pose, 4), rightHand);
    const twoHandContact = detectTwoHandContact(leftHand, rightHand, pose, {
      ...TWO_HAND_CONTACT_OPTIONS,
      state: avatarState.twoHandContact,
    });
    const correctedLeftArm = computeCorrectedArmPoints(
      frame,
      'left',
      leftElbow,
      leftCanonicalWrist,
      { correctionMode: null, correctionProfile: false, sequence: null },
    );
    const correctedRightArm = computeCorrectedArmPoints(
      frame,
      'right',
      rightElbow,
      rightCanonicalWrist,
      { correctionMode: null, correctionProfile: false, sequence: null },
    );
    const torsoMotion = computeSharedTorsoMotion(pose, {
      forwardTiltScale: TORSO_FORWARD_TILT_SCALE,
    });
    const leftFaceProximity = detectFaceHandProximity(leftHand, face, pose, {
      ...FACE_HAND_PROXIMITY_OPTIONS,
      state: avatarState.faceHandProximity.left,
      torsoBasis: torsoMotion.torsoBasis,
    });
    const rightFaceProximity = detectFaceHandProximity(rightHand, face, pose, {
      ...FACE_HAND_PROXIMITY_OPTIONS,
      state: avatarState.faceHandProximity.right,
      torsoBasis: torsoMotion.torsoBasis,
    });
    const leftArm = applyTorsoCollisionCorrection(pose, correctedLeftArm, {
      ...TORSO_COLLISION_OPTIONS,
      handPoints: leftHand,
      state: avatarState.torsoCollision.left,
      torsoBasis: torsoMotion.torsoBasis,
    });
    const rightArm = applyTorsoCollisionCorrection(pose, correctedRightArm, {
      ...TORSO_COLLISION_OPTIONS,
      handPoints: rightHand,
      state: avatarState.torsoCollision.right,
      torsoBasis: torsoMotion.torsoBasis,
    });
    const headFaceResult = computeHeadFaceStrategy(frame, {
      blinkSync: { mode: 'average' },
      faceCalibration: null,
      mode: DEFAULT_FACE_MODE,
    });

    if (ENABLE_TORSO_POSE) {
      setBoneTowardDirection('Spine1', 'Spine2', torsoMotion.spine1Direction, {
        bindBlend: torsoMotion.spine1BindBlend,
      });
      scene.updateMatrixWorld(true);
      setBoneTowardDirection('Spine2', 'Neck', torsoMotion.spine2Direction, {
        bindBlend: torsoMotion.spine2BindBlend,
      });
      scene.updateMatrixWorld(true);
    }

    if (ENABLE_HEAD_POSE) {
      // Head pose remains disabled for this model until the bind-axis mismatch is solved.
    }
    scene.updateMatrixWorld(true);

    const leftIkDirections = solveAvatarArmIkDirections('Left', leftShoulder, leftArm.elbow, leftArm.wrist, pose);
    const rightIkDirections = solveAvatarArmIkDirections('Right', rightShoulder, rightArm.elbow, rightArm.wrist, pose);
    const leftIkWeight = Math.max(
      twoHandContact.strength * TWO_HAND_IK_WEIGHT,
      leftFaceProximity.strength * FACE_HAND_IK_WEIGHT,
      avatarState.torsoCollision.left.active ? TORSO_CONTACT_IK_WEIGHT : 0,
    );
    const rightIkWeight = Math.max(
      twoHandContact.strength * TWO_HAND_IK_WEIGHT,
      rightFaceProximity.strength * FACE_HAND_IK_WEIGHT,
      avatarState.torsoCollision.right.active ? TORSO_CONTACT_IK_WEIGHT : 0,
    );
    const leftShoulderArmTargetWeight = Math.max(
      THREE.MathUtils.lerp(
        FIXED_SHOULDER_ARM_TARGET_WEIGHT,
        CONTACT_SHOULDER_ARM_TARGET_WEIGHT,
        twoHandContact.strength,
      ),
      THREE.MathUtils.lerp(
        FIXED_SHOULDER_ARM_TARGET_WEIGHT,
        FACE_HAND_SHOULDER_ARM_TARGET_WEIGHT,
        leftFaceProximity.strength,
      ),
    );
    const rightShoulderArmTargetWeight = Math.max(
      THREE.MathUtils.lerp(
        FIXED_SHOULDER_ARM_TARGET_WEIGHT,
        CONTACT_SHOULDER_ARM_TARGET_WEIGHT,
        twoHandContact.strength,
      ),
      THREE.MathUtils.lerp(
        FIXED_SHOULDER_ARM_TARGET_WEIGHT,
        FACE_HAND_SHOULDER_ARM_TARGET_WEIGHT,
        rightFaceProximity.strength,
      ),
    );
    const leftUpperDirection = blendIkDirection(
      fixedShoulderArmDirection('LeftArm', 'LeftForeArm', leftShoulder, leftArm.elbow, leftShoulderArmTargetWeight),
      leftIkDirections?.upperDirection,
      leftIkWeight,
    );
    const rightUpperDirection = blendIkDirection(
      fixedShoulderArmDirection('RightArm', 'RightForeArm', rightShoulder, rightArm.elbow, rightShoulderArmTargetWeight),
      rightIkDirections?.upperDirection,
      rightIkWeight,
    );
    const leftForearmDirection = blendIkDirection(
      pointDirection(leftArm.elbow, leftArm.wrist),
      leftIkDirections?.forearmDirection,
      leftIkWeight,
    );
    const rightForearmDirection = blendIkDirection(
      pointDirection(rightArm.elbow, rightArm.wrist),
      rightIkDirections?.forearmDirection,
      rightIkWeight,
    );

    setBoneTowardDirection('LeftArm', 'LeftForeArm', leftUpperDirection);
    setBoneTowardDirection('RightArm', 'RightForeArm', rightUpperDirection);
    scene.updateMatrixWorld(true);

    setBoneTowardDirection('LeftForeArm', 'LeftHand', leftForearmDirection);
    setBoneTowardDirection('RightForeArm', 'RightHand', rightForearmDirection);
    scene.updateMatrixWorld(true);

    if (hasReliableHandBasis(leftHand)) {
      setHandOrientationFromFrame(
        'Left',
        leftArm.wrist,
        getKeypoint3D(leftHand, 5),
        getKeypoint3D(leftHand, 9),
        getKeypoint3D(leftHand, 13),
      );
    }
    if (hasReliableHandBasis(rightHand)) {
      setHandOrientationFromFrame(
        'Right',
        rightArm.wrist,
        getKeypoint3D(rightHand, 5),
        getKeypoint3D(rightHand, 9),
        getKeypoint3D(rightHand, 13),
      );
    }
    scene.updateMatrixWorld(true);

    applyFingerChainsFromFrame('Left', leftHand);
    applyFingerChainsFromFrame('Right', rightHand);
    applyMorphMap(headFaceResult.morphs);
  };

  void createAvatarModelInstance()
    .then((modelRoot) => {
      if (disposed) {
        disposeObjectTree(modelRoot, { disposeGeometry: false });
        return;
      }

      scene.add(modelRoot);

      modelRoot.traverse((object) => {
        if (object instanceof THREE.Bone) {
          rememberBone(object);
        }

        if (object instanceof THREE.Mesh) {
          object.castShadow = true;
          object.frustumCulled = false;
          avatarState.renderMeshes.push(object);
          applyViewerMaterialSettings(object);
        }

        if (isMorphMesh(object)) {
          rememberMorphMesh(object);
        }
      });

      const avatarBox = new THREE.Box3().setFromObject(modelRoot);
      const center = avatarBox.getCenter(new THREE.Vector3());
      modelRoot.position.sub(center);
      modelRoot.position.y = 0;
      captureBindPose(scene);
      reportMissingAliases();
      scene.updateMatrixWorld(true);
      modelLoaded = true;

      if (pendingFrame) {
        applyFrameData(pendingFrame.frame, pendingFrame.frameIndex);
        pendingFrame = null;
      }

      notifyReadyAfterPaint();
    })
    .catch((error: unknown) => {
      console.error('Failed to load avatar model.', error);
    });

  animationFrame = window.requestAnimationFrame(renderLoop);

  return {
    applyFrameData,
    dispose: () => {
      disposed = true;
      resizeObserver.disconnect();

      if (animationFrame !== null) {
        window.cancelAnimationFrame(animationFrame);
      }
      if (readyFrameRequest !== null) {
        window.cancelAnimationFrame(readyFrameRequest);
      }

      controls.dispose();
      disposeObjectTree(scene, { disposeGeometry: false });
      roomEnvironmentTexture.dispose();
      renderer.dispose();
      renderer.domElement.remove();
    },
  };
};

export const AvatarThreeRenderer = ({ frame, frameIndex, onReady }: AvatarThreeRendererProps) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const runtimeRef = useRef<RendererRuntime | null>(null);
  const onReadyRef = useRef(onReady);
  const readyRef = useRef(false);

  useEffect(() => {
    onReadyRef.current = onReady;
    if (readyRef.current) {
      onReady?.();
    }
  }, [onReady]);

  useEffect(() => {
    const container = containerRef.current;

    if (!container) {
      return undefined;
    }

    const runtime = createThreeRuntime(container, () => {
      readyRef.current = true;
      onReadyRef.current?.();
    });
    runtimeRef.current = runtime;

    return () => {
      runtime.dispose();
      runtimeRef.current = null;
      readyRef.current = false;
    };
  }, []);

  useEffect(() => {
    runtimeRef.current?.applyFrameData(frame, frameIndex);
  }, [frame, frameIndex]);

  return <div ref={containerRef} className="h-full w-full" />;
};
