import './style.css';
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import {
  DEFAULT_FACE_MODE,
  computeHeadFaceStrategy,
} from './lib/head-face-strategies.js';
import { createRigController } from './viewer/rig-controller.js';
import {
  blendDirections,
  getKeypoint3D,
  getKeypoint3DConfidence,
  pointDirection,
} from './viewer/keypoint-utils.js';
import {
  applyTorsoCollisionCorrection,
  computeCanonicalWristTarget,
  computeCorrectedArmPoints,
  computeSharedTorsoMotion,
  createHandRigAppliers,
  detectFaceHandProximity,
  detectTwoHandContact,
  solveTwoBoneArmIkDirections,
} from './viewer/body-motion.js';
import {
  composeSentenceFromClips,
} from './interpolator/sequence-composer.js';

const WORD_RENDER_LIMIT = 160;
const DEFAULT_TRANSITION_FRAMES = 12;
const ENABLE_TORSO_POSE = false;
const ENABLE_HEAD_POSE = false;
const FIXED_SHOULDER_ARM_TARGET_WEIGHT = 0.72;
const TORSO_FORWARD_TILT_SCALE = 0;
const SAFE_TORSO_TARGET_WEIGHT = 0.1;
const SAFE_TORSO_LIMITS = Object.freeze({
  Spine1: THREE.MathUtils.degToRad(5),
  Spine2: THREE.MathUtils.degToRad(4),
});
const SAFE_HEAD_POSE_WEIGHT = 0.18;
const SAFE_HEAD_LIMITS = Object.freeze({
  neckPitch: THREE.MathUtils.degToRad(2.2),
  neckYaw: THREE.MathUtils.degToRad(3.2),
  neckRoll: THREE.MathUtils.degToRad(2.2),
  headPitch: THREE.MathUtils.degToRad(2.8),
  headYaw: THREE.MathUtils.degToRad(4.2),
  headRoll: THREE.MathUtils.degToRad(2.8),
});
const TORSO_COLLISION_OPTIONS = Object.freeze({
  elbowRatio: 0.35,
  enterForward: 0.13,
  exitForward: 0.18,
  maxPush: 0.24,
  pushRange: 0.12,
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
const FACE_MORPH_LIMITS = Object.freeze({
  browInnerUp: 0.08,
  browOuterUpLeft: 0.08,
  browOuterUpRight: 0.08,
  browDownLeft: 0.12,
  browDownRight: 0.12,
});
const VIEWER_BACKGROUND_COLOR = '#fbf7f5';
const BASE_RENDER_SETTINGS = Object.freeze({
  ambient: 1.45,
  exposure: 0.85,
  fill: 2.0,
  fillColor: 0xdbeafe,
  fillPosition: [-3.5, 2.2, 2.8],
  groundColor: 0x4b5563,
  key: 1.2,
  keyColor: 0xfff4e6,
  keyPosition: [2.5, 3.8, 4.2],
  rim: 0.45,
  rimColor: 0xffffff,
  rimPosition: [-2, 2.6, -3],
  skyColor: 0xffffff,
  toneMapping: THREE.ACESFilmicToneMapping,
});
const LIGHTING_SETUP = Object.freeze({
  ambient: 1.65,
  fillColor: 0xf2f0ee,
  fillPosition: [-3.2, 1.7, 2.5],
  fill: 0.8,
  groundColor: 0xe3d8d2,
  keyColor: 0xfffbf6,
  keyPosition: [2.2, 2.8, 3.7],
  key: 0.62,
  rimColor: 0xffffff,
  rimPosition: [-2.2, 2.1, -2.6],
  rim: 0.08,
  skyColor: 0xffffff,
  toneMapping: THREE.NeutralToneMapping ?? THREE.LinearToneMapping,
});
const DEFAULT_RENDER_FIT_SETTINGS = Object.freeze({
  enabled: true,
  clothShadowLift: 0.02,
  exposure: 0.78,
});
const MATERIAL_TUNING = Object.freeze({
  skinEnvIntensity: 0.18,
  skinRoughness: 0.68,
  clothEnvIntensity: 0.12,
  clothRoughness: 0.86,
  hairEnvIntensity: 0.18,
  hairRoughness: 0.72,
  eyeEnvIntensity: 0.38,
});
const KEYPOINT_PREVIEW_POSE_EDGES = Object.freeze([
  [1, 2],
  [1, 5],
  [2, 3],
  [3, 4],
  [5, 6],
  [6, 7],
  [1, 8],
  [8, 9],
  [8, 12],
]);
const KEYPOINT_PREVIEW_POSE_POINTS = Object.freeze([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 12]);
const KEYPOINT_PREVIEW_HAND_EDGES = Object.freeze([
  [0, 1], [1, 2], [2, 3], [3, 4],
  [0, 5], [5, 6], [6, 7], [7, 8],
  [0, 9], [9, 10], [10, 11], [11, 12],
  [0, 13], [13, 14], [14, 15], [15, 16],
  [0, 17], [17, 18], [18, 19], [19, 20],
]);
const KEYPOINT_PREVIEW_FACE_EDGES = Object.freeze([
  ...Array.from({ length: 16 }, (_, index) => [index, index + 1]),
  ...Array.from({ length: 4 }, (_, index) => [17 + index, 18 + index]),
  ...Array.from({ length: 4 }, (_, index) => [22 + index, 23 + index]),
  ...Array.from({ length: 3 }, (_, index) => [27 + index, 28 + index]),
  [31, 32], [32, 33], [33, 34], [34, 35],
  [36, 37], [37, 38], [38, 39], [39, 40], [40, 41], [41, 36],
  [42, 43], [43, 44], [44, 45], [45, 46], [46, 47], [47, 42],
  ...Array.from({ length: 11 }, (_, index) => [48 + index, 49 + index]),
  [59, 48],
  ...Array.from({ length: 7 }, (_, index) => [60 + index, 61 + index]),
  [67, 60],
]);
const KEYPOINT_PREVIEW_FACE_POINTS = Object.freeze(Array.from({ length: 68 }, (_, index) => index));
const KEYPOINT_PREVIEW_HAND_POINTS = Object.freeze(Array.from({ length: 21 }, (_, index) => index));
const KEYPOINT_PREVIEW_CONFIDENCE = 0.05;
const KEYPOINT_PREVIEW_MIN_WIDTH = 160;
const KEYPOINT_PREVIEW_MIN_HEIGHT = 124;
const KEYPOINT_PREVIEW_MAX_VIEWPORT_RATIO = 0.56;
const DEFAULT_CAMERA_VIEW = Object.freeze({
  distance: 2.28,
  fov: 28,
  height: 1.42,
  targetHeight: 1.42,
});
// GLTFLoader strips reserved dots from node names at runtime.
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
const urlParams = new URLSearchParams(window.location.search);

const elements = {
  canvas: document.querySelector('#viewer-canvas'),
  keypointPreviewPanel: document.querySelector('#keypoint-preview-panel'),
  keypointPreview: document.querySelector('#keypoint-preview'),
  keypointPreviewResize: document.querySelector('#keypoint-preview-resize'),
  modelStatus: document.querySelector('#model-status'),
  frameStatus: document.querySelector('#frame-status'),
  dictionaryStats: document.querySelector('#dictionary-stats'),
  wordSearch: document.querySelector('#word-search'),
  wordList: document.querySelector('#word-list'),
  selectedWords: document.querySelector('#selected-words'),
  selectedEmpty: document.querySelector('#selected-empty'),
  addTypedWord: document.querySelector('#add-typed-word'),
  clearSentence: document.querySelector('#clear-sentence'),
  play: document.querySelector('#play-sentence'),
  stop: document.querySelector('#stop-sentence'),
  resetPose: document.querySelector('#reset-pose'),
  speed: document.querySelector('#playback-speed'),
  transitionFrames: document.querySelector('#transition-frames'),
  useInterpolation: document.querySelector('#use-interpolation'),
  faceMode: document.querySelector('#face-mode'),
  blinkSyncMode: document.querySelector('#blink-sync-mode'),
  blinkSyncThreshold: document.querySelector('#blink-sync-threshold'),
  blinkSyncThresholdValue: document.querySelector('#blink-sync-threshold-value'),
  frameRange: document.querySelector('#frame-range'),
  frameNumber: document.querySelector('#frame-number'),
  cameraDistance: document.querySelector('#camera-distance'),
  cameraDistanceValue: document.querySelector('#camera-distance-value'),
  cameraHeight: document.querySelector('#camera-height'),
  cameraHeightValue: document.querySelector('#camera-height-value'),
  targetHeight: document.querySelector('#target-height'),
  targetHeightValue: document.querySelector('#target-height-value'),
  cameraFov: document.querySelector('#camera-fov'),
  cameraFovValue: document.querySelector('#camera-fov-value'),
  resetCamera: document.querySelector('#reset-camera'),
  renderFitEnabled: document.querySelector('#render-fit-enabled'),
  renderFitExposure: document.querySelector('#render-fit-exposure'),
  renderFitExposureValue: document.querySelector('#render-fit-exposure-value'),
  renderFitClothLift: document.querySelector('#render-fit-cloth-lift'),
  renderFitClothLiftValue: document.querySelector('#render-fit-cloth-lift-value'),
  resetRenderFit: document.querySelector('#reset-render-fit'),
  sequenceMeta: document.querySelector('#sequence-meta'),
};

const initialWords = String(urlParams.get('words') || '')
  .split(',')
  .map((word) => word.trim())
  .filter(Boolean);
const autoplayOnReady = urlParams.get('autoplay') === '1';
const initialTransitionParam = urlParams.get('transition');
const initialTransition = Number(initialTransitionParam);
const initialSpeed = urlParams.get('speed');
const initialFaceMode = urlParams.get('avatarFace') === 'default'
  ? 'default'
  : urlParams.get('faceMode') || DEFAULT_FACE_MODE;

elements.transitionFrames.value = String(DEFAULT_TRANSITION_FRAMES);

if (initialTransitionParam !== null && Number.isFinite(initialTransition)) {
  elements.transitionFrames.value = String(Math.max(0, Math.floor(initialTransition)));
}

if (initialSpeed && Array.from(elements.speed.options).some((option) => option.value === initialSpeed)) {
  elements.speed.value = initialSpeed;
}

if (Array.from(elements.faceMode.options).some((option) => option.value === initialFaceMode)) {
  elements.faceMode.value = initialFaceMode;
}

const scene = new THREE.Scene();
scene.background = null;

const camera = new THREE.PerspectiveCamera(
  DEFAULT_CAMERA_VIEW.fov,
  elements.canvas.clientWidth / elements.canvas.clientHeight,
  0.1,
  100,
);
camera.position.set(0, DEFAULT_CAMERA_VIEW.height, DEFAULT_CAMERA_VIEW.distance);

const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.setSize(elements.canvas.clientWidth, elements.canvas.clientHeight);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = LIGHTING_SETUP.toneMapping;
renderer.toneMappingExposure = DEFAULT_RENDER_FIT_SETTINGS.exposure;
renderer.setClearColor(VIEWER_BACKGROUND_COLOR, 0);
elements.canvas.appendChild(renderer.domElement);

const pmremGenerator = new THREE.PMREMGenerator(renderer);
const roomEnvironmentTexture = pmremGenerator.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environment = roomEnvironmentTexture;
pmremGenerator.dispose();

const ambientLight = new THREE.HemisphereLight(
  LIGHTING_SETUP.skyColor,
  LIGHTING_SETUP.groundColor,
  LIGHTING_SETUP.ambient,
);
const keyLight = new THREE.DirectionalLight(LIGHTING_SETUP.keyColor, LIGHTING_SETUP.key);
keyLight.position.set(...LIGHTING_SETUP.keyPosition);
const fillLight = new THREE.DirectionalLight(LIGHTING_SETUP.fillColor, LIGHTING_SETUP.fill);
fillLight.position.set(...LIGHTING_SETUP.fillPosition);
const rimLight = new THREE.DirectionalLight(LIGHTING_SETUP.rimColor, LIGHTING_SETUP.rim);
rimLight.position.set(...LIGHTING_SETUP.rimPosition);
scene.add(ambientLight, keyLight, fillLight, rimLight);

const controls = new OrbitControls(camera, renderer.domElement);
controls.target.set(0, DEFAULT_CAMERA_VIEW.targetHeight, 0);
controls.enableDamping = true;
controls.update();

const state = {
  dictionary: [],
  dictionaryByGloss: new Map(),
  selectedGlosses: [],
  clipCache: new Map(),
  sentence: null,
  currentFrameIndex: 0,
  playbackAnimationFrame: null,
  playbackStartedAt: 0,
  loadedOnce: false,
};

const lookState = {
  renderFit: { ...DEFAULT_RENDER_FIT_SETTINGS },
};
const originalMaterialSettings = new WeakMap();
const keypointPreviewResizeState = {
  active: false,
  startX: 0,
  startY: 0,
  startWidth: 0,
  startHeight: 0,
};

const avatarState = {
  loaded: false,
  faceMode: initialFaceMode === 'default' ? DEFAULT_FACE_MODE : initialFaceMode,
  currentFrameData: null,
  pendingFrameIndex: 0,
  bones: new Map(),
  boneAliases: MAN03_BONE_ALIASES,
  bindRotations: new Map(),
  bindWorldPositions: new Map(),
  bindWorldQuaternions: new Map(),
  morphAliases: MAN03_MORPH_ALIASES,
  morphMeshes: [],
  renderMeshes: [],
  supportedMorphNames: new Set(),
  bindMorphValues: {},
  morphValues: {
    mouthOpen: 0,
    eyeBlinkLeft: 0,
    eyeBlinkRight: 0,
    browInnerUp: 0,
    jawOpen: 0,
    mouthPucker: 0,
    mouthFunnel: 0,
    mouthClose: 0,
    mouthPressLeft: 0,
    mouthPressRight: 0,
    mouthRollUpper: 0,
    mouthRollLower: 0,
    browOuterUpLeft: 0,
    browOuterUpRight: 0,
    browDownLeft: 0,
    browDownRight: 0,
    eyeSquintLeft: 0,
    eyeSquintRight: 0,
    eyeWideLeft: 0,
    eyeWideRight: 0,
    mouthSmileLeft: 0,
    mouthSmileRight: 0,
    mouthFrownLeft: 0,
    mouthFrownRight: 0,
    mouthStretchLeft: 0,
    mouthStretchRight: 0,
    mouthLeft: 0,
    mouthRight: 0,
    mouthUpperUpLeft: 0,
    mouthUpperUpRight: 0,
    mouthLowerDownLeft: 0,
    mouthLowerDownRight: 0,
    jawLeft: 0,
    jawRight: 0,
    jawForward: 0,
  },
  torsoCollision: {
    left: { active: false, pushWorld: new THREE.Vector3() },
    right: { active: false, pushWorld: new THREE.Vector3() },
  },
  faceHandProximity: {
    left: { active: false, forwardDelta: null, strength: 0 },
    right: { active: false, forwardDelta: null, strength: 0 },
  },
  twoHandContact: {
    active: false,
    minDistance: null,
    strength: 0,
  },
};

const {
  applyBoneQuaternion,
  applyMorphMap,
  captureBindPose,
  rememberBone,
  rememberMorphMesh,
  reportMissingAliases,
  resetPose,
  setBoneRotation,
} = createRigController(avatarState);

const {
  applyFingerChainsFromFrame,
  setHandOrientationFromFrame,
} = createHandRigAppliers({
  avatarState,
  scene,
  applyBoneQuaternion,
  setBoneTowardDirection,
  setBoneTowardDirectionFromParentSpace,
});

function setStatus(message) {
  elements.frameStatus.textContent = message;
}

function setModelStatus(message) {
  elements.modelStatus.textContent = message;
}

function resetTorsoCollisionState() {
  Object.values(avatarState.torsoCollision).forEach((collisionState) => {
    collisionState.active = false;
    collisionState.pushWorld.set(0, 0, 0);
  });
  Object.values(avatarState.faceHandProximity).forEach((proximityState) => {
    proximityState.active = false;
    proximityState.forwardDelta = null;
    proximityState.strength = 0;
  });
  avatarState.twoHandContact.active = false;
  avatarState.twoHandContact.minDistance = null;
  avatarState.twoHandContact.strength = 0;
}

function sentenceFrames() {
  return Array.isArray(state.sentence?.frames) ? state.sentence.frames : [];
}

function sentenceFps() {
  return Number(state.sentence?.fps) || 30;
}

function playbackSpeed() {
  const value = Number(elements.speed.value || 1);
  return THREE.MathUtils.clamp(Number.isFinite(value) ? value : 1, 0.25, 2);
}

function transitionFrameCount() {
  const value = Math.floor(Number(elements.transitionFrames.value));
  return Math.max(0, Number.isFinite(value) ? value : DEFAULT_TRANSITION_FRAMES);
}

function shouldUseInterpolation() {
  return elements.useInterpolation.checked && transitionFrameCount() > 0;
}

function shouldUseModelDefaultFace() {
  return elements.faceMode.value === 'default';
}

function readBlinkSyncSettings() {
  const mode = ['average', 'threshold'].includes(elements.blinkSyncMode?.value)
    ? elements.blinkSyncMode.value
    : 'off';
  const threshold = Number(elements.blinkSyncThreshold?.value);

  return {
    mode,
    threshold: Number.isFinite(threshold) ? threshold : 0.12,
  };
}

function renderBlinkSyncControls(settings = readBlinkSyncSettings()) {
  if (elements.blinkSyncThresholdValue) {
    elements.blinkSyncThresholdValue.textContent = settings.threshold.toFixed(2);
  }

  if (elements.blinkSyncThreshold) {
    elements.blinkSyncThreshold.disabled = settings.mode !== 'threshold';
  }
}

function applyBlinkSyncSettings() {
  renderBlinkSyncControls();
  showFrame(state.currentFrameIndex);
}

function clampFaceMorphs(morphs) {
  if (!morphs) {
    return morphs;
  }

  const clampedMorphs = { ...morphs };
  Object.entries(FACE_MORPH_LIMITS).forEach(([name, limit]) => {
    if (clampedMorphs[name] !== undefined) {
      clampedMorphs[name] = THREE.MathUtils.clamp(clampedMorphs[name], 0, limit);
    }
  });

  return clampedMorphs;
}

function setInputValue(input, value) {
  input.value = String(value);
}

function readCameraView() {
  return {
    distance: Number(elements.cameraDistance.value) || DEFAULT_CAMERA_VIEW.distance,
    fov: Number(elements.cameraFov.value) || DEFAULT_CAMERA_VIEW.fov,
    height: Number(elements.cameraHeight.value) || DEFAULT_CAMERA_VIEW.height,
    targetHeight: Number(elements.targetHeight.value) || DEFAULT_CAMERA_VIEW.targetHeight,
  };
}

function renderCameraValues(view = readCameraView()) {
  elements.cameraDistanceValue.textContent = view.distance.toFixed(2);
  elements.cameraHeightValue.textContent = view.height.toFixed(2);
  elements.targetHeightValue.textContent = view.targetHeight.toFixed(2);
  elements.cameraFovValue.textContent = String(Math.round(view.fov));
}

function applyCameraView(view = readCameraView()) {
  camera.position.set(0, view.height, view.distance);
  controls.target.set(0, view.targetHeight, 0);
  camera.fov = view.fov;
  camera.updateProjectionMatrix();
  controls.update();
  renderCameraValues(view);
}

function resetCameraView() {
  setInputValue(elements.cameraDistance, DEFAULT_CAMERA_VIEW.distance);
  setInputValue(elements.cameraHeight, DEFAULT_CAMERA_VIEW.height);
  setInputValue(elements.targetHeight, DEFAULT_CAMERA_VIEW.targetHeight);
  setInputValue(elements.cameraFov, DEFAULT_CAMERA_VIEW.fov);
  applyCameraView(DEFAULT_CAMERA_VIEW);
}

function readNumberInput(input, fallback) {
  const value = Number(input?.value);
  return Number.isFinite(value) ? value : fallback;
}

function readRenderFitSettings() {
  return {
    enabled: Boolean(elements.renderFitEnabled.checked),
    clothShadowLift: readNumberInput(elements.renderFitClothLift, DEFAULT_RENDER_FIT_SETTINGS.clothShadowLift),
    exposure: readNumberInput(elements.renderFitExposure, DEFAULT_RENDER_FIT_SETTINGS.exposure),
  };
}

function setRenderFitControls(settings) {
  elements.renderFitEnabled.checked = settings.enabled;
  setInputValue(elements.renderFitExposure, settings.exposure);
  setInputValue(elements.renderFitClothLift, settings.clothShadowLift);
  renderRenderFitValues(settings);
}

function renderRenderFitValues(settings = readRenderFitSettings()) {
  elements.renderFitExposureValue.textContent = settings.exposure.toFixed(2);
  elements.renderFitClothLiftValue.textContent = settings.clothShadowLift.toFixed(3);
}

function applyLightSetup(settings) {
  const renderFitEnabled = settings.enabled;
  const source = renderFitEnabled ? LIGHTING_SETUP : BASE_RENDER_SETTINGS;

  renderer.toneMapping = source.toneMapping;
  renderer.toneMappingExposure = renderFitEnabled ? settings.exposure : BASE_RENDER_SETTINGS.exposure;
  scene.environment = renderFitEnabled ? roomEnvironmentTexture : null;

  ambientLight.color.set(source.skyColor);
  ambientLight.groundColor.set(source.groundColor);
  ambientLight.intensity = source.ambient;

  keyLight.color.set(source.keyColor);
  keyLight.intensity = source.key;
  keyLight.position.set(...source.keyPosition);

  fillLight.color.set(source.fillColor);
  fillLight.intensity = source.fill;
  fillLight.position.set(...source.fillPosition);

  rimLight.color.set(source.rimColor);
  rimLight.intensity = source.rim;
  rimLight.position.set(...source.rimPosition);
}

function applyRenderFitSettings(options = {}) {
  const { updateMaterials = true } = options;
  lookState.renderFit = readRenderFitSettings();
  renderRenderFitValues(lookState.renderFit);
  applyLightSetup(lookState.renderFit);

  if (updateMaterials) {
    avatarState.renderMeshes.forEach((mesh) => applyViewerMaterialSettings(mesh));
  }
}

function resetRenderFitSettings() {
  lookState.renderFit = { ...DEFAULT_RENDER_FIT_SETTINGS };
  setRenderFitControls(lookState.renderFit);
  applyRenderFitSettings();
}

function keypointPreviewContext() {
  return elements.keypointPreview?.getContext('2d') ?? null;
}

function syncKeypointPreviewCanvasSize() {
  const canvas = elements.keypointPreview;

  if (!canvas) {
    return false;
  }

  const rect = canvas.getBoundingClientRect();
  const width = Math.max(1, Math.round(rect.width));
  const height = Math.max(1, Math.round(rect.height));

  if (canvas.width === width && canvas.height === height) {
    return false;
  }

  canvas.width = width;
  canvas.height = height;
  return true;
}

function flatKeypoint(flatArray, index, options = {}) {
  const {
    reference2d = null,
    stride = 4,
  } = options;
  const base = index * stride;

  if (!Array.isArray(flatArray) || base + stride - 1 >= flatArray.length) {
    return null;
  }

  const x = Number(flatArray[base]);
  const y = Number(flatArray[base + 1]);
  const z = stride >= 4 ? Number(flatArray[base + 2]) : 0;
  const confidence = Number(flatArray[base + stride - 1]) || 0;
  const referenceBase = index * 3;

  if (Array.isArray(reference2d) && referenceBase + 2 < reference2d.length) {
    const sourceX = Number(reference2d[referenceBase]);
    const sourceY = Number(reference2d[referenceBase + 1]);
    const sourceConfidence = Number(reference2d[referenceBase + 2]) || 0;

    if (
      !Number.isFinite(sourceX) ||
      !Number.isFinite(sourceY) ||
      sourceConfidence < KEYPOINT_PREVIEW_CONFIDENCE ||
      (Math.abs(sourceX) < 1e-6 && Math.abs(sourceY) < 1e-6)
    ) {
      return null;
    }
  }

  if (![x, y, z].every(Number.isFinite) || confidence < KEYPOINT_PREVIEW_CONFIDENCE) {
    return null;
  }

  return { x, y, z, confidence };
}

function collectPreviewPoints(frameData) {
  const people = frameData?.people ?? {};
  const groups = [
    {
      color: '#2563eb',
      edges: KEYPOINT_PREVIEW_POSE_EDGES,
      indices: KEYPOINT_PREVIEW_POSE_POINTS,
      lineWidth: 2.2,
      points: people.pose_keypoints_3d,
      reference2d: people.pose_keypoints_2d,
    },
    {
      color: '#a855f7',
      edges: KEYPOINT_PREVIEW_FACE_EDGES,
      indices: KEYPOINT_PREVIEW_FACE_POINTS,
      lineWidth: 0.9,
      pointRadius: 1.2,
      points: people.face_keypoints_3d,
      reference2d: people.face_keypoints_2d,
    },
    {
      color: '#16a34a',
      edges: KEYPOINT_PREVIEW_HAND_EDGES,
      indices: KEYPOINT_PREVIEW_HAND_POINTS,
      lineWidth: 1.4,
      points: people.hand_left_keypoints_3d,
      reference2d: people.hand_left_keypoints_2d,
    },
    {
      color: '#dc2626',
      edges: KEYPOINT_PREVIEW_HAND_EDGES,
      indices: KEYPOINT_PREVIEW_HAND_POINTS,
      lineWidth: 1.4,
      points: people.hand_right_keypoints_3d,
      reference2d: people.hand_right_keypoints_2d,
    },
  ];

  const points = groups.flatMap((group) =>
    group.indices.map((index) => flatKeypoint(group.points, index, group)).filter(Boolean),
  );

  if (!points.length) {
    return null;
  }

  const bounds = points.reduce((nextBounds, point) => ({
    minX: Math.min(nextBounds.minX, point.x),
    maxX: Math.max(nextBounds.maxX, point.x),
    minY: Math.min(nextBounds.minY, point.y),
    maxY: Math.max(nextBounds.maxY, point.y),
  }), {
    minX: Infinity,
    maxX: -Infinity,
    minY: Infinity,
    maxY: -Infinity,
  });

  return { bounds, groups };
}

function drawPreviewEdge(context, project, group, edge) {
  const from = flatKeypoint(group.points, edge[0], group);
  const to = flatKeypoint(group.points, edge[1], group);

  if (!from || !to) {
    return;
  }

  const a = project(from);
  const b = project(to);
  context.beginPath();
  context.moveTo(a.x, a.y);
  context.lineTo(b.x, b.y);
  context.stroke();
}

function drawPreviewPoints(context, project, group) {
  group.indices.forEach((index) => {
    const point = flatKeypoint(group.points, index, group);

    if (!point) {
      return;
    }

    const projected = project(point);
    context.beginPath();
    context.arc(projected.x, projected.y, index === 0 ? 2.4 : group.pointRadius ?? 1.8, 0, Math.PI * 2);
    context.fill();
  });
}

function clearKeypointPreview(message = 'No frame') {
  const canvas = elements.keypointPreview;

  if (!canvas) {
    return;
  }

  syncKeypointPreviewCanvasSize();
  const context = keypointPreviewContext();

  if (!context) {
    return;
  }

  context.clearRect(0, 0, canvas.width, canvas.height);
  context.fillStyle = 'rgba(15, 23, 42, 0.04)';
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.fillStyle = '#64748b';
  context.font = '12px sans-serif';
  context.textAlign = 'center';
  context.textBaseline = 'middle';
  context.fillText(message, canvas.width / 2, canvas.height / 2);
}

function renderKeypointPreview(frameData) {
  const canvas = elements.keypointPreview;

  if (!canvas) {
    return;
  }

  syncKeypointPreviewCanvasSize();
  const context = keypointPreviewContext();
  const previewData = collectPreviewPoints(frameData);

  if (!context) {
    return;
  }
  if (!previewData) {
    clearKeypointPreview('No keypoints');
    return;
  }

  const { bounds, groups } = previewData;
  const padding = 14;
  const width = Math.max(bounds.maxX - bounds.minX, 0.001);
  const height = Math.max(bounds.maxY - bounds.minY, 0.001);
  const scale = Math.min((canvas.width - padding * 2) / width, (canvas.height - padding * 2) / height);
  const offsetX = (canvas.width - width * scale) / 2;
  const offsetY = (canvas.height - height * scale) / 2;
  const project = (point) => ({
    x: offsetX + (point.x - bounds.minX) * scale,
    y: offsetY + (point.y - bounds.minY) * scale,
  });

  context.clearRect(0, 0, canvas.width, canvas.height);
  context.fillStyle = 'rgba(248, 250, 252, 0.72)';
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.lineCap = 'round';
  context.lineJoin = 'round';

  groups.forEach((group) => {
    context.strokeStyle = group.color;
    context.fillStyle = context.strokeStyle;
    context.lineWidth = group.lineWidth;
    group.edges.forEach((edge) => drawPreviewEdge(context, project, group, edge));
    drawPreviewPoints(context, project, group);
  });
}

function keypointPreviewSizeLimits() {
  const panel = elements.keypointPreviewPanel;
  const hostRect = panel?.parentElement?.getBoundingClientRect();
  const maxByHostWidth = hostRect ? hostRect.width - 36 : window.innerWidth * KEYPOINT_PREVIEW_MAX_VIEWPORT_RATIO;
  const maxByHostHeight = hostRect ? hostRect.height - 36 : window.innerHeight * KEYPOINT_PREVIEW_MAX_VIEWPORT_RATIO;

  return {
    minWidth: KEYPOINT_PREVIEW_MIN_WIDTH,
    minHeight: KEYPOINT_PREVIEW_MIN_HEIGHT,
    maxWidth: Math.max(KEYPOINT_PREVIEW_MIN_WIDTH, Math.min(maxByHostWidth, window.innerWidth * KEYPOINT_PREVIEW_MAX_VIEWPORT_RATIO)),
    maxHeight: Math.max(KEYPOINT_PREVIEW_MIN_HEIGHT, Math.min(maxByHostHeight, window.innerHeight * KEYPOINT_PREVIEW_MAX_VIEWPORT_RATIO)),
  };
}

function redrawKeypointPreview() {
  if (avatarState.currentFrameData) {
    renderKeypointPreview(avatarState.currentFrameData);
    return;
  }

  clearKeypointPreview('No sentence');
}

function setKeypointPreviewPanelSize(width, height) {
  const panel = elements.keypointPreviewPanel;

  if (!panel) {
    return;
  }

  const limits = keypointPreviewSizeLimits();
  const nextWidth = THREE.MathUtils.clamp(width, limits.minWidth, limits.maxWidth);
  const nextHeight = THREE.MathUtils.clamp(height, limits.minHeight, limits.maxHeight);
  panel.style.width = `${Math.round(nextWidth)}px`;
  panel.style.height = `${Math.round(nextHeight)}px`;
  redrawKeypointPreview();
}

function startKeypointPreviewResize(event) {
  const panel = elements.keypointPreviewPanel;
  const handle = elements.keypointPreviewResize;

  if (!panel || !handle) {
    return;
  }

  const rect = panel.getBoundingClientRect();
  keypointPreviewResizeState.active = true;
  keypointPreviewResizeState.startX = event.clientX;
  keypointPreviewResizeState.startY = event.clientY;
  keypointPreviewResizeState.startWidth = rect.width;
  keypointPreviewResizeState.startHeight = rect.height;
  handle.setPointerCapture?.(event.pointerId);
  event.preventDefault();
  event.stopPropagation();
}

function updateKeypointPreviewResize(event) {
  if (!keypointPreviewResizeState.active) {
    return;
  }

  const nextWidth = keypointPreviewResizeState.startWidth + event.clientX - keypointPreviewResizeState.startX;
  const nextHeight = keypointPreviewResizeState.startHeight + event.clientY - keypointPreviewResizeState.startY;
  setKeypointPreviewPanelSize(nextWidth, nextHeight);
  event.preventDefault();
}

function stopKeypointPreviewResize(event) {
  if (!keypointPreviewResizeState.active) {
    return;
  }

  keypointPreviewResizeState.active = false;
  elements.keypointPreviewResize?.releasePointerCapture?.(event.pointerId);
  event.preventDefault();
}

function nudgeKeypointPreviewSize(deltaWidth, deltaHeight) {
  const panel = elements.keypointPreviewPanel;

  if (!panel) {
    return;
  }

  const rect = panel.getBoundingClientRect();
  setKeypointPreviewPanelSize(rect.width + deltaWidth, rect.height + deltaHeight);
}

function setupKeypointPreviewResizing() {
  const handle = elements.keypointPreviewResize;

  if (!handle) {
    return;
  }

  handle.addEventListener('pointerdown', startKeypointPreviewResize);
  handle.addEventListener('pointermove', updateKeypointPreviewResize);
  handle.addEventListener('pointerup', stopKeypointPreviewResize);
  handle.addEventListener('pointercancel', stopKeypointPreviewResize);
  handle.addEventListener('keydown', (event) => {
    const step = event.shiftKey ? 24 : 8;

    if (event.key === 'ArrowRight') {
      nudgeKeypointPreviewSize(step, 0);
    } else if (event.key === 'ArrowLeft') {
      nudgeKeypointPreviewSize(-step, 0);
    } else if (event.key === 'ArrowDown') {
      nudgeKeypointPreviewSize(0, step);
    } else if (event.key === 'ArrowUp') {
      nudgeKeypointPreviewSize(0, -step);
    } else {
      return;
    }

    event.preventDefault();
  });
}

async function fetchJson(url) {
  const response = await fetch(url);

  if (!response.ok) {
    throw new Error(`Failed to load ${url}: ${response.status}`);
  }

  return response.json();
}

function validateClip(payload, label) {
  if (payload?.schema_version !== 'sign-keypoint-clip/v1') {
    throw new Error(`${label} is not sign-keypoint-clip/v1.`);
  }

  if (!Array.isArray(payload.frames) || payload.frames.length === 0) {
    throw new Error(`${label} has no frames.`);
  }

  payload.frames.forEach((frame, index) => {
    const people = frame?.people;
    const required = [
      'pose_keypoints_3d',
      'hand_left_keypoints_3d',
      'hand_right_keypoints_3d',
    ];
    required.forEach((key) => {
      if (!Array.isArray(people?.[key])) {
        throw new Error(`${label} frame ${index} is missing ${key}.`);
      }
    });
  });
}

function cloneFrame(frame, frameIndex) {
  const people = frame.people || {};
  return {
    frame_index: frameIndex,
    people: {
      pose_keypoints_2d: [...(people.pose_keypoints_2d || [])],
      pose_keypoints_3d: [...(people.pose_keypoints_3d || [])],
      hand_left_keypoints_2d: [...(people.hand_left_keypoints_2d || [])],
      hand_left_keypoints_3d: [...(people.hand_left_keypoints_3d || [])],
      hand_right_keypoints_2d: [...(people.hand_right_keypoints_2d || [])],
      hand_right_keypoints_3d: [...(people.hand_right_keypoints_3d || [])],
      face_keypoints_2d: [...(people.face_keypoints_2d || [])],
      face_keypoints_3d: [...(people.face_keypoints_3d || [])],
    },
  };
}

async function loadClip(entry) {
  if (state.clipCache.has(entry.gloss)) {
    return state.clipCache.get(entry.gloss);
  }

  const payload = await fetchJson(entry.path);
  validateClip(payload, entry.gloss);
  state.clipCache.set(entry.gloss, payload);
  return payload;
}

async function buildSentencePayload(glosses) {
  const clips = [];

  for (const gloss of glosses) {
    const entry = state.dictionaryByGloss.get(gloss);
    if (!entry) {
      throw new Error(`Unknown gloss: ${gloss}`);
    }
    clips.push(await loadClip(entry));
  }

  const transitionCount = shouldUseInterpolation() ? transitionFrameCount() : 0;
  const fps = Number(clips[0]?.fps) || 30;

  return composeSentenceFromClips(clips, {
    targetFps: fps,
    transitionFrames: transitionCount,
    transitionMethod: 'smoothstep',
    allowTransitionFallback: true,
  });
}

function renderDictionaryList() {
  const query = elements.wordSearch.value.trim().toLocaleLowerCase('ko');
  const matches = state.dictionary.filter((entry) =>
    entry.gloss.toLocaleLowerCase('ko').includes(query),
  );
  const visible = matches.slice(0, WORD_RENDER_LIMIT);

  elements.wordList.innerHTML = '';

  visible.forEach((entry) => {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = `${entry.gloss} (${entry.frameCount})`;
    button.title = entry.file;
    button.addEventListener('click', () => addGloss(entry.gloss));
    elements.wordList.append(button);
  });

  if (matches.length > WORD_RENDER_LIMIT) {
    const more = document.createElement('button');
    more.type = 'button';
    more.disabled = true;
    more.textContent = `+ ${matches.length - WORD_RENDER_LIMIT} more`;
    elements.wordList.append(more);
  }
}

function renderSelectedWords() {
  elements.selectedWords.innerHTML = '';
  elements.selectedEmpty.hidden = state.selectedGlosses.length > 0;

  state.selectedGlosses.forEach((gloss, index) => {
    const button = document.createElement('button');
    button.type = 'button';
    const number = document.createElement('span');
    number.className = 'word-index';
    number.textContent = String(index + 1);
    const label = document.createElement('span');
    label.textContent = gloss;
    const remove = document.createElement('span');
    remove.className = 'remove-word';
    remove.textContent = 'Remove';
    button.append(number, label, remove);
    button.addEventListener('click', () => removeGloss(index));
    elements.selectedWords.append(button);
  });
}

function renderSentenceMeta() {
  if (!state.sentence) {
    elements.sequenceMeta.textContent = 'No payload';
    elements.frameRange.max = '0';
    elements.frameRange.value = '0';
    elements.frameNumber.value = '0';
    elements.play.disabled = true;
    clearKeypointPreview('No sentence');
    return;
  }

  const frames = sentenceFrames();
  elements.frameRange.max = String(Math.max(0, frames.length - 1));
  elements.frameNumber.max = String(Math.max(0, frames.length - 1));
  elements.play.disabled = frames.length === 0;
  elements.sequenceMeta.textContent = JSON.stringify({
    schema_version: state.sentence.schema_version,
    fps: state.sentence.fps,
    glosses: state.sentence.glosses,
    frame_count: frames.length,
    transition_frames: shouldUseInterpolation() ? transitionFrameCount() : 0,
    segments: state.sentence.segments,
  }, null, 2);
}

async function rebuildSentence(options = {}) {
  stopPlayback();

  if (!state.selectedGlosses.length) {
    state.sentence = null;
    renderSentenceMeta();
    setStatus('No sentence');
    clearKeypointPreview('No sentence');
    return;
  }

  setStatus('Building sentence');
  state.sentence = await buildSentencePayload(state.selectedGlosses);
  state.currentFrameIndex = 0;
  renderSentenceMeta();
  showFrame(0);

  if (options.autoplay) {
    playSentence();
  }
}

function addGloss(gloss) {
  if (!state.dictionaryByGloss.has(gloss)) {
    setStatus(`Unknown gloss: ${gloss}`);
    return;
  }

  state.selectedGlosses.push(gloss);
  renderSelectedWords();
  rebuildSentence().catch((error) => {
    console.error(error);
    setStatus(error.message);
  });
}

function removeGloss(index) {
  state.selectedGlosses.splice(index, 1);
  renderSelectedWords();
  rebuildSentence().catch((error) => {
    console.error(error);
    setStatus(error.message);
  });
}

function clearSentence() {
  state.selectedGlosses = [];
  renderSelectedWords();
  rebuildSentence().catch((error) => {
    console.error(error);
    setStatus(error.message);
  });
}

async function loadDictionary() {
  const payload = await fetchJson('/words-index.json');
  state.dictionary = Array.isArray(payload.words) ? payload.words : [];
  state.dictionaryByGloss = new Map(state.dictionary.map((entry) => [entry.gloss, entry]));

  elements.dictionaryStats.textContent =
    `${state.dictionary.length} valid words, ${payload.invalidCount || 0} invalid files`;
  renderDictionaryList();

  if (initialWords.length) {
    state.selectedGlosses = initialWords.filter((word) => state.dictionaryByGloss.has(word));
    renderSelectedWords();
    await rebuildSentence({ autoplay: autoplayOnReady });
  }
}

function hasReliableHandBasis(handPoints, minConfidence = 0.05) {
  return [0, 5, 9, 13].every((index) =>
    getKeypoint3DConfidence(handPoints, index) >= minConfidence,
  );
}

function clampWeightedAngle(value, limit, weight = 1) {
  return THREE.MathUtils.clamp((value ?? 0) * weight, -limit, limit);
}

function applyHeadPose(headPose, smoothing = 1) {
  if (!headPose) {
    return;
  }

  setBoneRotation(
    'Neck',
    new THREE.Euler(
      clampWeightedAngle(headPose.neckPitch, SAFE_HEAD_LIMITS.neckPitch, SAFE_HEAD_POSE_WEIGHT),
      clampWeightedAngle(headPose.neckYaw, SAFE_HEAD_LIMITS.neckYaw, SAFE_HEAD_POSE_WEIGHT),
      clampWeightedAngle(headPose.neckRoll, SAFE_HEAD_LIMITS.neckRoll, SAFE_HEAD_POSE_WEIGHT),
    ),
    smoothing,
  );
  setBoneRotation(
    'Head',
    new THREE.Euler(
      clampWeightedAngle(headPose.headPitch, SAFE_HEAD_LIMITS.headPitch, SAFE_HEAD_POSE_WEIGHT),
      clampWeightedAngle(headPose.headYaw, SAFE_HEAD_LIMITS.headYaw, SAFE_HEAD_POSE_WEIGHT),
      clampWeightedAngle(headPose.headRoll, SAFE_HEAD_LIMITS.headRoll, SAFE_HEAD_POSE_WEIGHT),
    ),
    smoothing,
  );
}

function getBindParentDirection(boneName, childName) {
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
}

function getBindWorldDirection(boneName, childName) {
  const bindBonePosition = avatarState.bindWorldPositions?.get(boneName);
  const bindChildPosition = avatarState.bindWorldPositions?.get(childName);

  if (!bindBonePosition || !bindChildPosition) {
    return null;
  }

  const bindWorldDirection = bindChildPosition.clone().sub(bindBonePosition);

  return bindWorldDirection.lengthSq() > 1e-8
    ? bindWorldDirection.normalize()
    : null;
}

function getBindWorldLength(boneName, childName) {
  const bindBonePosition = avatarState.bindWorldPositions?.get(boneName);
  const bindChildPosition = avatarState.bindWorldPositions?.get(childName);

  return bindBonePosition && bindChildPosition
    ? bindBonePosition.distanceTo(bindChildPosition)
    : null;
}

function avatarToDatasetScale(pose) {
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
}

function fixedShoulderArmDirection(armBoneName, forearmBoneName, shoulderPoint, elbowPoint, targetWeight = FIXED_SHOULDER_ARM_TARGET_WEIGHT) {
  const keypointDirection = pointDirection(shoulderPoint, elbowPoint);
  const bindDirection = getBindWorldDirection(armBoneName, forearmBoneName);

  if (!bindDirection) {
    return keypointDirection;
  }

  return blendDirections(
    bindDirection,
    keypointDirection,
    targetWeight,
  );
}

function solveAvatarArmIkDirections(sidePrefix, shoulderPoint, elbowPoint, wristPoint, pose) {
  return solveTwoBoneArmIkDirections(shoulderPoint, elbowPoint, wristPoint, {
    forearmLength: getBindWorldLength(`${sidePrefix}ForeArm`, `${sidePrefix}Hand`),
    scale: avatarToDatasetScale(pose),
    upperLength: getBindWorldLength(`${sidePrefix}Arm`, `${sidePrefix}ForeArm`),
  });
}

function blendIkDirection(fkDirection, ikDirection, weight) {
  if (!ikDirection || weight <= 0) {
    return fkDirection;
  }

  return blendDirections(fkDirection, ikDirection, THREE.MathUtils.clamp(weight, 0, 1));
}

function limitedBindRelativeDirection(boneName, childName, targetDirectionWorld, targetWeight, maxAngle) {
  const bindDirection = getBindWorldDirection(boneName, childName);

  if (!bindDirection) {
    return targetDirectionWorld;
  }

  const weightedDirection = blendDirections(bindDirection, targetDirectionWorld, targetWeight);
  const angle = bindDirection.angleTo(weightedDirection);

  if (!Number.isFinite(angle) || angle <= maxAngle) {
    return weightedDirection;
  }

  return blendDirections(bindDirection, weightedDirection, maxAngle / angle);
}

function setBoneTowardDirection(boneName, childName, targetDirectionWorld, options = {}) {
  const smoothing = options.smoothing ?? 1;
  const bindBlend = options.bindBlend ?? 0;
  const bone = avatarState.bones.get(boneName);
  const child = avatarState.bones.get(childName);
  const bindRotation = avatarState.bindRotations.get(boneName);

  if (!bone || !child || !bindRotation) {
    return;
  }

  const bindParentDirection = getBindParentDirection(boneName, childName)
    ?? child.position.clone().normalize().applyQuaternion(bindRotation);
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
}

function setBoneTowardDirectionFromParentSpace(boneName, bindParentDirection, targetDirectionWorld, options = {}) {
  const smoothing = options.smoothing ?? 1;
  const bone = avatarState.bones.get(boneName);
  const bindRotation = avatarState.bindRotations.get(boneName);

  if (!bone || !bindRotation) {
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
}

function applyFrameData(frameData, frameIndex, options = {}) {
  if (!avatarState.loaded) {
    avatarState.pendingFrameIndex = frameIndex;
    return;
  }

  const {
    preserveCurrentPose = false,
    boneSmoothing = 1,
    morphSmoothing = 1,
  } = options;

  avatarState.currentFrameData = frameData;
  avatarState.faceMode = elements.faceMode.value === 'faithful' ? 'faithful' : DEFAULT_FACE_MODE;

  const pose = frameData.people.pose_keypoints_3d;
  const leftHand = frameData.people.hand_left_keypoints_3d;
  const rightHand = frameData.people.hand_right_keypoints_3d;
  const face = frameData.people.face_keypoints_3d;
  renderKeypointPreview(frameData);

  if (!preserveCurrentPose) {
    resetPose();
    resetTorsoCollisionState();
  }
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
    frameData,
    'left',
    leftElbow,
    leftCanonicalWrist,
    { sequence: null, correctionProfile: false, correctionMode: null },
  );
  const correctedRightArm = computeCorrectedArmPoints(
    frameData,
    'right',
    rightElbow,
    rightCanonicalWrist,
    { sequence: null, correctionProfile: false, correctionMode: null },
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
    smoothing: preserveCurrentPose ? TORSO_COLLISION_OPTIONS.smoothing : 1,
    state: avatarState.torsoCollision.left,
    torsoBasis: torsoMotion.torsoBasis,
    handPoints: leftHand,
  });
  const rightArm = applyTorsoCollisionCorrection(pose, correctedRightArm, {
    ...TORSO_COLLISION_OPTIONS,
    smoothing: preserveCurrentPose ? TORSO_COLLISION_OPTIONS.smoothing : 1,
    state: avatarState.torsoCollision.right,
    torsoBasis: torsoMotion.torsoBasis,
    handPoints: rightHand,
  });
  const headFaceResult = computeHeadFaceStrategy(frameData, {
    mode: avatarState.faceMode,
    faceCalibration: null,
    blinkSync: readBlinkSyncSettings(),
  });
  const torsoSmoothing = preserveCurrentPose ? Math.min(boneSmoothing, 0.08) : boneSmoothing;

  if (ENABLE_TORSO_POSE) {
    const spine1Direction = limitedBindRelativeDirection(
      'Spine1',
      'Spine2',
      torsoMotion.spine1Direction,
      SAFE_TORSO_TARGET_WEIGHT,
      SAFE_TORSO_LIMITS.Spine1,
    );
    const spine2Direction = limitedBindRelativeDirection(
      'Spine2',
      'Neck',
      torsoMotion.spine2Direction,
      SAFE_TORSO_TARGET_WEIGHT,
      SAFE_TORSO_LIMITS.Spine2,
    );

    setBoneTowardDirection('Spine1', 'Spine2', spine1Direction, {
      smoothing: torsoSmoothing,
      bindBlend: 0,
    });
    scene.updateMatrixWorld(true);

    setBoneTowardDirection('Spine2', 'Neck', spine2Direction, {
      smoothing: torsoSmoothing,
      bindBlend: 0,
    });
    scene.updateMatrixWorld(true);
  }

  if (ENABLE_HEAD_POSE) {
    applyHeadPose(headFaceResult.headPose, torsoSmoothing);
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
    THREE.MathUtils.lerp(FIXED_SHOULDER_ARM_TARGET_WEIGHT, CONTACT_SHOULDER_ARM_TARGET_WEIGHT, twoHandContact.strength),
    THREE.MathUtils.lerp(FIXED_SHOULDER_ARM_TARGET_WEIGHT, FACE_HAND_SHOULDER_ARM_TARGET_WEIGHT, leftFaceProximity.strength),
  );
  const rightShoulderArmTargetWeight = Math.max(
    THREE.MathUtils.lerp(FIXED_SHOULDER_ARM_TARGET_WEIGHT, CONTACT_SHOULDER_ARM_TARGET_WEIGHT, twoHandContact.strength),
    THREE.MathUtils.lerp(FIXED_SHOULDER_ARM_TARGET_WEIGHT, FACE_HAND_SHOULDER_ARM_TARGET_WEIGHT, rightFaceProximity.strength),
  );
  const leftUpperDirection = blendIkDirection(fixedShoulderArmDirection(
    'LeftArm',
    'LeftForeArm',
    leftShoulder,
    leftArm.elbow,
    leftShoulderArmTargetWeight,
  ), leftIkDirections?.upperDirection, leftIkWeight);
  const rightUpperDirection = blendIkDirection(fixedShoulderArmDirection(
    'RightArm',
    'RightForeArm',
    rightShoulder,
    rightArm.elbow,
    rightShoulderArmTargetWeight,
  ), rightIkDirections?.upperDirection, rightIkWeight);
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

  setBoneTowardDirection('LeftArm', 'LeftForeArm', leftUpperDirection, {
    smoothing: boneSmoothing,
  });
  setBoneTowardDirection('RightArm', 'RightForeArm', rightUpperDirection, {
    smoothing: boneSmoothing,
  });
  scene.updateMatrixWorld(true);

  setBoneTowardDirection('LeftForeArm', 'LeftHand', leftForearmDirection, {
    smoothing: boneSmoothing,
  });
  setBoneTowardDirection('RightForeArm', 'RightHand', rightForearmDirection, {
    smoothing: boneSmoothing,
  });
  scene.updateMatrixWorld(true);

  if (hasReliableHandBasis(leftHand)) {
    setHandOrientationFromFrame(
      'Left',
      leftArm.wrist,
      getKeypoint3D(leftHand, 5),
      getKeypoint3D(leftHand, 9),
      getKeypoint3D(leftHand, 13),
      { smoothing: boneSmoothing },
    );
  }
  if (hasReliableHandBasis(rightHand)) {
    setHandOrientationFromFrame(
      'Right',
      rightArm.wrist,
      getKeypoint3D(rightHand, 5),
      getKeypoint3D(rightHand, 9),
      getKeypoint3D(rightHand, 13),
      { smoothing: boneSmoothing },
    );
  }
  scene.updateMatrixWorld(true);

  applyFingerChainsFromFrame('Left', leftHand, { smoothing: boneSmoothing });
  applyFingerChainsFromFrame('Right', rightHand, { smoothing: boneSmoothing });
  if (!shouldUseModelDefaultFace()) {
    applyMorphMap(clampFaceMorphs(headFaceResult.morphs), morphSmoothing);
  }

  state.currentFrameIndex = frameIndex;
  elements.frameRange.value = String(frameIndex);
  elements.frameNumber.value = String(frameIndex);
  setStatus(`Frame ${frameIndex + 1}/${sentenceFrames().length} | ${sentenceFps()}fps | ${playbackSpeed()}x`);
}

function showFrame(rawFrameIndex, options = {}) {
  const frames = sentenceFrames();
  if (!frames.length) {
    return;
  }

  const frameIndex = THREE.MathUtils.clamp(Math.floor(Number(rawFrameIndex) || 0), 0, frames.length - 1);
  applyFrameData(frames[frameIndex], frameIndex, options);
}

function stopPlayback() {
  if (state.playbackAnimationFrame !== null) {
    window.cancelAnimationFrame(state.playbackAnimationFrame);
    state.playbackAnimationFrame = null;
  }
}

function showBindPose() {
  stopPlayback();
  resetPose();
  resetTorsoCollisionState();
  scene.updateMatrixWorld(true);
  state.currentFrameIndex = 0;
  elements.frameRange.value = '0';
  elements.frameNumber.value = '0';
  clearKeypointPreview('T pose');
  setStatus('T pose');
}

function playSentence() {
  const frames = sentenceFrames();
  if (!frames.length) {
    return;
  }

  stopPlayback();
  state.playbackStartedAt = performance.now();

  const tick = () => {
    const elapsedSec = (performance.now() - state.playbackStartedAt) / 1000;
    const nextFrame = Math.floor(elapsedSec * sentenceFps() * playbackSpeed());

    if (nextFrame >= frames.length) {
      showFrame(frames.length - 1, {
        preserveCurrentPose: true,
        boneSmoothing: 0.35,
        morphSmoothing: 0.18,
      });
      stopPlayback();
      return;
    }

    showFrame(nextFrame, {
      preserveCurrentPose: true,
      boneSmoothing: 0.35,
      morphSmoothing: 0.18,
    });
    state.playbackAnimationFrame = window.requestAnimationFrame(tick);
  };

  showFrame(0);
  state.playbackAnimationFrame = window.requestAnimationFrame(tick);
}

function addTypedWord() {
  const gloss = elements.wordSearch.value.trim();
  if (!gloss) {
    return;
  }
  addGloss(gloss);
}

function setupEvents() {
  elements.wordSearch.addEventListener('input', renderDictionaryList);
  elements.addTypedWord.addEventListener('click', addTypedWord);
  elements.clearSentence.addEventListener('click', clearSentence);
  elements.play.addEventListener('click', playSentence);
  elements.stop.addEventListener('click', stopPlayback);
  elements.resetPose.addEventListener('click', showBindPose);
  elements.transitionFrames.addEventListener('change', () => rebuildSentence().catch((error) => setStatus(error.message)));
  elements.useInterpolation.addEventListener('change', () => rebuildSentence().catch((error) => setStatus(error.message)));
  elements.faceMode.addEventListener('change', () => showFrame(state.currentFrameIndex));
  elements.blinkSyncMode.addEventListener('change', applyBlinkSyncSettings);
  elements.blinkSyncThreshold.addEventListener('input', applyBlinkSyncSettings);
  elements.frameRange.addEventListener('input', () => {
    stopPlayback();
    showFrame(elements.frameRange.value);
  });
  elements.frameNumber.addEventListener('change', () => {
    stopPlayback();
    showFrame(elements.frameNumber.value);
  });
  [
    elements.cameraDistance,
    elements.cameraHeight,
    elements.targetHeight,
    elements.cameraFov,
  ].forEach((input) => {
    input.addEventListener('input', () => applyCameraView());
  });
  elements.resetCamera.addEventListener('click', resetCameraView);
  [
    elements.renderFitEnabled,
    elements.renderFitExposure,
    elements.renderFitClothLift,
  ].forEach((input) => {
    input.addEventListener('input', () => applyRenderFitSettings());
    input.addEventListener('change', () => applyRenderFitSettings());
  });
  elements.resetRenderFit.addEventListener('click', resetRenderFitSettings);
  setupKeypointPreviewResizing();
  elements.wordSearch.addEventListener('keydown', (event) => {
    if (event.key === 'Enter') {
      addTypedWord();
    }
  });
}

function materialName(material, mesh) {
  return `${material?.name || ''} ${mesh?.name || ''}`.toLowerCase();
}

function materialKind(material, mesh) {
  const name = materialName(material, mesh);

  if (name.includes('eye') || name.includes('cornea')) {
    return 'eye';
  }

  if (
    name.includes('teeth')
    || name.includes('tongue')
    || name.includes('nail')
    || name.includes('eyelash')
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
    name.includes('cloth')
    || name.includes('look')
    || name.includes('shirt')
    || name.includes('pants')
    || name.includes('pant')
    || name.includes('jeans')
    || name.includes('shoes')
    || name.includes('sneaker')
    || name.includes('coverall')
  ) {
    return 'cloth';
  }

  return 'avatar';
}

function suppressUnmappedEmissive(material) {
  if (!material?.emissive || material.emissiveMap) {
    return;
  }

  const emissiveStrength = Math.max(material.emissive.r, material.emissive.g, material.emissive.b);

  if (emissiveStrength < 0.5) {
    return;
  }

  material.emissive.setRGB(0, 0, 0);
  if ('emissiveIntensity' in material) {
    material.emissiveIntensity = 0;
  }
}

function rememberOriginalMaterialSettings(material) {
  if (!material || originalMaterialSettings.has(material)) {
    return;
  }

  originalMaterialSettings.set(material, {
    emissive: material.emissive?.clone() ?? null,
    emissiveIntensity: material.emissiveIntensity,
    envMapIntensity: material.envMapIntensity,
    metalness: material.metalness,
    roughness: material.roughness,
  });
}

function restoreOriginalMaterialSettings(material) {
  const original = originalMaterialSettings.get(material);

  if (!material || !original) {
    return;
  }

  if ('roughness' in material && original.roughness !== undefined) {
    material.roughness = original.roughness;
  }
  if ('metalness' in material && original.metalness !== undefined) {
    material.metalness = original.metalness;
  }
  if ('envMapIntensity' in material && original.envMapIntensity !== undefined) {
    material.envMapIntensity = original.envMapIntensity;
  }
  if (material.emissive && original.emissive) {
    material.emissive.copy(original.emissive);
  }
  if ('emissiveIntensity' in material && original.emissiveIntensity !== undefined) {
    material.emissiveIntensity = original.emissiveIntensity;
  }

  material.needsUpdate = true;
}

function applyViewerMaterialSettings(mesh) {
  const materials = Array.isArray(mesh.material) ? mesh.material : [mesh.material];

  materials.filter(Boolean).forEach((material) => {
    const kind = materialKind(material, mesh);

    suppressUnmappedEmissive(material);
    rememberOriginalMaterialSettings(material);

    if (!lookState.renderFit.enabled) {
      restoreOriginalMaterialSettings(material);
      return;
    }

    if ('roughness' in material) {
      if (kind === 'cloth') {
        material.roughness = MATERIAL_TUNING.clothRoughness;
      } else if (kind === 'hair') {
        material.roughness = MATERIAL_TUNING.hairRoughness;
      } else if (kind === 'skin') {
        material.roughness = MATERIAL_TUNING.skinRoughness;
      }
    }
    if ('metalness' in material && kind !== 'hair') {
      material.metalness = 0;
    }
    if ('envMapIntensity' in material) {
      if (kind === 'cloth') {
        material.envMapIntensity = MATERIAL_TUNING.clothEnvIntensity;
      } else if (kind === 'hair') {
        material.envMapIntensity = MATERIAL_TUNING.hairEnvIntensity;
      } else if (kind === 'skin') {
        material.envMapIntensity = MATERIAL_TUNING.skinEnvIntensity;
      } else if (kind === 'eye') {
        material.envMapIntensity = MATERIAL_TUNING.eyeEnvIntensity;
      }
    }
    if (material.emissive) {
      if (kind === 'cloth') {
        material.emissive.setRGB(
          lookState.renderFit.clothShadowLift,
          lookState.renderFit.clothShadowLift,
          lookState.renderFit.clothShadowLift,
        );
        material.emissiveIntensity = 1;
      }
    }

    material.needsUpdate = true;
  });
}

new GLTFLoader().load(
  '/models/model.glb',
  (gltf) => {
    const avatar = gltf.scene;
    scene.add(avatar);

    avatar.traverse((child) => {
      if (child.isBone) {
        rememberBone(child);
      }

      if (child.isMesh) {
        child.castShadow = true;
        child.frustumCulled = false;
        avatarState.renderMeshes.push(child);
        if (child.morphTargetDictionary && rememberMorphMesh) {
          rememberMorphMesh(child);
        }
        applyViewerMaterialSettings(child);
      }
    });

    const avatarBox = new THREE.Box3().setFromObject(avatar);
    const center = avatarBox.getCenter(new THREE.Vector3());
    avatar.position.sub(center);
    avatar.position.y = 0;
    captureBindPose(scene);
    reportMissingAliases();
    avatarState.loaded = true;
    setModelStatus('Model ready');

    if (sentenceFrames().length) {
      showFrame(avatarState.pendingFrameIndex);
    }
  },
  undefined,
  (error) => {
    console.error(error);
    setModelStatus(error.message);
  },
);

function onResize() {
  const width = elements.canvas.clientWidth;
  const height = elements.canvas.clientHeight;

  camera.aspect = width / height;
  camera.updateProjectionMatrix();
  renderer.setSize(width, height);

  if (elements.keypointPreviewPanel) {
    const rect = elements.keypointPreviewPanel.getBoundingClientRect();
    setKeypointPreviewPanelSize(rect.width, rect.height);
  }
}

window.addEventListener('resize', onResize);

function animate() {
  controls.update();
  renderer.render(scene, camera);
  window.requestAnimationFrame(animate);
}

setupEvents();
renderBlinkSyncControls();
setRenderFitControls(lookState.renderFit);
applyRenderFitSettings({ updateMaterials: false });
applyCameraView(DEFAULT_CAMERA_VIEW);
clearKeypointPreview('No sentence');
renderSelectedWords();
renderSentenceMeta();
loadDictionary().catch((error) => {
  console.error(error);
  elements.dictionaryStats.textContent = error.message;
  setStatus(error.message);
});
animate();
