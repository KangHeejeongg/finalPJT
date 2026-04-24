import './style.css';
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import {
  computeArmCorrectionFeaturesFromFrame,
  evaluateCorrectionProfile,
} from './lib/sen-correction.js';
import {
  DEFAULT_FACE_MODE,
  FACE_MODES,
  buildTorsoBasisFromPose3D,
  buildSequenceFaceCalibrationFromFrames,
  computeHeadFaceStrategy,
} from './lib/head-face-strategies.js';

const container = document.querySelector('#viewer-canvas');
const frameLabelEl = document.querySelector('#frame-label');
const referenceVideoEl = document.querySelector('#reference-video');
const keypointCanvas = document.querySelector('#keypoint-canvas');
const keypointContext = keypointCanvas.getContext('2d');
const referenceFaceCanvas = document.querySelector('#reference-face-canvas');
const referenceFaceContext = referenceFaceCanvas.getContext('2d');
const keypointFaceCanvas = document.querySelector('#keypoint-face-canvas');
const keypointFaceContext = keypointFaceCanvas.getContext('2d');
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
const manifestPath = urlParams.get('manifest') || '/data/sequence-manifest.json';
const initialSequenceId = urlParams.get('sequence');
const autoplayOnReady = urlParams.get('autoplay') === '1';
const isEmbedMode = urlParams.get('embed') === '1';
document.body.classList.toggle('embed-mode', isEmbedMode);
const avatarState = {
  loaded: false,
  waving: false,
  sequenceManifest: null,
  compareManifestRegistry: null,
  correctionProfile: undefined,
  correctionMode: urlCorrectionMode === 'linear' || urlCorrectionMode === 'rule'
    ? urlCorrectionMode
    : null,
  faceMode: FACE_MODES.includes(urlFaceMode) ? urlFaceMode : DEFAULT_FACE_MODE,
  activeSequenceId: null,
  frameCache: new Map(),
  faceCalibrationCache: new Map(),
  faceCalibrationPromises: new Map(),
  currentFrameName: null,
  playbackTimer: null,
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

function configureFaceCanvas(canvas) {
  const size = 320;
  canvas.width = size;
  canvas.height = size;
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

function rememberBone(bone) {
  avatarState.bones.set(bone.name, bone);
  avatarState.bindRotations.set(bone.name, bone.quaternion.clone());
}

function applyBoneQuaternion(name, targetQuaternion, smoothing = 1) {
  const bone = avatarState.bones.get(name);

  if (!bone) {
    return;
  }

  if (smoothing < 1) {
    bone.quaternion.slerp(targetQuaternion, smoothing);
    return;
  }

  bone.quaternion.copy(targetQuaternion);
}

function setBoneRotation(name, rotation, smoothing = 1) {
  const bindRotation = avatarState.bindRotations.get(name);

  if (!bindRotation) {
    return;
  }

  const offset = new THREE.Quaternion().setFromEuler(rotation);
  const targetQuaternion = bindRotation.clone().multiply(offset);
  applyBoneQuaternion(name, targetQuaternion, smoothing);
}

function setFingerCurl(prefix, curl) {
  const bend = -curl;
  const thumbSpread = curl * 0.35;
  const thumbBend = -curl * 0.75;

  setBoneRotation(`${prefix}Thumb1`, new THREE.Euler(0, thumbSpread, thumbBend));
  setBoneRotation(`${prefix}Thumb2`, new THREE.Euler(0, 0, thumbBend));
  setBoneRotation(`${prefix}Thumb3`, new THREE.Euler(0, 0, thumbBend));

  ['Index', 'Middle', 'Ring', 'Pinky'].forEach((finger) => {
    setBoneRotation(`${prefix}${finger}1`, new THREE.Euler(0, 0, bend));
    setBoneRotation(`${prefix}${finger}2`, new THREE.Euler(0, 0, bend));
    setBoneRotation(`${prefix}${finger}3`, new THREE.Euler(0, 0, bend));
  });
}

function resetPose() {
  avatarState.waving = false;

  avatarState.bindRotations.forEach((quaternion, name) => {
    const bone = avatarState.bones.get(name);

    if (bone) {
      bone.quaternion.copy(quaternion);
    }
  });

  Object.keys(avatarState.morphValues).forEach((name) => {
    setMorphValue(name, 0);
  });
}

function setMorphValue(name, value, smoothing = 1) {
  const currentValue = avatarState.morphValues[name] ?? 0;
  const nextValue = smoothing < 1
    ? THREE.MathUtils.lerp(currentValue, value, smoothing)
    : value;

  avatarState.morphValues[name] = nextValue;

  avatarState.morphMeshes.forEach((mesh) => {
    const targetIndex = mesh.morphTargetDictionary?.[name];

    if (targetIndex === undefined) {
      return;
    }

    mesh.morphTargetInfluences[targetIndex] = nextValue;
  });
}

function applyMorphMap(morphs, smoothing = 1) {
  if (!morphs) {
    return;
  }

  Object.entries(morphs).forEach(([name, value]) => {
    if (avatarState.supportedMorphNames.size && !avatarState.supportedMorphNames.has(name)) {
      return;
    }

    setMorphValue(name, value, smoothing);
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

function configureKeypointCanvas() {
  const width = referenceVideoEl.videoWidth || 1920;
  const height = referenceVideoEl.videoHeight || 1080;
  keypointCanvas.width = width;
  keypointCanvas.height = height;
}

function parse2DKeypoints(flatArray) {
  const points = [];

  for (let i = 0; i < flatArray.length; i += 3) {
    points.push({
      x: flatArray[i],
      y: flatArray[i + 1],
      confidence: flatArray[i + 2],
    });
  }

  return points;
}

function drawConnections(points, connections, color, lineWidth = 5) {
  keypointContext.strokeStyle = color;
  keypointContext.lineWidth = lineWidth;
  keypointContext.lineCap = 'round';
  keypointContext.lineJoin = 'round';

  connections.forEach(([from, to]) => {
    const a = points[from];
    const b = points[to];

    if (!a || !b || a.confidence <= 0 || b.confidence <= 0) {
      return;
    }

    keypointContext.beginPath();
    keypointContext.moveTo(a.x, a.y);
    keypointContext.lineTo(b.x, b.y);
    keypointContext.stroke();
  });
}

function drawPoints(points, color, radius = 5) {
  keypointContext.fillStyle = color;

  points.forEach((point) => {
    if (!point || point.confidence <= 0) {
      return;
    }

    keypointContext.beginPath();
    keypointContext.arc(point.x, point.y, radius, 0, Math.PI * 2);
    keypointContext.fill();
  });
}

function renderKeypointPreview(frameData) {
  configureKeypointCanvas();
  configureFaceCanvas(keypointFaceCanvas);

  keypointContext.clearRect(0, 0, keypointCanvas.width, keypointCanvas.height);
  keypointContext.fillStyle = '#020617';
  keypointContext.fillRect(0, 0, keypointCanvas.width, keypointCanvas.height);

  const pose2d = parse2DKeypoints(frameData.people.pose_keypoints_2d);
  const leftHand2d = parse2DKeypoints(frameData.people.hand_left_keypoints_2d);
  const rightHand2d = parse2DKeypoints(frameData.people.hand_right_keypoints_2d);
  const face2d = parse2DKeypoints(frameData.people.face_keypoints_2d);

  const poseConnections = [
    [0, 1], [1, 2], [2, 3], [3, 4],
    [1, 5], [5, 6], [6, 7], [1, 8],
    [8, 9], [9, 10], [10, 11],
    [8, 12], [12, 13], [13, 14],
  ];
  const handConnections = [
    [0, 1], [1, 2], [2, 3], [3, 4],
    [0, 5], [5, 6], [6, 7], [7, 8],
    [0, 9], [9, 10], [10, 11], [11, 12],
    [0, 13], [13, 14], [14, 15], [15, 16],
    [0, 17], [17, 18], [18, 19], [19, 20],
  ];

  drawConnections(pose2d, poseConnections, '#38bdf8', 6);
  drawConnections(leftHand2d, handConnections, '#f97316', 4);
  drawConnections(rightHand2d, handConnections, '#22c55e', 4);
  drawPoints(face2d, 'rgba(226, 232, 240, 0.65)', 2);
  drawPoints(pose2d, '#e2e8f0', 5);
  drawPoints(leftHand2d, '#fdba74', 4);
  drawPoints(rightHand2d, '#86efac', 4);
  renderFaceZoomFromFacePoints(face2d, keypointCanvas, keypointFaceCanvas, keypointFaceContext);
}

function getKeypoint3D(flatArray, index) {
  const base = index * 4;

  return new THREE.Vector3(
    flatArray[base],
    flatArray[base + 1],
    flatArray[base + 2],
  );
}

function getKeypoint2D(flatArray, index) {
  const base = index * 3;

  return {
    x: flatArray[base],
    y: flatArray[base + 1],
    confidence: flatArray[base + 2],
  };
}

function getFaceBounds(facePoints, sourceWidth, sourceHeight) {
  const validPoints = facePoints.filter((point) => point && point.confidence > 0);

  if (!validPoints.length) {
    return null;
  }

  const xs = validPoints.map((point) => point.x);
  const ys = validPoints.map((point) => point.y);
  const minX = Math.min(...xs);
  const maxX = Math.max(...xs);
  const minY = Math.min(...ys);
  const maxY = Math.max(...ys);
  const centerX = (minX + maxX) * 0.5;
  const centerY = (minY + maxY) * 0.5;
  const size = Math.max(maxX - minX, maxY - minY) * 1.8;

  if (!Number.isFinite(size) || size <= 0) {
    return null;
  }

  const clampedSize = Math.min(size, sourceWidth, sourceHeight);
  const x = THREE.MathUtils.clamp(centerX - clampedSize * 0.5, 0, Math.max(0, sourceWidth - clampedSize));
  const y = THREE.MathUtils.clamp(centerY - clampedSize * 0.5, 0, Math.max(0, sourceHeight - clampedSize));

  return { x, y, size: clampedSize };
}

function renderFaceZoomFromFacePoints(facePoints, sourceCanvas, zoomCanvas, zoomContext) {
  configureFaceCanvas(zoomCanvas);
  zoomContext.clearRect(0, 0, zoomCanvas.width, zoomCanvas.height);
  zoomContext.fillStyle = '#020617';
  zoomContext.fillRect(0, 0, zoomCanvas.width, zoomCanvas.height);

  const bounds = getFaceBounds(facePoints, sourceCanvas.width, sourceCanvas.height);

  if (!bounds) {
    return;
  }

  zoomContext.drawImage(
    sourceCanvas,
    bounds.x,
    bounds.y,
    bounds.size,
    bounds.size,
    0,
    0,
    zoomCanvas.width,
    zoomCanvas.height,
  );
}

function renderReferenceFaceZoom() {
  configureFaceCanvas(referenceFaceCanvas);
  referenceFaceContext.clearRect(0, 0, referenceFaceCanvas.width, referenceFaceCanvas.height);
  referenceFaceContext.fillStyle = '#020617';
  referenceFaceContext.fillRect(0, 0, referenceFaceCanvas.width, referenceFaceCanvas.height);

  if (!avatarState.currentFrameData || referenceVideoEl.readyState < 2) {
    return;
  }

  const facePoints = parse2DKeypoints(avatarState.currentFrameData.people.face_keypoints_2d);
  const bounds = getFaceBounds(facePoints, referenceVideoEl.videoWidth, referenceVideoEl.videoHeight);

  if (!bounds) {
    return;
  }

  referenceFaceContext.drawImage(
    referenceVideoEl,
    bounds.x,
    bounds.y,
    bounds.size,
    bounds.size,
    0,
    0,
    referenceFaceCanvas.width,
    referenceFaceCanvas.height,
  );
}

function distance2D(a, b) {
  return Math.hypot(a.x - b.x, a.y - b.y);
}

function remapClamped(value, min, max) {
  if (max <= min) {
    return 0;
  }

  return THREE.MathUtils.clamp((value - min) / (max - min), 0, 1);
}

function softenMouthValue(value, deadzone = 0.12, exponent = 1.6, scale = 1) {
  if (value <= deadzone) {
    return 0;
  }

  const normalized = (value - deadzone) / (1 - deadzone);
  return Math.min(1, Math.pow(normalized, exponent) * scale);
}

function computeEyeAspect(face2d, indices) {
  const p1 = getKeypoint2D(face2d, indices[0]);
  const p2 = getKeypoint2D(face2d, indices[1]);
  const p3 = getKeypoint2D(face2d, indices[2]);
  const p4 = getKeypoint2D(face2d, indices[3]);
  const p5 = getKeypoint2D(face2d, indices[4]);
  const p6 = getKeypoint2D(face2d, indices[5]);

  const horizontal = distance2D(p1, p4);
  const vertical = (distance2D(p2, p6) + distance2D(p3, p5)) * 0.5;
  return horizontal > 1e-6 ? vertical / horizontal : 0;
}

function computeBrowInnerRatio(face2d, faceScale) {
  const rightInnerBrow = getKeypoint2D(face2d, 21);
  const leftInnerBrow = getKeypoint2D(face2d, 22);
  const rightEyeInnerCorner = getKeypoint2D(face2d, 39);
  const leftEyeInnerCorner = getKeypoint2D(face2d, 42);

  return (
    (rightEyeInnerCorner.y - rightInnerBrow.y) +
    (leftEyeInnerCorner.y - leftInnerBrow.y)
  ) / (2 * faceScale);
}

function getQuantile(values, quantile) {
  if (!values.length) {
    return 0;
  }

  const sorted = [...values].sort((a, b) => a - b);
  const index = Math.min(
    sorted.length - 1,
    Math.max(0, Math.floor((sorted.length - 1) * quantile)),
  );
  return sorted[index];
}

function createEyeCalibration(aspects) {
  const fullClose = getQuantile(aspects, 0.02);
  const blinkStart = Math.max(getQuantile(aspects, 0.35), fullClose + 0.045);

  return {
    fullClose,
    blinkStart,
  };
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

function computeEyeBlink(face2d, indices, calibration = null) {
  const aspect = computeEyeAspect(face2d, indices);

  if (calibration) {
    const blink = 1 - remapClamped(aspect, calibration.fullClose, calibration.blinkStart);

    if (blink <= 0.04) {
      return 0;
    }

    return Math.min(1, Math.pow(blink, 1.85) * 0.8);
  }

  return 1 - remapClamped(aspect, 0.16, 0.3);
}

function applyFaceBlendshapesFromFrame(frameData, options = {}) {
  const morphSmoothing = options.morphSmoothing ?? 1;
  const face2d = frameData.people.face_keypoints_2d;
  const face3d = frameData.people.face_keypoints_3d;
  const faceScale = Math.max(
    distance2D(getKeypoint2D(face2d, 36), getKeypoint2D(face2d, 45)),
    1e-6,
  );
  const faceCalibration = options.faceCalibration ?? getSequenceFaceCalibration();
  const leftEyeCalibration = faceCalibration?.leftEye ?? null;
  const rightEyeCalibration = faceCalibration?.rightEye ?? null;
  const browCalibration = faceCalibration?.brow ?? null;

  const mouthUpperInner = getKeypoint2D(face2d, 62);
  const mouthLowerInner = getKeypoint2D(face2d, 66);
  const mouthLeft = getKeypoint2D(face2d, 48);
  const mouthRight = getKeypoint2D(face2d, 54);
  const mouthUpper = getKeypoint2D(face2d, 51);
  const mouthLower = getKeypoint2D(face2d, 57);

  const mouthInnerRatio = distance2D(mouthUpperInner, mouthLowerInner) / faceScale;
  const mouthWidthRatio = distance2D(mouthLeft, mouthRight) / faceScale;
  const mouthOuterRatio = distance2D(mouthUpper, mouthLower) / faceScale;
  const mouthOpenAspect = distance2D(mouthUpperInner, mouthLowerInner) / Math.max(distance2D(mouthLeft, mouthRight), 1e-6);
  const browInnerRatio = computeBrowInnerRatio(face2d, faceScale);

  const mouthLeft3d = getKeypoint3D(face3d, 48);
  const mouthRight3d = getKeypoint3D(face3d, 54);
  const mouthUpper3d = getKeypoint3D(face3d, 51);
  const mouthLower3d = getKeypoint3D(face3d, 57);
  const mouthUpperInner3d = getKeypoint3D(face3d, 62);
  const mouthLowerInner3d = getKeypoint3D(face3d, 66);
  const cornerDepth = (mouthLeft3d.z + mouthRight3d.z) * 0.5;
  const lipCenterDepth = (
    mouthUpper3d.z +
    mouthLower3d.z +
    mouthUpperInner3d.z +
    mouthLowerInner3d.z
  ) * 0.25;
  const mouthProtrusion = cornerDepth - lipCenterDepth;

  const innerOpenSignal = remapClamped(mouthInnerRatio, 0.012, 0.09);
  const aspectOpenSignal = remapClamped(mouthOpenAspect, 0.02, 0.16);
  const outerOpenSignal = remapClamped(mouthOuterRatio, 0.19, 0.32);
  const mouthClosedness = remapClamped(0.018 - mouthInnerRatio, 0, 0.018);
  const openSignal = (
    innerOpenSignal * 0.5 +
    aspectOpenSignal * 0.2 +
    outerOpenSignal * 0.3
  );
  const widthNarrowSignal = remapClamped(0.575 - mouthWidthRatio, 0.0, 0.055);
  const protrusionSignal = remapClamped(mouthProtrusion, 0.012, 0.028);
  const funnelSignal = remapClamped(mouthOuterRatio, 0.17, 0.24);
  const puckerSignal = (
    widthNarrowSignal * 0.5 +
    protrusionSignal * 0.35 +
    funnelSignal * 0.15
  ) * (1 - openSignal * 0.85);

  let mouthState = 'closed';

  if (openSignal >= 0.52 || (openSignal >= 0.36 && openSignal >= puckerSignal * 1.15)) {
    mouthState = 'open';
  } else if (puckerSignal >= 0.42 && openSignal < 0.28) {
    mouthState = 'pucker';
  } else if (openSignal >= 0.22) {
    mouthState = 'mixed';
  }

  let mouthOpenRaw = 0;
  let jawOpenRaw = 0;
  let mouthPuckerRaw = 0;
  let mouthFunnelRaw = 0;
  let mouthCloseRaw = 0;
  let mouthPressRaw = 0;

  if (mouthState === 'closed') {
    mouthCloseRaw = mouthClosedness * 0.55;
    mouthPressRaw = mouthClosedness * 0.05;
  } else if (mouthState === 'open') {
    mouthOpenRaw = openSignal * 0.95 + outerOpenSignal * 0.1;
    jawOpenRaw = openSignal * 0.78 + innerOpenSignal * 0.08;
    mouthFunnelRaw = funnelSignal * 0.06;
  } else if (mouthState === 'pucker') {
    mouthPuckerRaw = puckerSignal * 0.55;
    mouthFunnelRaw = funnelSignal * 0.28;
    mouthCloseRaw = mouthClosedness * 0.28 + puckerSignal * 0.12;
    mouthPressRaw = puckerSignal * 0.16;
  } else if (mouthState === 'mixed') {
    mouthOpenRaw = openSignal * 0.72;
    jawOpenRaw = openSignal * 0.52;
    mouthPuckerRaw = puckerSignal * 0.18;
    mouthFunnelRaw = funnelSignal * 0.12;
    mouthCloseRaw = mouthClosedness * 0.15;
    mouthPressRaw = puckerSignal * 0.05;
  }

  const mouthRollUpper = 0;
  const mouthRollLower = 0;
  const mouthOpen = softenMouthValue(mouthOpenRaw, 0.08, 1.35, 0.525);
  const jawOpen = softenMouthValue(jawOpenRaw, 0.08, 1.4, 0.45);
  const mouthPucker = softenMouthValue(mouthPuckerRaw, 0.16, 1.7, 0.4);
  const mouthFunnel = softenMouthValue(mouthFunnelRaw, 0.14, 1.65, 0.32);
  const mouthCloseFinal = softenMouthValue(mouthCloseRaw, 0.12, 1.4, 0.55);
  const mouthPressFinal = softenMouthValue(mouthPressRaw, 0.12, 1.45, 0.18);
  const eyeBlinkRight = computeEyeBlink(face2d, [36, 37, 38, 39, 40, 41], rightEyeCalibration);
  const eyeBlinkLeft = computeEyeBlink(face2d, [42, 43, 44, 45, 46, 47], leftEyeCalibration);
  const browInnerUp = browCalibration
    ? Math.pow(
      remapClamped(browInnerRatio, browCalibration.neutral, browCalibration.raised),
      1.35,
    ) * 0.85
    : remapClamped(browInnerRatio, 0.24, 0.32);

  setMorphValue('mouthOpen', mouthOpen, morphSmoothing);
  setMorphValue('jawOpen', jawOpen, morphSmoothing);
  setMorphValue('mouthPucker', mouthPucker, morphSmoothing);
  setMorphValue('mouthFunnel', mouthFunnel, morphSmoothing);
  setMorphValue('mouthClose', mouthCloseFinal, morphSmoothing);
  setMorphValue('mouthPressLeft', mouthPressFinal, morphSmoothing);
  setMorphValue('mouthPressRight', mouthPressFinal, morphSmoothing);
  setMorphValue('mouthRollUpper', mouthRollUpper, morphSmoothing);
  setMorphValue('mouthRollLower', mouthRollLower, morphSmoothing);
  setMorphValue('eyeBlinkLeft', eyeBlinkLeft, morphSmoothing);
  setMorphValue('eyeBlinkRight', eyeBlinkRight, morphSmoothing);
  setMorphValue('browInnerUp', browInnerUp, morphSmoothing);
  return {
    mouthState,
    openSignal,
    puckerSignal,
    mouthProtrusion,
    mouthInnerRatio,
    mouthWidthRatio,
    mouthOuterRatio,
    mouthOpen,
    jawOpen,
    mouthPucker,
    mouthFunnel,
    mouthClose: mouthCloseFinal,
    eyeBlinkLeft,
    eyeBlinkRight,
    browInnerUp,
  };
}

function datasetToWorld(vector) {
  return new THREE.Vector3(vector.x, -vector.y, -vector.z);
}

function pointDirection(from, to) {
  return datasetToWorld(to.clone().sub(from)).normalize();
}

function midpoint3D(a, b) {
  return a.clone().add(b).multiplyScalar(0.5);
}

function projectOnPlane(vector, planeNormal) {
  return vector.clone().sub(
    planeNormal.clone().multiplyScalar(vector.dot(planeNormal)),
  );
}

function blendDirections(primary, secondary, secondaryWeight = 0.5) {
  return primary
    .clone()
    .multiplyScalar(Math.max(0, 1 - secondaryWeight))
    .add(secondary.clone().multiplyScalar(secondaryWeight))
    .normalize();
}

function flattenForward(direction, fallback = new THREE.Vector3(0, 1, 0)) {
  const flattened = new THREE.Vector3(direction.x, direction.y, 0);

  if (flattened.lengthSq() < 1e-8) {
    return fallback.clone().normalize();
  }

  return flattened.normalize();
}

function dampVertical(direction, factor = 0.5, fallback = new THREE.Vector3(1, 0, 0)) {
  const damped = new THREE.Vector3(direction.x, direction.y * factor, direction.z);

  if (damped.lengthSq() < 1e-8) {
    return fallback.clone().normalize();
  }

  return damped.normalize();
}

function lowerBaseline(direction, amount = 0.12, fallback = new THREE.Vector3(1, 0, 0)) {
  const adjusted = new THREE.Vector3(direction.x, direction.y - amount, direction.z);

  if (adjusted.lengthSq() < 1e-8) {
    return fallback.clone().normalize();
  }

  return adjusted.normalize();
}

function computeSharedTorsoMotion(pose3d) {
  const torsoBasis = buildTorsoBasisFromPose3D(pose3d);
  const neck = getKeypoint3D(pose3d, 1);
  const leftShoulder = getKeypoint3D(pose3d, 5);
  const rightShoulder = getKeypoint3D(pose3d, 2);
  const worldUp = new THREE.Vector3(0, 1, 0);
  const rawSpineDirection = torsoBasis.up.clone().normalize();
  const spineHorizontalTilt = new THREE.Vector3(rawSpineDirection.x, 0, rawSpineDirection.z);
  const sideTiltComponent = spineHorizontalTilt.dot(torsoBasis.side);
  const forwardTiltComponent = spineHorizontalTilt.dot(torsoBasis.forward);
  const controlledHorizontalTilt = torsoBasis.side
    .clone()
    .multiplyScalar(sideTiltComponent * 1.05)
    .add(torsoBasis.forward.clone().multiplyScalar(forwardTiltComponent * 0.18));
  const spineDirection = worldUp
    .clone()
    .add(controlledHorizontalTilt)
    .normalize();
  const torsoTiltAmount = Math.hypot(torsoBasis.up.x, torsoBasis.up.z);
  const tiltStrength = remapClamped(torsoTiltAmount, 0.001, 0.02);
  const spine1Direction = worldUp
    .clone()
    .add(controlledHorizontalTilt.clone().multiplyScalar(THREE.MathUtils.lerp(0.72, 1.14, tiltStrength)))
    .normalize();
  const spine2Direction = worldUp
    .clone()
    .add(controlledHorizontalTilt.clone().multiplyScalar(THREE.MathUtils.lerp(0.92, 1.44, tiltStrength)))
    .normalize();
  const spine1BindBlend = THREE.MathUtils.lerp(0.68, 0.08, tiltStrength);
  const spine2BindBlend = THREE.MathUtils.lerp(0.42, 0.0, tiltStrength);
  const leftShoulderRawDirection = pointDirection(neck, leftShoulder);
  const rightShoulderRawDirection = pointDirection(neck, rightShoulder);
  const leftShoulderBaseDirection = torsoBasis.side
    .clone()
    .multiplyScalar(-1)
    .add(controlledHorizontalTilt.clone().multiplyScalar(0.12))
    .normalize();
  const rightShoulderBaseDirection = torsoBasis.side
    .clone()
    .add(controlledHorizontalTilt.clone().multiplyScalar(0.12))
    .normalize();
  const shoulderTargetWeight = THREE.MathUtils.lerp(0.82, 1.0, tiltStrength);
  const shoulderBindBlend = THREE.MathUtils.lerp(0.52, 0.0, tiltStrength);

  return {
    torsoBasis,
    spineDirection,
    rawSpineDirection,
    controlledHorizontalTilt,
    spine1Direction,
    spine2Direction,
    torsoTiltAmount,
    tiltStrength,
    spine1BindBlend,
    spine2BindBlend,
    leftShoulderDirection: blendDirections(
      leftShoulderBaseDirection,
      leftShoulderRawDirection,
      shoulderTargetWeight,
    ),
    rightShoulderDirection: blendDirections(
      rightShoulderBaseDirection,
      rightShoulderRawDirection,
      shoulderTargetWeight,
    ),
    shoulderBindBlend,
  };
}

function getLocalChildDirection(parentBoneName, childBoneName) {
  const parentBone = avatarState.bones.get(parentBoneName);
  const childBone = avatarState.bones.get(childBoneName);

  if (!parentBone || !childBone) {
    return null;
  }

  return childBone.position.clone().normalize();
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
    ? blendDirections(targetParentDirection, bindParentDirection, bindBlend)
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

function createBasis(forward, sideHint) {
  const zAxis = forward.clone().normalize();
  const xAxis = sideHint.clone().normalize();
  const yAxis = new THREE.Vector3().crossVectors(zAxis, xAxis).normalize();

  xAxis.crossVectors(yAxis, zAxis).normalize();

  const basis = new THREE.Matrix4().makeBasis(xAxis, yAxis, zAxis);
  return new THREE.Quaternion().setFromRotationMatrix(basis);
}

function setHandOrientationFromFrame(sidePrefix, wristPoint, indexBasePoint, middleBasePoint, ringBasePoint, options = {}) {
  const smoothing = options.smoothing ?? 1;
  const boneName = `${sidePrefix}Hand`;
  const bindRotation = avatarState.bindRotations.get(boneName);
  const bone = avatarState.bones.get(boneName);

  if (!bone || !bindRotation) {
    return;
  }

  const bindForward = getLocalChildDirection(boneName, `${sidePrefix}HandMiddle1`);
  const bindIndex = avatarState.bones.get(`${sidePrefix}HandIndex1`)?.position.clone();
  const bindRing = avatarState.bones.get(`${sidePrefix}HandRing1`)?.position.clone();

  if (!bindForward || !bindIndex || !bindRing) {
    return;
  }

  const bindSide = bindRing.sub(bindIndex).normalize();
  const bindFrame = createBasis(bindForward, bindSide);

  const targetForward = pointDirection(wristPoint, middleBasePoint);
  const targetSide = datasetToWorld(ringBasePoint.clone().sub(indexBasePoint)).normalize();
  const targetFrame = createBasis(targetForward, targetSide);

  const parentWorldQuaternion = bone.parent.getWorldQuaternion(new THREE.Quaternion());
  const targetParentFrame = parentWorldQuaternion.invert().multiply(targetFrame);
  const offset = targetParentFrame.multiply(bindFrame.invert());

  const targetQuaternion = offset.multiply(bindRotation.clone());
  applyBoneQuaternion(boneName, targetQuaternion, smoothing);
}

function applyFingerChainFromFrame(sidePrefix, fingerName, handPoints, indices, options = {}) {
  const smoothing = options.smoothing ?? 1;
  const bone1 = `${sidePrefix}Hand${fingerName}1`;
  const bone2 = `${sidePrefix}Hand${fingerName}2`;
  const bone3 = `${sidePrefix}Hand${fingerName}3`;

  const p0 = getKeypoint3D(handPoints, indices[0]);
  const p1 = getKeypoint3D(handPoints, indices[1]);
  const p2 = getKeypoint3D(handPoints, indices[2]);
  const p3 = getKeypoint3D(handPoints, indices[3]);

  setBoneTowardDirection(bone1, bone2, pointDirection(p0, p1), { smoothing });
  scene.updateMatrixWorld(true);

  setBoneTowardDirection(bone2, bone3, pointDirection(p1, p2), { smoothing });
  scene.updateMatrixWorld(true);

  const terminalBone = avatarState.bones.get(bone3);

  if (terminalBone) {
    setBoneTowardDirectionFromParentSpace(
      bone3,
      terminalBone.position.clone().normalize(),
      pointDirection(p2, p3),
      { smoothing },
    );
  }
}

function applyFingerChainsFromFrame(sidePrefix, handPoints, options = {}) {
  applyFingerChainFromFrame(sidePrefix, 'Thumb', handPoints, [1, 2, 3, 4], options);
  applyFingerChainFromFrame(sidePrefix, 'Index', handPoints, [5, 6, 7, 8], options);
  applyFingerChainFromFrame(sidePrefix, 'Middle', handPoints, [9, 10, 11, 12], options);
  applyFingerChainFromFrame(sidePrefix, 'Ring', handPoints, [13, 14, 15, 16], options);
  applyFingerChainFromFrame(sidePrefix, 'Pinky', handPoints, [17, 18, 19, 20], options);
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

async function loadFrameManifest() {
  if (avatarState.sequenceManifest) {
    return avatarState.sequenceManifest;
  }

  const response = await fetch(manifestPath);

  if (!response.ok) {
    throw new Error(`Failed to load sequence manifest: ${response.status}`);
  }

  avatarState.sequenceManifest = await response.json();
  return avatarState.sequenceManifest;
}

async function loadCompareManifestRegistry() {
  if (avatarState.compareManifestRegistry) {
    return avatarState.compareManifestRegistry;
  }

  const response = await fetch('/data/interpolation-compare-registry.json');

  if (!response.ok) {
    throw new Error(`Failed to load compare registry: ${response.status}`);
  }

  avatarState.compareManifestRegistry = await response.json();
  return avatarState.compareManifestRegistry;
}

function buildCompareViewerUrl(entry) {
  const params = new URLSearchParams({
    manifest: entry.manifest,
  });

  if (entry.defaultPairId) {
    params.set('pair', entry.defaultPairId);
  }

  return `/compare.html?${params.toString()}`;
}

function renderCompareLaunchLinks(registry) {
  if (!compareVersionSelectEl || !openCompareVersionButton || !compareLinkSummaryEl || isEmbedMode) {
    return;
  }

  const entries = Array.isArray(registry?.entries) ? registry.entries : [];
  compareVersionSelectEl.innerHTML = '';

  if (!entries.length) {
    compareLinkSummaryEl.textContent = '등록된 보간 비교 버전이 없습니다.';
    compareVersionSelectEl.disabled = true;
    openCompareVersionButton.disabled = true;
    return;
  }

  compareLinkSummaryEl.textContent = `현재 ${entries.length}개의 보간 버전 중 하나를 선택해 비교할 수 있습니다.`;
  compareVersionSelectEl.disabled = false;
  openCompareVersionButton.disabled = false;

  entries.forEach((entry) => {
    const option = document.createElement('option');
    option.value = entry.id;
    option.textContent = entry.label ?? entry.id;
    option.dataset.compareUrl = buildCompareViewerUrl(entry);
    option.dataset.description = entry.description ?? '원본 keypoint와 word 기반 보간 결과를 비교합니다.';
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

function getActiveSequence() {
  const sequences = avatarState.sequenceManifest?.sequences ?? [];

  if (!sequences.length) {
    return null;
  }

  return (
    sequences.find((sequence) => sequence.id === avatarState.activeSequenceId) ??
    sequences[0]
  );
}

function getActiveSequenceFiles() {
  return Array.isArray(getActiveSequence()?.files) ? getActiveSequence().files : [];
}

function getFrameNumberFromName(frameName) {
  const match = frameName.match(/_(\d{12})_keypoints\.json$/);
  return match ? Number(match[1]) : null;
}

function applyNormalizedForwardCorrection(point, metrics, normalizedAmount = 0) {
  if (!normalizedAmount) {
    return point.clone();
  }

  return point.clone().add(
    new THREE.Vector3(
      metrics.torsoFrame.correctionForwardRaw?.x ?? metrics.torsoFrame.forward.x,
      metrics.torsoFrame.correctionForwardRaw?.y ?? metrics.torsoFrame.forward.y,
      metrics.torsoFrame.correctionForwardRaw?.z ?? metrics.torsoFrame.forward.z,
    ).multiplyScalar(metrics.shoulderWidth * normalizedAmount),
  );
}

function computeRestPoseSetback(metrics, correction) {
  const activeCorrection = Math.max(
    correction?.wristForwardNorm ?? 0,
    correction?.elbowForwardNorm ?? 0,
  );

  if (activeCorrection > 0 || metrics.torsoRisk > 0) {
    return {
      wristForwardNorm: 0,
      elbowForwardNorm: 0,
    };
  }

  const lowPalm = remapClamped(-metrics.locals.palm.up, 0.95, 1.65);
  const lowWrist = remapClamped(-metrics.locals.wrist.up, 0.75, 1.45);
  const forwardExcess = remapClamped(metrics.locals.wrist.forward, 0.14, 0.42);
  const restWeight = lowPalm * 0.6 + lowWrist * 0.4;
  const wristSetback = 0.08 * restWeight * forwardExcess;

  return {
    wristForwardNorm: wristSetback > 0 ? -wristSetback : 0,
    elbowForwardNorm: wristSetback > 0 ? -wristSetback * 0.55 : 0,
  };
}

function applyArmCorrection(frameData, handSide, elbowPoint, wristPoint, sequence = getActiveSequence()) {
  if (!sequence || sequence.category !== 'SEN' || !avatarState.correctionProfile || avatarState.correctionProfile === false) {
    return {
      elbow: elbowPoint.clone(),
      wrist: wristPoint.clone(),
    };
  }

  const metrics = computeArmCorrectionFeaturesFromFrame(frameData, handSide);

  if (!metrics) {
    return {
      elbow: elbowPoint.clone(),
      wrist: wristPoint.clone(),
    };
  }

  const correction = evaluateCorrectionProfile(
    avatarState.correctionProfile,
    metrics,
    avatarState.correctionMode,
  );
  const restSetback = computeRestPoseSetback(metrics, correction);
  const elbowForwardNorm = correction.elbowForwardNorm > 0
    ? correction.elbowForwardNorm
    : restSetback.elbowForwardNorm;
  const wristForwardNorm = correction.wristForwardNorm > 0
    ? correction.wristForwardNorm
    : restSetback.wristForwardNorm;

  return {
    elbow: applyNormalizedForwardCorrection(elbowPoint, metrics, elbowForwardNorm),
    wrist: applyNormalizedForwardCorrection(wristPoint, metrics, wristForwardNorm),
  };
}

function updateAnalysisLabel() {
}
/*

  const sequenceAnalysis = getSequenceMultiViewAnalysis(sequence);

  if (!sequenceAnalysis) {
    analysisLabelEl.textContent = 'Multi-view analysis: unavailable';
    return;
  }

  const currentFrameNumber = Number.isFinite(frameNumber) ? frameNumber : null;
  const frameFlags = [];

  if (currentFrameNumber !== null) {
    if (sequenceAnalysis.torsoRiskFrames?.left?.includes(currentFrameNumber)) {
      frameFlags.push('L-hand near torso');
    }

    if (sequenceAnalysis.torsoRiskFrames?.right?.includes(currentFrameNumber)) {
      frameFlags.push('R-hand near torso');
    }
  }

  const summary = [
    `Views ${sequenceAnalysis.availableViews.join('/')}`,
    `Shared 3D ${sequenceAnalysis.pose3dSharedAcrossViews ? 'yes' : 'no'}`,
    `Risk L:${sequenceAnalysis.torsoRiskFrames?.left?.length ?? 0} R:${sequenceAnalysis.torsoRiskFrames?.right?.length ?? 0}`,
  ];

  if (frameFlags.length) {
    summary.push(`Frame ${currentFrameNumber}: ${frameFlags.join(', ')}`);
  }

  analysisLabelEl.textContent = summary.join(' · ');
}

*/
function updateSequenceMeta(sequence) {
  return sequence;
}

function refreshAnalysisLabel() {
}
/*

  const sequenceAnalysis = getSequenceMultiViewAnalysis(sequence);

  if (!sequenceAnalysis) {
    analysisLabelEl.textContent = 'Multi-view analysis: unavailable';
    return;
  }

  const currentFrameNumber = Number.isFinite(frameNumber) ? frameNumber : null;
  const frameFlags = [];

  if (currentFrameNumber !== null) {
    if (sequenceAnalysis.torsoRiskFrames?.left?.includes(currentFrameNumber)) {
      frameFlags.push('L-hand near torso');
    }

    if (sequenceAnalysis.torsoRiskFrames?.right?.includes(currentFrameNumber)) {
      frameFlags.push('R-hand near torso');
    }
  }

  const summary = [
    `Views ${sequenceAnalysis.availableViews.join('/')}`,
    `Shared 3D ${sequenceAnalysis.pose3dSharedAcrossViews ? 'yes' : 'no'}`,
    `Risk L:${sequenceAnalysis.torsoRiskFrames?.left?.length ?? 0} R:${sequenceAnalysis.torsoRiskFrames?.right?.length ?? 0}`,
  ];

  if (frameFlags.length) {
    summary.push(`Frame ${currentFrameNumber}: ${frameFlags.join(', ')}`);
  }

  const frameCorrections = getFrameMultiViewCorrections(currentFrameNumber, sequence);

  if (frameCorrections?.left || frameCorrections?.right) {
    summary.push(
      `Corr ${frameCorrections.left ? 'L' : '-'}${frameCorrections.right ? 'R' : ''}`,
    );
  }

  analysisLabelEl.textContent = summary.join(' | ');
}

*/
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
  const manifest = await loadFrameManifest();
  const sequences = manifest.sequences ?? [];
  const sequence =
    sequences.find((entry) => entry.id === sequenceId) ??
    sequences[0];

  if (!sequence) {
    throw new Error('No sequence available.');
  }

  stopSequencePlayback();
  avatarState.activeSequenceId = sequence.id;
  avatarState.currentFrameName = null;
  frameNumberInput.value = '';
  frameLabelEl.textContent = `Frame: not selected (${sequence.key})`;
  updateSequenceMeta(sequence);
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
      compareLinkSummaryEl.textContent = '보간 비교 버튼을 불러오지 못했습니다.';
    }
  }
  avatarState.sequenceReady = true;
  emitViewerReadyIfPossible();

  if (autoplayOnReady) {
    await handlePlaySequence();
  }
}

async function loadFrameByName(frameName, sequence = getActiveSequence()) {
  if (!sequence) {
    throw new Error('No active sequence selected.');
  }

  const cacheKey = `${sequence.key}/${frameName}`;

  if (avatarState.frameCache.has(cacheKey)) {
    return avatarState.frameCache.get(cacheKey);
  }

  const response = await fetch(`${sequence.frameDir}/${frameName}`);

  if (!response.ok) {
    throw new Error(`Failed to load frame ${frameName}: ${response.status}`);
  }

  const frameData = await response.json();
  avatarState.frameCache.set(cacheKey, frameData);
  return frameData;
}

async function preloadAllFrames(files, sequence = getActiveSequence()) {
  await Promise.all(files.map((frameName) => loadFrameByName(frameName, sequence)));
}

function pickRandomMiddleFrameName(files) {
  const start = Math.max(1, Math.floor(files.length * 0.2));
  const end = Math.max(start, Math.ceil(files.length * 0.8) - 1);
  const index = Math.floor(Math.random() * (end - start + 1)) + start;
  return { frameName: files[index], frameIndex: index };
}

function buildFrameNameFromNumber(frameNumber, sequence = getActiveSequence()) {
  if (!sequence) {
    throw new Error('No active sequence selected.');
  }

  return `${sequence.key}_${String(frameNumber).padStart(12, '0')}_keypoints.json`;
}

function resolveFrameNameAndIndex(rawFrameIndex, sequence = getActiveSequence()) {
  const files = Array.isArray(sequence?.files) ? sequence.files : [];

  if (!files.length) {
    throw new Error('Selected sequence has no frames.');
  }

  const frameIndex = THREE.MathUtils.clamp(Math.floor(rawFrameIndex), 0, files.length - 1);
  return {
    frameIndex,
    frameName: files[frameIndex],
    frameCount: files.length,
  };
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
  if (avatarState.playbackTimer !== null) {
    window.clearInterval(avatarState.playbackTimer);
    avatarState.playbackTimer = null;
  }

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
  const nose = getKeypoint3D(pose, 0);
  const leftShoulder = getKeypoint3D(pose, 5);
  const leftElbow = getKeypoint3D(pose, 6);
  const leftWrist = getKeypoint3D(pose, 7);
  const rightShoulder = getKeypoint3D(pose, 2);
  const rightElbow = getKeypoint3D(pose, 3);
  const rightWrist = getKeypoint3D(pose, 4);
  const frameNumber = getFrameNumberFromName(frameName);
  const activeSequence = getActiveSequence();
  const correctedLeftArm = applyArmCorrection(frameData, 'left', leftElbow, leftWrist, activeSequence);
  const correctedRightArm = applyArmCorrection(frameData, 'right', rightElbow, rightWrist, activeSequence);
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
  const faceMetrics = headFaceResult.debug;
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
          const frameData = avatarState.frameCache.get(`${sequence.key}/${frameName}`);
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
        const lastFrame = avatarState.frameCache.get(`${sequence.key}/${lastName}`);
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

    const firstFrame = avatarState.frameCache.get(`${sequence.key}/${files[0]}`);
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
  renderReferenceFaceZoom();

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
