import './style.css';
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import {
  DEFAULT_FACE_MODE,
  FACE_MODES,
  buildSequenceFaceCalibrationFromFrames,
  computeHeadFaceStrategy,
} from './lib/head-face-strategies.js';
import { createKeypointPreview } from './preview/keypoint-preview.js';
import {
  buildCompareViewerUrl,
  createSequenceStore,
  getFrameNumberFromName,
  pickRandomMiddleFrameName,
} from './data/sequence-store.js';
import { createRigController } from './viewer/rig-controller.js';
import {
  getKeypoint3D,
  pointDirection,
} from './viewer/keypoint-utils.js';
import {
  computeCorrectedArmPoints,
  computeSharedTorsoMotion,
  createHandRigAppliers,
} from './viewer/body-motion.js';

const container = document.querySelector('#viewer-canvas');
const frameLabelEl = document.querySelector('#frame-label');
const referenceVideoEl = document.querySelector('#reference-video');
const keypointCanvas = document.querySelector('#keypoint-canvas');
const referenceFaceCanvas = document.querySelector('#reference-face-canvas');
const keypointFaceCanvas = document.querySelector('#keypoint-face-canvas');
const sequenceSelectEl = document.querySelector('#sequence-select');
const expandButtons = document.querySelectorAll('.expand-button');
const toggleKeypointCardButton = document.querySelector('#toggle-keypoint-card');

const applyRandomFrameButton = document.querySelector('#apply-random-frame');
const applySpecificFrameButton = document.querySelector('#apply-specific-frame');
const playSequenceButton = document.querySelector('#play-sequence');
const stopSequenceButton = document.querySelector('#stop-sequence');
const frameNumberInput = document.querySelector('#frame-number-input');
const compareLinkSummaryEl = document.querySelector('#compare-link-summary');
const compareVersionSelectEl = document.querySelector('#compare-version-select');
const openCompareVersionButton = document.querySelector('#open-compare-version');
const {
  configureKeypointCanvas,
  renderKeypointPreview,
  renderReferenceFaceZoom,
} = createKeypointPreview({
  keypointCanvas,
  referenceVideoEl,
  referenceFaceCanvas,
  keypointFaceCanvas,
});

const scene = new THREE.Scene();
scene.background = new THREE.Color('#0f172a');

const camera = new THREE.PerspectiveCamera(
  35,
  container.clientWidth / container.clientHeight,
  0.1,
  100,
);
camera.position.set(0, 1.5, 3.5);

const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.setSize(container.clientWidth, container.clientHeight);
renderer.outputColorSpace = THREE.SRGBColorSpace;
container.appendChild(renderer.domElement);

const controls = new OrbitControls(camera, renderer.domElement);
controls.target.set(0, 1.2, 0);
controls.enableDamping = true;

scene.add(new THREE.AmbientLight('#ffffff', 1.8));

const keyLight = new THREE.DirectionalLight('#fff7ed', 2.8);
keyLight.position.set(3, 5, 3);
scene.add(keyLight);

const rimLight = new THREE.DirectionalLight('#bfdbfe', 1.6);
rimLight.position.set(-3, 2, -2);
scene.add(rimLight);

const floor = new THREE.Mesh(
  new THREE.CircleGeometry(4, 64),
  new THREE.MeshStandardMaterial({
    color: '#111827',
    roughness: 0.9,
    metalness: 0.05,
  }),
);
floor.rotation.x = -Math.PI / 2;
floor.position.y = -0.02;
scene.add(floor);

const grid = new THREE.GridHelper(8, 16, '#475569', '#1f2937');
scene.add(grid);

const axes = new THREE.AxesHelper(0.75);
axes.position.set(-1.2, 0.05, 0);
scene.add(axes);

const loader = new GLTFLoader();
const urlParams = new URLSearchParams(window.location.search);
const urlCorrectionMode = urlParams.get('correctionMode');
const urlFaceMode = urlParams.get('faceMode');
const manifestPath =
  urlParams.get('manifest') ||
  import.meta.env?.VITE_SEQUENCE_MANIFEST_PATH ||
  '/data/sequence-manifest.json';
const initialSequenceId = urlParams.get('sequence');
const autoplayOnReady = urlParams.get('autoplay') === '1';
const isEmbedMode = urlParams.get('embed') === '1';
document.body.classList.toggle('embed-mode', isEmbedMode);
const avatarState = {
  loaded: false,
  waving: false,
  correctionProfile: undefined,
  correctionMode: urlCorrectionMode === 'linear' || urlCorrectionMode === 'rule'
    ? urlCorrectionMode
    : null,
  faceMode: FACE_MODES.includes(urlFaceMode) ? urlFaceMode : DEFAULT_FACE_MODE,
  faceCalibrationCache: new Map(),
  faceCalibrationPromises: new Map(),
  currentFrameName: null,
  playbackAnimationFrame: null,
  playbackFrameIndex: 0,
  playbackFiles: [],
  isSequencePlaying: false,
  currentFrameData: null,
  bones: new Map(),
  bindRotations: new Map(),
  morphMeshes: [],
  supportedMorphNames: new Set(),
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
  sequenceReady: false,
  viewerReadyEmitted: false,
  isKeypointCardVisible: true,
};
const {
  loadFrameManifest,
  loadCompareManifestRegistry,
  selectSequence,
  getActiveSequence,
  getActiveSequenceFiles,
  loadFrameByName,
  preloadAllFrames,
  getCachedFrame,
  buildFrameNameFromNumber,
  resolveFrameNameAndIndex,
} = createSequenceStore({ manifestPath });

const {
  applyBoneQuaternion,
  applyMorphMap,
  rememberBone,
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

function postHostMessage(type, payload = {}) {
  if (window.parent === window) {
    return;
  }

  window.parent.postMessage(
    {
      source: 'sign-avatar-viewer',
      type,
      ...payload,
    },
    '*',
  );
}

function updateKeypointToggleButton() {
  if (!toggleKeypointCardButton) {
    return;
  }

  toggleKeypointCardButton.textContent = avatarState.isKeypointCardVisible
    ? 'Keypoint On'
    : 'Keypoint Off';
}

function toggleKeypointCard() {
  avatarState.isKeypointCardVisible = !avatarState.isKeypointCardVisible;
  document.body.classList.toggle('keypoint-collapsed', !avatarState.isKeypointCardVisible);
  updateKeypointToggleButton();
  onResize();
}

function toggleFaceZoom(targetCanvasId) {
  if (!targetCanvasId) {
    return;
  }

  const targetCanvas = document.getElementById(targetCanvasId);

  if (!targetCanvas) {
    return;
  }

  targetCanvas.classList.toggle('is-hidden');

  expandButtons.forEach((button) => {
    const linkedCanvas = document.getElementById(button.dataset.faceTarget);
    button.textContent = linkedCanvas?.classList.contains('is-hidden') ? 'Face Off' : 'Face On';
  });
}

function applyHeadPose(headPose, smoothing = 1) {
  if (!headPose) {
    return;
  }

  setBoneRotation(
    'Neck',
    new THREE.Euler(headPose.neckPitch ?? 0, headPose.neckYaw ?? 0, headPose.neckRoll ?? 0),
    smoothing,
  );
  setBoneRotation(
    'Head',
    new THREE.Euler(headPose.headPitch ?? 0, headPose.headYaw ?? 0, headPose.headRoll ?? 0),
    smoothing,
  );
}

function getSequenceFaceCalibration(sequence = getActiveSequence()) {
  if (!sequence) {
    return null;
  }

  return avatarState.faceCalibrationCache.get(sequence.key) ?? null;
}

async function buildSequenceFaceCalibration(sequence) {
  const files = Array.isArray(sequence?.files) ? sequence.files : [];

  if (!files.length) {
    return null;
  }

  const frameDataList = await Promise.all(
    files.map((frameName) => loadFrameByName(frameName, sequence)),
  );
  return buildSequenceFaceCalibrationFromFrames(frameDataList);
}

async function ensureSequenceFaceCalibration(sequence) {
  if (!sequence) {
    return null;
  }

  if (avatarState.faceCalibrationCache.has(sequence.key)) {
    return avatarState.faceCalibrationCache.get(sequence.key);
  }

  if (avatarState.faceCalibrationPromises.has(sequence.key)) {
    return avatarState.faceCalibrationPromises.get(sequence.key);
  }

  const calibrationPromise = buildSequenceFaceCalibration(sequence)
    .then((calibration) => {
      if (calibration) {
        avatarState.faceCalibrationCache.set(sequence.key, calibration);
      }

      avatarState.faceCalibrationPromises.delete(sequence.key);
      return calibration;
    })
    .catch((error) => {
      avatarState.faceCalibrationPromises.delete(sequence.key);
      console.error(error);
      return null;
    });

  avatarState.faceCalibrationPromises.set(sequence.key, calibrationPromise);
  return calibrationPromise;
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

  const bindLocalDirection = child.position.clone().normalize();
  const bindParentDirection = bindLocalDirection.clone().applyQuaternion(bindRotation);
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

  const targetQuaternion = offset.multiply(bindRotation.clone());
  applyBoneQuaternion(boneName, targetQuaternion, smoothing);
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

  const targetQuaternion = offset.multiply(bindRotation.clone());
  applyBoneQuaternion(boneName, targetQuaternion, smoothing);
}

function emitViewerReadyIfPossible() {
  if (!avatarState.loaded || !avatarState.sequenceReady || avatarState.viewerReadyEmitted) {
    return;
  }

  const activeSequence = getActiveSequence();
  avatarState.viewerReadyEmitted = true;
  postHostMessage('viewer-ready', {
    sequenceId: activeSequence?.id ?? null,
    frameCount: activeSequence?.files?.length ?? 0,
    fps: activeSequence?.fps ?? 30,
  });
}

function renderCompareLaunchLinks(registry) {
  if (!compareVersionSelectEl || !openCompareVersionButton || !compareLinkSummaryEl || isEmbedMode) {
    return;
  }

  const entries = Array.isArray(registry?.entries) ? registry.entries : [];
  compareVersionSelectEl.innerHTML = '';

  if (!entries.length) {
    compareLinkSummaryEl.textContent = '?�록??보간 비교 버전???�습?�다.';
    compareVersionSelectEl.disabled = true;
    openCompareVersionButton.disabled = true;
    return;
  }

  compareLinkSummaryEl.textContent = `?�재 ${entries.length}개의 보간 버전 �??�나�??�택??비교?????�습?�다.`;
  compareVersionSelectEl.disabled = false;
  openCompareVersionButton.disabled = false;

  entries.forEach((entry) => {
    const option = document.createElement('option');
    option.value = entry.id;
    option.textContent = entry.label ?? entry.id;
    option.dataset.compareUrl = buildCompareViewerUrl(entry);
    option.dataset.description = entry.description ?? '?�본 keypoint?� word 기반 보간 결과�?비교?�니??';
    compareVersionSelectEl.append(option);
  });

  const selectedOption = compareVersionSelectEl.selectedOptions[0];
  if (selectedOption?.dataset.description) {
    compareLinkSummaryEl.textContent = selectedOption.dataset.description;
  }
}

function setupCompareLaunchControls() {
  if (!compareVersionSelectEl || !openCompareVersionButton) {
    return;
  }

  compareVersionSelectEl.addEventListener('change', () => {
    const selectedOption = compareVersionSelectEl.selectedOptions[0];
    if (selectedOption?.dataset.description && compareLinkSummaryEl) {
      compareLinkSummaryEl.textContent = selectedOption.dataset.description;
    }
  });

  openCompareVersionButton.addEventListener('click', () => {
    const selectedOption = compareVersionSelectEl.selectedOptions[0];
    const compareUrl = selectedOption?.dataset.compareUrl;
    if (compareUrl) {
      window.location.href = compareUrl;
    }
  });
}

async function loadSenCorrectionProfile() {
  if (avatarState.correctionProfile !== undefined) {
    return avatarState.correctionProfile || null;
  }

  try {
    const response = await fetch('/data/sen-correction-profile.json');

    if (!response.ok) {
      avatarState.correctionProfile = false;
      return null;
    }

    avatarState.correctionProfile = await response.json();

    if (!urlCorrectionMode) {
      avatarState.correctionMode = avatarState.correctionProfile.defaultMode ?? 'linear';
    }

    return avatarState.correctionProfile;
  } catch {
    avatarState.correctionProfile = false;
    return null;
  }
}

function populateSequenceSelect(sequences) {
  sequenceSelectEl.innerHTML = '';

  sequences.forEach((sequence) => {
    const option = document.createElement('option');
    option.value = sequence.id;
    option.textContent = sequence.label ?? sequence.id;
    sequenceSelectEl.append(option);
  });
}

function setReferenceVideoSource(videoPath) {
  if (!videoPath) {
    referenceVideoEl.removeAttribute('src');
    referenceVideoEl.load();
    return;
  }

  if (referenceVideoEl.getAttribute('src') === videoPath) {
    return;
  }

  referenceVideoEl.setAttribute('src', videoPath);
  referenceVideoEl.load();
}

async function activateSequence(sequenceId) {
  const sequence = await selectSequence(sequenceId);

  stopSequencePlayback();
  avatarState.currentFrameName = null;
  frameNumberInput.value = '';
  frameLabelEl.textContent = `Frame: not selected (${sequence.key})`;
  setReferenceVideoSource(sequence.video);
  sequenceSelectEl.value = sequence.id;
  await ensureSequenceFaceCalibration(sequence);
  postHostMessage('sequence-activated', {
    sequenceId: sequence.id,
    label: sequence.label ?? sequence.id,
    frameCount: sequence.files?.length ?? 0,
    fps: sequence.fps ?? 30,
  });
}

async function initializeSequences() {
  await loadSenCorrectionProfile();
  const manifest = await loadFrameManifest();
  const sequences = manifest.sequences ?? [];

  if (!sequences.length) {
    throw new Error('No sequences found in manifest.');
  }

  populateSequenceSelect(sequences);
  await activateSequence(initialSequenceId ?? sequences[0].id);
  try {
    const compareRegistry = await loadCompareManifestRegistry();
    renderCompareLaunchLinks(compareRegistry);
  } catch (error) {
    console.error(error);
    if (compareLinkSummaryEl && !isEmbedMode) {
      compareLinkSummaryEl.textContent = '보간 비교 버튼??불러?��? 못했?�니??';
    }
  }
  avatarState.sequenceReady = true;
  emitViewerReadyIfPossible();

  if (autoplayOnReady) {
    await handlePlaySequence();
  }
}

async function showFrameIndex(rawFrameIndex, options = {}) {
  const sequence = getActiveSequence();
  const { frameName, frameIndex, frameCount } = resolveFrameNameAndIndex(rawFrameIndex, sequence);
  const frameData = await loadFrameByName(frameName, sequence);
  applyFrameData(frameData, frameName, frameIndex, frameCount, options);
  return { frameName, frameIndex, frameCount };
}

async function showFrameRatio(ratio, options = {}) {
  const sequence = getActiveSequence();
  const files = Array.isArray(sequence?.files) ? sequence.files : [];

  if (!files.length) {
    throw new Error('Selected sequence has no frames.');
  }

  const clampedRatio = THREE.MathUtils.clamp(Number(ratio) || 0, 0, 1);
  const frameIndex = files.length <= 1
    ? 0
    : Math.min(files.length - 1, Math.floor(clampedRatio * (files.length - 1)));

  return showFrameIndex(frameIndex, options);
}

function stopSequencePlayback() {
  if (avatarState.playbackAnimationFrame !== null) {
    window.cancelAnimationFrame(avatarState.playbackAnimationFrame);
    avatarState.playbackAnimationFrame = null;
  }

  avatarState.isSequencePlaying = false;
  avatarState.playbackFiles = [];

  referenceVideoEl.pause();
}

function syncVideoToFrame(frameIndex, frameCount) {
  if (!Number.isFinite(referenceVideoEl.duration) || referenceVideoEl.duration <= 0) {
    return;
  }

  const ratio = frameCount > 1 ? frameIndex / (frameCount - 1) : 0;
  referenceVideoEl.currentTime = ratio * referenceVideoEl.duration;
}

function applyFrameData(frameData, frameName, frameIndex, frameCount, options = {}) {
  if (!avatarState.loaded) {
    return;
  }

  const {
    syncVideo = true,
    preserveCurrentPose = false,
    boneSmoothing = 1,
    morphSmoothing = 1,
  } = options;
  avatarState.currentFrameData = frameData;

  const pose = frameData.people.pose_keypoints_3d;
  const leftHand = frameData.people.hand_left_keypoints_3d;
  const rightHand = frameData.people.hand_right_keypoints_3d;

  if (!preserveCurrentPose) {
    resetPose();
  }
  scene.updateMatrixWorld(true);

  const neck = getKeypoint3D(pose, 1);
  const leftShoulder = getKeypoint3D(pose, 5);
  const leftElbow = getKeypoint3D(pose, 6);
  const leftWrist = getKeypoint3D(pose, 7);
  const rightShoulder = getKeypoint3D(pose, 2);
  const rightElbow = getKeypoint3D(pose, 3);
  const rightWrist = getKeypoint3D(pose, 4);
  const frameNumber = getFrameNumberFromName(frameName);
  const activeSequence = getActiveSequence();
  const correctionOptions = {
    sequence: activeSequence,
    correctionProfile: avatarState.correctionProfile,
    correctionMode: avatarState.correctionMode,
  };
  const correctedLeftArm = computeCorrectedArmPoints(
    frameData,
    'left',
    leftElbow,
    leftWrist,
    correctionOptions,
  );
  const correctedRightArm = computeCorrectedArmPoints(
    frameData,
    'right',
    rightElbow,
    rightWrist,
    correctionOptions,
  );
  const torsoMotion = computeSharedTorsoMotion(pose);
  const faceCalibration = getSequenceFaceCalibration(activeSequence);
  const headFaceResult = computeHeadFaceStrategy(frameData, {
    mode: avatarState.faceMode,
    faceCalibration,
  });
  const torsoSmoothing = preserveCurrentPose ? Math.min(boneSmoothing, 0.08) : boneSmoothing;
  const shoulderSmoothing = preserveCurrentPose ? Math.min(boneSmoothing, 0.16) : boneSmoothing;

  setBoneTowardDirection('Spine1', 'Spine2', torsoMotion.spine1Direction, {
    smoothing: torsoSmoothing,
    bindBlend: torsoMotion.spine1BindBlend,
  });
  scene.updateMatrixWorld(true);

  setBoneTowardDirection('Spine2', 'Neck', torsoMotion.spine2Direction, {
    smoothing: torsoSmoothing,
    bindBlend: torsoMotion.spine2BindBlend,
  });
  scene.updateMatrixWorld(true);

  applyHeadPose(headFaceResult.headPose, torsoSmoothing);
  scene.updateMatrixWorld(true);

  setBoneTowardDirection('LeftShoulder', 'LeftArm', torsoMotion.leftShoulderDirection, {
    smoothing: shoulderSmoothing,
    bindBlend: torsoMotion.shoulderBindBlend,
  });
  setBoneTowardDirection('RightShoulder', 'RightArm', torsoMotion.rightShoulderDirection, {
    smoothing: shoulderSmoothing,
    bindBlend: torsoMotion.shoulderBindBlend,
  });
  scene.updateMatrixWorld(true);

  setBoneTowardDirection('LeftArm', 'LeftForeArm', pointDirection(leftShoulder, correctedLeftArm.elbow), {
    smoothing: boneSmoothing,
  });
  setBoneTowardDirection('RightArm', 'RightForeArm', pointDirection(rightShoulder, correctedRightArm.elbow), {
    smoothing: boneSmoothing,
  });
  scene.updateMatrixWorld(true);

  setBoneTowardDirection('LeftForeArm', 'LeftHand', pointDirection(correctedLeftArm.elbow, correctedLeftArm.wrist), {
    smoothing: boneSmoothing,
  });
  setBoneTowardDirection('RightForeArm', 'RightHand', pointDirection(correctedRightArm.elbow, correctedRightArm.wrist), {
    smoothing: boneSmoothing,
  });
  scene.updateMatrixWorld(true);

  const leftHandBase = getKeypoint3D(leftHand, 0);
  const leftIndexBase = getKeypoint3D(leftHand, 5);
  const leftMiddleBase = getKeypoint3D(leftHand, 9);
  const leftRingBase = getKeypoint3D(leftHand, 13);
  const rightHandBase = getKeypoint3D(rightHand, 0);
  const rightIndexBase = getKeypoint3D(rightHand, 5);
  const rightMiddleBase = getKeypoint3D(rightHand, 9);
  const rightRingBase = getKeypoint3D(rightHand, 13);

  setHandOrientationFromFrame('Left', leftHandBase, leftIndexBase, leftMiddleBase, leftRingBase, { smoothing: boneSmoothing });
  setHandOrientationFromFrame('Right', rightHandBase, rightIndexBase, rightMiddleBase, rightRingBase, { smoothing: boneSmoothing });
  scene.updateMatrixWorld(true);

  applyFingerChainsFromFrame('Left', leftHand, { smoothing: boneSmoothing });
  applyFingerChainsFromFrame('Right', rightHand, { smoothing: boneSmoothing });
  applyMorphMap(headFaceResult.morphs, morphSmoothing);

  avatarState.currentFrameName = frameName;
  frameNumberInput.value = frameNumber === null ? String(frameIndex) : String(frameNumber);
  frameLabelEl.textContent = activeSequence
    ? `Sequence ${activeSequence.id} | Frame: ${frameName}`
    : `Frame: ${frameName}`;
  renderKeypointPreview(frameData);

  if (syncVideo) {
    syncVideoToFrame(frameIndex, frameCount);
  }

}

async function handleApplyRandomFrame() {
  try {
    stopSequencePlayback();
    const sequence = getActiveSequence();
    const files = getActiveSequenceFiles();

    if (!files.length) {
      throw new Error('Selected sequence has no frames.');
    }

    const { frameName, frameIndex } = pickRandomMiddleFrameName(files);
    await showFrameIndex(frameIndex);
  } catch (error) {
    console.error(error);
  }
}

async function handleApplySpecificFrame() {
  try {
    stopSequencePlayback();
    const sequence = getActiveSequence();
    const files = getActiveSequenceFiles();
    const rawValue = Number(frameNumberInput.value);

    if (!Number.isFinite(rawValue) || rawValue < 0) {
      throw new Error('Enter a valid frame number.');
    }

    const frameNumber = Math.floor(rawValue);
    let frameName = buildFrameNameFromNumber(frameNumber, sequence);
    let frameIndex = files.indexOf(frameName);

    if (frameIndex === -1 && frameNumber < files.length) {
      frameIndex = frameNumber;
      frameName = files[frameIndex];
    }

    if (frameIndex === -1) {
      throw new Error(`Frame ${frameNumber} was not found in sequence ${sequence?.id ?? '-'}.`);
    }

    const frameData = await loadFrameByName(frameName, sequence);
    applyFrameData(frameData, frameName, frameIndex, files.length);
  } catch (error) {
    console.error(error);
  }
}

async function handlePlaySequence() {
  try {
    stopSequencePlayback();
    const sequence = getActiveSequence();
    const files = getActiveSequenceFiles();

    if (!files.length) {
      throw new Error('Selected sequence has no frames.');
    }

    await preloadAllFrames(files, sequence);
    avatarState.playbackFrameIndex = 0;
    avatarState.playbackFiles = files;
    avatarState.isSequencePlaying = true;

    referenceVideoEl.currentTime = 0;
    await referenceVideoEl.play().catch(() => {});
    const syncPlaybackFrame = () => {
      if (!avatarState.isSequencePlaying) {
        return;
      }

      const duration = referenceVideoEl.duration;

      if (Number.isFinite(duration) && duration > 0) {
        const ratio = THREE.MathUtils.clamp(referenceVideoEl.currentTime / duration, 0, 0.999999);
        const frameIndex = Math.min(
          files.length - 1,
          Math.max(0, Math.floor(ratio * files.length)),
        );

        if (frameIndex !== avatarState.playbackFrameIndex) {
          avatarState.playbackFrameIndex = frameIndex;
          const frameName = files[frameIndex];
          const frameData = getCachedFrame(frameName, sequence);
          applyFrameData(frameData, frameName, frameIndex, files.length, {
            syncVideo: false,
            preserveCurrentPose: true,
            boneSmoothing: 0.35,
            morphSmoothing: 0.18,
          });
        }
      }

      if (referenceVideoEl.ended || avatarState.playbackFrameIndex >= files.length - 1) {
        const lastIndex = files.length - 1;
        const lastName = files[lastIndex];
        const lastFrame = getCachedFrame(lastName, sequence);
        applyFrameData(lastFrame, lastName, lastIndex, files.length, {
          syncVideo: false,
          preserveCurrentPose: true,
          boneSmoothing: 0.35,
          morphSmoothing: 0.18,
        });
        stopSequencePlayback();
        return;
      }

      avatarState.playbackAnimationFrame = window.requestAnimationFrame(syncPlaybackFrame);
    };

    const firstFrame = getCachedFrame(files[0], sequence);
    applyFrameData(firstFrame, files[0], 0, files.length, { syncVideo: false });
    avatarState.playbackAnimationFrame = window.requestAnimationFrame(syncPlaybackFrame);
  } catch (error) {
    console.error(error);
    stopSequencePlayback();
  }
}

function setupUi() {
  sequenceSelectEl.addEventListener('change', async (event) => {
    try {
      await activateSequence(event.target.value);
    } catch (error) {
      console.error(error);
    }
  });
  applyRandomFrameButton.addEventListener('click', () => handleApplyRandomFrame());
  applySpecificFrameButton.addEventListener('click', () => handleApplySpecificFrame());
  playSequenceButton.addEventListener('click', () => handlePlaySequence());
  stopSequenceButton.addEventListener('click', () => stopSequencePlayback());
  frameNumberInput.addEventListener('keydown', (event) => {
    if (event.key === 'Enter') {
      handleApplySpecificFrame();
    }
  });
  expandButtons.forEach((button) => {
    if (!button.dataset.faceTarget) {
      return;
    }
    button.addEventListener('click', () => toggleFaceZoom(button.dataset.faceTarget));
    button.textContent = 'Face On';
  });
  if (toggleKeypointCardButton) {
    toggleKeypointCardButton.addEventListener('click', () => toggleKeypointCard());
    updateKeypointToggleButton();
  }
}

function setupExternalControls() {
  window.addEventListener('message', async (event) => {
    const message = event.data;

    if (!message || message.source !== 'sign-avatar-compare') {
      return;
    }

    try {
      switch (message.command) {
        case 'activate-sequence':
          if (typeof message.sequenceId === 'string') {
            await activateSequence(message.sequenceId);
          }
          break;
        case 'show-frame-index':
          await showFrameIndex(message.frameIndex ?? 0, {
            syncVideo: false,
            preserveCurrentPose: true,
            boneSmoothing: 0.35,
            morphSmoothing: 0.18,
          });
          break;
        case 'show-frame-ratio':
          await showFrameRatio(message.ratio ?? 0, {
            syncVideo: false,
            preserveCurrentPose: true,
            boneSmoothing: 0.35,
            morphSmoothing: 0.18,
          });
          break;
        case 'stop':
          stopSequencePlayback();
          break;
        case 'play-local':
          await handlePlaySequence();
          break;
        default:
          break;
      }
    } catch (error) {
      console.error(error);
    }
  });
}

referenceVideoEl.addEventListener('loadedmetadata', () => {
  configureKeypointCanvas();
});

loader.load(
  '/models/model.glb',
  (gltf) => {
    const avatar = gltf.scene;
    avatar.position.set(0, 0, 0);
    scene.add(avatar);

    const boneNames = [];
    const morphTargetNames = new Set();

    avatar.traverse((child) => {
      if (child.isBone) {
        boneNames.push(child.name);
        rememberBone(child);
      }

      if (child.isMesh && child.morphTargetDictionary) {
        avatarState.morphMeshes.push(child);
        Object.keys(child.morphTargetDictionary).forEach((name) => morphTargetNames.add(name));
      }

      if (child.isMesh) {
        child.castShadow = true;
        child.frustumCulled = false;
      }
    });

    const avatarBox = new THREE.Box3().setFromObject(avatar);
    const center = avatarBox.getCenter(new THREE.Vector3());
    avatar.position.sub(center);
    avatar.position.y = 0;
    avatarState.supportedMorphNames = morphTargetNames;
    avatarState.loaded = true;
    emitViewerReadyIfPossible();

  },
  undefined,
  (error) => {
    console.error(error);
  },
);

setupUi();
setupCompareLaunchControls();
setupExternalControls();
initializeSequences().catch((error) => {
  console.error(error);
});

function onResize() {
  const width = container.clientWidth;
  const height = container.clientHeight;

  camera.aspect = width / height;
  camera.updateProjectionMatrix();
  renderer.setSize(width, height);
}

window.addEventListener('resize', onResize);

const clock = new THREE.Clock();

function animate() {
  const elapsed = clock.getElapsedTime();
  controls.update();
  renderReferenceFaceZoom(avatarState.currentFrameData);

  keyLight.position.x = Math.cos(elapsed * 0.2) * 3;
  keyLight.position.z = Math.sin(elapsed * 0.2) * 3;

  if (avatarState.waving) {
    const wave = Math.sin(elapsed * 4) * 0.35;
    setBoneRotation('RightHand', new THREE.Euler(0, 0.2 + wave, 0));
  }

  renderer.render(scene, camera);
  requestAnimationFrame(animate);
}

animate();
