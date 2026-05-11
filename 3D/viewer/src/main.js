import './style.css';
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';
import { LUTImageLoader } from 'three/examples/jsm/loaders/LUTImageLoader.js';
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js';
import { ShaderPass } from 'three/examples/jsm/postprocessing/ShaderPass.js';
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js';
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
import { AfterimagePass } from 'three/examples/jsm/postprocessing/AfterimagePass.js';
import { LUTPass } from 'three/examples/jsm/postprocessing/LUTPass.js';
import { BrightnessContrastShader } from 'three/examples/jsm/shaders/BrightnessContrastShader.js';
import {
  DEFAULT_FACE_MODE,
  computeHeadFaceStrategy,
} from './lib/head-face-strategies.js';
import { createRigController } from './viewer/rig-controller.js';
import {
  getKeypoint3D,
  getKeypoint3DConfidence,
  pointDirection,
} from './viewer/keypoint-utils.js';
import {
  computeCorrectedArmPoints,
  computeSharedTorsoMotion,
  createHandRigAppliers,
} from './viewer/body-motion.js';

const WORD_RENDER_LIMIT = 160;
const DEFAULT_TRANSITION_FRAMES = 12;
const DEFAULT_CAMERA_VIEW = Object.freeze({
  distance: 2.28,
  fov: 28,
  height: 1.42,
  targetHeight: 1.42,
});
const DEFAULT_EXPOSURE = 1.08;
const LIGHTING_PRESETS = Object.freeze({
  soft: Object.freeze({
    label: 'Soft preset',
    toneMappingExposure: DEFAULT_EXPOSURE,
    hemisphere: {
      groundColor: '#64748b',
      intensity: 2.4,
      skyColor: '#ffffff',
    },
    key: {
      color: '#fff7ed',
      intensity: 4.2,
      position: [3.4, 6.25, 6.35],
    },
    fill: {
      color: '#e0f2fe',
      intensity: 1.4,
      position: [-3.5, 2.4, 3],
    },
    spot: {
      color: '#bfdbfe',
      intensity: 0,
      position: [-2.8, 2, -3],
    },
  }),
  avaturn: Object.freeze({
    label: 'Avaturn Ref preset',
    toneMappingExposure: 0.15,
    hemisphere: {
      groundColor: '#64748b',
      intensity: 2,
      skyColor: '#ffffff',
    },
    key: {
      color: '#fff7ed',
      intensity: 12.5,
      position: [3.4, 6.25, 6.35],
    },
    fill: {
      color: '#e0f2fe',
      intensity: 0,
      position: [-3.5, 2.4, 3],
    },
    spot: {
      color: '#bfdbfe',
      intensity: 12.2,
      position: [-2.8, 2, -3],
    },
  }),
});
const DEFAULT_LIGHTING_PRESET = 'soft';
const MOTION_BLUR_MODES = Object.freeze({
  afterimage: 'afterimage',
  off: 'off',
  velocity: 'velocity',
});
const DEFAULT_POST_FX = Object.freeze({
  bloomEnabled: true,
  bloomStrength: 0.1,
  brightness: 0,
  contrast: 0.14,
  enabled: true,
  lutEnabled: true,
  lutIntensity: 1,
  motionAmount: 0.1,
  motionMode: MOTION_BLUR_MODES.afterimage,
});
const VelocityMotionBlurShader = {
  name: 'VelocityMotionBlurShader',
  uniforms: {
    amount: { value: 0 },
    direction: { value: new THREE.Vector2(0, 0) },
    tDiffuse: { value: null },
  },
  vertexShader: `
    varying vec2 vUv;

    void main() {
      vUv = uv;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    }
  `,
  fragmentShader: `
    uniform float amount;
    uniform vec2 direction;
    uniform sampler2D tDiffuse;
    varying vec2 vUv;

    void main() {
      vec2 blur = direction * amount;
      vec4 color = texture2D(tDiffuse, vUv) * 0.28;
      color += texture2D(tDiffuse, vUv - blur * 0.25) * 0.18;
      color += texture2D(tDiffuse, vUv + blur * 0.25) * 0.18;
      color += texture2D(tDiffuse, vUv - blur * 0.55) * 0.13;
      color += texture2D(tDiffuse, vUv + blur * 0.55) * 0.13;
      color += texture2D(tDiffuse, vUv - blur) * 0.05;
      color += texture2D(tDiffuse, vUv + blur) * 0.05;
      gl_FragColor = color;
    }
  `,
};
const urlParams = new URLSearchParams(window.location.search);

const elements = {
  canvas: document.querySelector('#viewer-canvas'),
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
  speed: document.querySelector('#playback-speed'),
  transitionFrames: document.querySelector('#transition-frames'),
  useInterpolation: document.querySelector('#use-interpolation'),
  faceMode: document.querySelector('#face-mode'),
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
  exposure: document.querySelector('#exposure'),
  exposureValue: document.querySelector('#exposure-value'),
  resetExposure: document.querySelector('#reset-exposure'),
  lightingSoft: document.querySelector('#lighting-soft'),
  lightingAvaturn: document.querySelector('#lighting-avaturn'),
  lightingStatus: document.querySelector('#lighting-status'),
  postFxOn: document.querySelector('#post-fx-on'),
  postFxOff: document.querySelector('#post-fx-off'),
  postFxAvaturn: document.querySelector('#post-fx-avaturn'),
  resetPostFx: document.querySelector('#reset-post-fx'),
  brightness: document.querySelector('#brightness'),
  brightnessValue: document.querySelector('#brightness-value'),
  contrast: document.querySelector('#contrast'),
  contrastValue: document.querySelector('#contrast-value'),
  bloomOn: document.querySelector('#bloom-on'),
  bloomOff: document.querySelector('#bloom-off'),
  bloomStrength: document.querySelector('#bloom-strength'),
  bloomStrengthValue: document.querySelector('#bloom-strength-value'),
  lutOn: document.querySelector('#lut-on'),
  lutOff: document.querySelector('#lut-off'),
  lutIntensity: document.querySelector('#lut-intensity'),
  lutIntensityValue: document.querySelector('#lut-intensity-value'),
  motionOff: document.querySelector('#motion-off'),
  motionAfterimage: document.querySelector('#motion-afterimage'),
  motionVelocity: document.querySelector('#motion-velocity'),
  motionAmount: document.querySelector('#motion-amount'),
  motionAmountValue: document.querySelector('#motion-amount-value'),
  postFxStatus: document.querySelector('#post-fx-status'),
  sequenceMeta: document.querySelector('#sequence-meta'),
};

const initialWords = String(urlParams.get('words') || '')
  .split(',')
  .map((word) => word.trim())
  .filter(Boolean);
const autoplayOnReady = urlParams.get('autoplay') === '1';
const initialTransition = Number(urlParams.get('transition'));
const initialSpeed = urlParams.get('speed');
const initialFaceMode = urlParams.get('avatarFace') === 'default'
  ? 'default'
  : urlParams.get('faceMode') || DEFAULT_FACE_MODE;

if (Number.isFinite(initialTransition)) {
  elements.transitionFrames.value = String(Math.max(0, Math.floor(initialTransition)));
}

if (initialSpeed && Array.from(elements.speed.options).some((option) => option.value === initialSpeed)) {
  elements.speed.value = initialSpeed;
}

if (Array.from(elements.faceMode.options).some((option) => option.value === initialFaceMode)) {
  elements.faceMode.value = initialFaceMode;
}

const scene = new THREE.Scene();
scene.background = new THREE.Color('#08080c');

function createDirectionalLight(config) {
  const light = new THREE.DirectionalLight(config.color, config.intensity);
  light.position.set(...config.position);
  return light;
}

function createSpotLight(config) {
  const light = new THREE.SpotLight(config.color, config.intensity);
  light.position.set(...config.position);
  light.angle = Math.PI / 3.5;
  light.penumbra = 0.55;
  light.decay = 1;
  light.distance = 0;
  return light;
}

function createLightingRig(targetScene) {
  const rig = {
    fill: createDirectionalLight(LIGHTING_PRESETS.soft.fill),
    hemisphere: new THREE.HemisphereLight(
      LIGHTING_PRESETS.soft.hemisphere.skyColor,
      LIGHTING_PRESETS.soft.hemisphere.groundColor,
      LIGHTING_PRESETS.soft.hemisphere.intensity,
    ),
    key: createDirectionalLight(LIGHTING_PRESETS.soft.key),
    spot: createSpotLight(LIGHTING_PRESETS.soft.spot),
  };

  targetScene.add(rig.hemisphere, rig.key, rig.fill, rig.spot, rig.spot.target);
  return rig;
}

function applyDirectionalConfig(light, config) {
  light.color.set(config.color);
  light.intensity = config.intensity;
  light.position.set(...config.position);
}

function applySpotConfig(light, config) {
  light.color.set(config.color);
  light.intensity = config.intensity;
  light.position.set(...config.position);
}

function applyLightingPreset(lightingRig, targetRenderer, presetName) {
  const preset = LIGHTING_PRESETS[presetName] ?? LIGHTING_PRESETS[DEFAULT_LIGHTING_PRESET];

  targetRenderer.toneMapping = THREE.ACESFilmicToneMapping;
  targetRenderer.toneMappingExposure = preset.toneMappingExposure;
  setInputValue(elements.exposure, preset.toneMappingExposure);
  renderExposureValue(preset.toneMappingExposure);

  lightingRig.hemisphere.color.set(preset.hemisphere.skyColor);
  lightingRig.hemisphere.groundColor.set(preset.hemisphere.groundColor);
  lightingRig.hemisphere.intensity = preset.hemisphere.intensity;
  applyDirectionalConfig(lightingRig.key, preset.key);
  applyDirectionalConfig(lightingRig.fill, preset.fill);
  applySpotConfig(lightingRig.spot, preset.spot);
  elements.lightingSoft.classList.toggle('is-active', presetName === 'soft');
  elements.lightingAvaturn.classList.toggle('is-active', presetName === 'avaturn');
  elements.lightingStatus.textContent = preset.label;
}

const camera = new THREE.PerspectiveCamera(
  DEFAULT_CAMERA_VIEW.fov,
  elements.canvas.clientWidth / elements.canvas.clientHeight,
  0.1,
  100,
);
camera.position.set(0, DEFAULT_CAMERA_VIEW.height, DEFAULT_CAMERA_VIEW.distance);

const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.setSize(elements.canvas.clientWidth, elements.canvas.clientHeight);
renderer.outputColorSpace = THREE.SRGBColorSpace;
elements.canvas.appendChild(renderer.domElement);

const pmremGenerator = new THREE.PMREMGenerator(renderer);
const environment = pmremGenerator.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environment = environment;
pmremGenerator.dispose();

const controls = new OrbitControls(camera, renderer.domElement);
controls.target.set(0, DEFAULT_CAMERA_VIEW.targetHeight, 0);
controls.enableDamping = true;
controls.update();

const lightingRig = createLightingRig(scene);
applyLightingPreset(lightingRig, renderer, DEFAULT_LIGHTING_PRESET);
let postFx;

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
  postFx: { ...DEFAULT_POST_FX },
};

const avatarState = {
  loaded: false,
  faceMode: initialFaceMode === 'default' ? DEFAULT_FACE_MODE : initialFaceMode,
  currentFrameData: null,
  pendingFrameIndex: 0,
  bones: new Map(),
  bindRotations: new Map(),
  morphMeshes: [],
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
};

const {
  applyBoneQuaternion,
  applyMorphMap,
  rememberBone,
  rememberMorphMesh,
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

function renderExposureValue(exposure) {
  elements.exposureValue.textContent = exposure.toFixed(2);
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

function applyExposure(value = Number(elements.exposure.value)) {
  const exposure = THREE.MathUtils.clamp(
    Number.isFinite(value) ? value : DEFAULT_EXPOSURE,
    0.05,
    1.5,
  );

  renderer.toneMappingExposure = exposure;
  elements.exposure.value = exposure.toFixed(2);
  renderExposureValue(exposure);
}

function resetExposure() {
  applyExposure(DEFAULT_EXPOSURE);
}

function readClampedNumber(input, fallback, min, max) {
  const value = Number(input.value);
  return THREE.MathUtils.clamp(Number.isFinite(value) ? value : fallback, min, max);
}

function createPostProcessing() {
  const size = new THREE.Vector2();
  renderer.getSize(size);

  const composer = new EffectComposer(renderer);
  const renderPass = new RenderPass(scene, camera);
  const brightnessContrastPass = new ShaderPass(BrightnessContrastShader);
  const bloomPass = new UnrealBloomPass(size, DEFAULT_POST_FX.bloomStrength, 0.08, 0.88);
  const lutPass = new LUTPass({ intensity: DEFAULT_POST_FX.lutIntensity });
  const velocityPass = new ShaderPass(VelocityMotionBlurShader);
  const afterimagePass = new AfterimagePass();
  const outputPass = new OutputPass();

  composer.addPass(renderPass);
  composer.addPass(brightnessContrastPass);
  composer.addPass(bloomPass);
  composer.addPass(lutPass);
  composer.addPass(velocityPass);
  composer.addPass(afterimagePass);
  composer.addPass(outputPass);

  return {
    afterimagePass,
    bloomPass,
    brightnessContrastPass,
    composer,
    lutLoaded: false,
    lutPass,
    outputPass,
    renderPass,
    velocityPass,
  };
}

function clampPostFxState(values) {
  return {
    bloomEnabled: Boolean(values.bloomEnabled),
    bloomStrength: THREE.MathUtils.clamp(Number(values.bloomStrength) || 0, 0, 0.5),
    brightness: THREE.MathUtils.clamp(Number(values.brightness) || 0, -0.3, 0.3),
    contrast: THREE.MathUtils.clamp(Number(values.contrast) || 0, -0.3, 0.3),
    enabled: Boolean(values.enabled),
    lutEnabled: Boolean(values.lutEnabled),
    lutIntensity: THREE.MathUtils.clamp(Number(values.lutIntensity) || 0, 0, 1),
    motionAmount: THREE.MathUtils.clamp(Number(values.motionAmount) || 0, 0, 0.2),
    motionMode: Object.values(MOTION_BLUR_MODES).includes(values.motionMode)
      ? values.motionMode
      : DEFAULT_POST_FX.motionMode,
  };
}

function setButtonActive(button, active) {
  button.classList.toggle('is-active', active);
  button.classList.toggle('secondary-button', !active);
}

function setPostFxInputs(values) {
  setInputValue(elements.brightness, values.brightness.toFixed(2));
  setInputValue(elements.contrast, values.contrast.toFixed(2));
  setInputValue(elements.bloomStrength, values.bloomStrength.toFixed(2));
  setInputValue(elements.lutIntensity, values.lutIntensity.toFixed(2));
  setInputValue(elements.motionAmount, values.motionAmount.toFixed(2));
}

function renderPostFxValues(values = state.postFx) {
  elements.brightnessValue.textContent = values.brightness.toFixed(2);
  elements.contrastValue.textContent = values.contrast.toFixed(2);
  elements.bloomStrengthValue.textContent = values.bloomStrength.toFixed(2);
  elements.lutIntensityValue.textContent = values.lutIntensity.toFixed(2);
  elements.motionAmountValue.textContent = values.motionAmount.toFixed(2);
}

function activePostFxPasses(values = state.postFx) {
  if (!values.enabled) {
    return ['Renderer'];
  }

  const passes = ['Render', 'BrightnessContrast'];
  if (values.bloomEnabled) {
    passes.push('Bloom');
  }
  if (values.lutEnabled) {
    passes.push(postFx?.lutLoaded ? 'LUT fall.png' : 'LUT loading');
  }
  if (values.motionMode === MOTION_BLUR_MODES.afterimage) {
    passes.push('Afterimage');
  }
  if (values.motionMode === MOTION_BLUR_MODES.velocity) {
    passes.push('Velocity');
  }
  passes.push('Output');
  return passes;
}

function updatePostFxStatus() {
  const values = state.postFx;
  const motionLabel = values.motionMode === MOTION_BLUR_MODES.velocity
    ? 'Velocity experimental'
    : values.motionMode;

  elements.postFxStatus.textContent =
    `Post FX ${values.enabled ? 'ON' : 'OFF'} | Motion ${motionLabel} | Passes: ${activePostFxPasses(values).join(' > ')}`;
}

function updatePostFxButtons(values = state.postFx) {
  setButtonActive(elements.postFxOn, values.enabled);
  setButtonActive(elements.postFxOff, !values.enabled);
  setButtonActive(elements.bloomOn, values.bloomEnabled);
  setButtonActive(elements.bloomOff, !values.bloomEnabled);
  setButtonActive(elements.lutOn, values.lutEnabled);
  setButtonActive(elements.lutOff, !values.lutEnabled);
  setButtonActive(elements.motionOff, values.motionMode === MOTION_BLUR_MODES.off);
  setButtonActive(elements.motionAfterimage, values.motionMode === MOTION_BLUR_MODES.afterimage);
  setButtonActive(elements.motionVelocity, values.motionMode === MOTION_BLUR_MODES.velocity);
}

function applyPostFxState(nextValues) {
  const values = clampPostFxState({
    ...state.postFx,
    ...nextValues,
  });
  state.postFx = values;

  setPostFxInputs(values);
  renderPostFxValues(values);
  updatePostFxButtons(values);

  if (postFx) {
    postFx.brightnessContrastPass.uniforms.brightness.value = values.brightness;
    postFx.brightnessContrastPass.uniforms.contrast.value = values.contrast;

    postFx.bloomPass.enabled = values.bloomEnabled;
    postFx.bloomPass.strength = values.bloomStrength;
    postFx.bloomPass.radius = 0.08;
    postFx.bloomPass.threshold = 0.88;

    postFx.lutPass.enabled = values.lutEnabled && postFx.lutLoaded;
    postFx.lutPass.intensity = values.lutIntensity;

    postFx.afterimagePass.enabled = values.motionMode === MOTION_BLUR_MODES.afterimage;
    postFx.afterimagePass.uniforms.damp.value = values.motionAmount === 0
      ? 0
      : THREE.MathUtils.clamp(0.82 + values.motionAmount * 0.8, 0, 0.98);

    postFx.velocityPass.enabled = values.motionMode === MOTION_BLUR_MODES.velocity;
    postFx.velocityPass.uniforms.amount.value = values.motionAmount;
  }

  updatePostFxStatus();
}

function applyAvaturnPostFxPreset() {
  applyPostFxState(DEFAULT_POST_FX);
}

function applyPostFxFromControls() {
  applyPostFxState({
    bloomStrength: readClampedNumber(elements.bloomStrength, DEFAULT_POST_FX.bloomStrength, 0, 0.5),
    brightness: readClampedNumber(elements.brightness, DEFAULT_POST_FX.brightness, -0.3, 0.3),
    contrast: readClampedNumber(elements.contrast, DEFAULT_POST_FX.contrast, -0.3, 0.3),
    lutIntensity: readClampedNumber(elements.lutIntensity, DEFAULT_POST_FX.lutIntensity, 0, 1),
    motionAmount: readClampedNumber(elements.motionAmount, DEFAULT_POST_FX.motionAmount, 0, 0.2),
  });
}

function loadLutTexture() {
  const loader = new LUTImageLoader();
  loader.load(
    '/lut/fall.png',
    (lut) => {
      postFx.lutPass.lut = lut.texture3D;
      postFx.lutLoaded = true;
      applyPostFxState(state.postFx);
    },
    undefined,
    (error) => {
      console.error(error);
      postFx.lutLoaded = false;
      postFx.lutPass.enabled = false;
      updatePostFxStatus();
    },
  );
}

function readKeypoint2D(points, index) {
  const offset = index * 3;
  if (!Array.isArray(points) || offset + 1 >= points.length) {
    return null;
  }

  const x = Number(points[offset]);
  const y = Number(points[offset + 1]);
  const confidence = Number(points[offset + 2] ?? 1);
  if (!Number.isFinite(x) || !Number.isFinite(y) || confidence <= 0.001) {
    return null;
  }

  return { x, y };
}

function readKeypoint3DAs2D(points, index) {
  const offset = index * 4;
  if (!Array.isArray(points) || offset + 1 >= points.length) {
    return null;
  }

  const x = Number(points[offset]);
  const y = Number(points[offset + 1]);
  const confidence = Number(points[offset + 3] ?? 1);
  if (!Number.isFinite(x) || !Number.isFinite(y) || confidence <= 0.001) {
    return null;
  }

  return { x, y };
}

function accumulateMotionSample(total, currentPoint, previousPoint) {
  if (!currentPoint || !previousPoint) {
    return total;
  }

  total.x += currentPoint.x - previousPoint.x;
  total.y += currentPoint.y - previousPoint.y;
  total.count += 1;
  return total;
}

function accumulateFrameMotion(total, currentPoints, previousPoints, indices, reader) {
  indices.forEach((index) => {
    accumulateMotionSample(
      total,
      reader(currentPoints, index),
      reader(previousPoints, index),
    );
  });
}

function computeFrameMotionVector() {
  const frames = sentenceFrames();
  const frameIndex = state.currentFrameIndex;
  if (
    state.postFx.motionMode !== MOTION_BLUR_MODES.velocity
    || frameIndex <= 0
    || frameIndex >= frames.length
  ) {
    return new THREE.Vector2(0, 0);
  }

  const current = frames[frameIndex]?.people || {};
  const previous = frames[frameIndex - 1]?.people || {};
  const total = { count: 0, x: 0, y: 0 };

  accumulateFrameMotion(total, current.pose_keypoints_2d, previous.pose_keypoints_2d, [2, 3, 4, 5, 6, 7], readKeypoint2D);
  accumulateFrameMotion(total, current.hand_left_keypoints_2d, previous.hand_left_keypoints_2d, [0, 4, 8, 12, 16, 20], readKeypoint2D);
  accumulateFrameMotion(total, current.hand_right_keypoints_2d, previous.hand_right_keypoints_2d, [0, 4, 8, 12, 16, 20], readKeypoint2D);

  if (!total.count) {
    accumulateFrameMotion(total, current.pose_keypoints_3d, previous.pose_keypoints_3d, [2, 3, 4, 5, 6, 7], readKeypoint3DAs2D);
    accumulateFrameMotion(total, current.hand_left_keypoints_3d, previous.hand_left_keypoints_3d, [0, 4, 8, 12, 16, 20], readKeypoint3DAs2D);
    accumulateFrameMotion(total, current.hand_right_keypoints_3d, previous.hand_right_keypoints_3d, [0, 4, 8, 12, 16, 20], readKeypoint3DAs2D);
  }

  if (!total.count) {
    return new THREE.Vector2(0, 0);
  }

  const averageX = total.x / total.count;
  const averageY = total.y / total.count;
  const pixelLikeScale = Math.max(Math.abs(averageX), Math.abs(averageY)) > 2 ? 1 / 900 : 0.7;

  return new THREE.Vector2(
    THREE.MathUtils.clamp(averageX * pixelLikeScale, -0.025, 0.025),
    THREE.MathUtils.clamp(-averageY * pixelLikeScale, -0.025, 0.025),
  );
}

function updateVelocityBlurPass() {
  if (!postFx || state.postFx.motionMode !== MOTION_BLUR_MODES.velocity) {
    return;
  }

  postFx.velocityPass.uniforms.direction.value.copy(computeFrameMotionVector());
  postFx.velocityPass.uniforms.amount.value = state.postFx.motionAmount;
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

function smoothstep(t) {
  return t * t * (3 - 2 * t);
}

function blendArray(from = [], to = [], t) {
  const count = Math.min(from.length, to.length);
  return Array.from({ length: count }, (_, index) =>
    THREE.MathUtils.lerp(Number(from[index]) || 0, Number(to[index]) || 0, t),
  );
}

function blendFrame(fromFrame, toFrame, frameIndex, t) {
  const from = fromFrame.people || {};
  const to = toFrame.people || {};

  return {
    frame_index: frameIndex,
    people: {
      pose_keypoints_2d: blendArray(from.pose_keypoints_2d, to.pose_keypoints_2d, t),
      pose_keypoints_3d: blendArray(from.pose_keypoints_3d, to.pose_keypoints_3d, t),
      hand_left_keypoints_2d: blendArray(from.hand_left_keypoints_2d, to.hand_left_keypoints_2d, t),
      hand_left_keypoints_3d: blendArray(from.hand_left_keypoints_3d, to.hand_left_keypoints_3d, t),
      hand_right_keypoints_2d: blendArray(from.hand_right_keypoints_2d, to.hand_right_keypoints_2d, t),
      hand_right_keypoints_3d: blendArray(from.hand_right_keypoints_3d, to.hand_right_keypoints_3d, t),
      face_keypoints_2d: blendArray(from.face_keypoints_2d, to.face_keypoints_2d, t),
      face_keypoints_3d: blendArray(from.face_keypoints_3d, to.face_keypoints_3d, t),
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

  const frames = [];
  const segments = [];
  const transitionCount = shouldUseInterpolation() ? transitionFrameCount() : 0;
  const fps = Number(clips[0]?.fps) || 30;

  clips.forEach((clip, clipIndex) => {
    if (clipIndex > 0 && transitionCount > 0) {
      const previousFrame = frames[frames.length - 1];
      const nextFrame = clip.frames[0];

      for (let index = 1; index <= transitionCount; index += 1) {
        frames.push(blendFrame(
          previousFrame,
          nextFrame,
          frames.length,
          smoothstep(index / (transitionCount + 1)),
        ));
      }
    }

    const startFrame = frames.length;
    clip.frames.forEach((frame) => {
      frames.push(cloneFrame(frame, frames.length));
    });

    segments.push({
      gloss: clip.gloss,
      start_frame: startFrame,
      end_frame: frames.length - 1,
      source: clip.source?.source_path || clip.source?.video_id || state.dictionaryByGloss.get(clip.gloss)?.file,
    });
  });

  return {
    schema_version: 'sign-sentence-keypoints/v1',
    fps,
    glosses: clips.map((clip) => clip.gloss),
    segments,
    frames,
  };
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

  if (!preserveCurrentPose) {
    resetPose();
  }
  scene.updateMatrixWorld(true);

  const leftShoulder = getKeypoint3D(pose, 5);
  const leftElbow = getKeypoint3D(pose, 6);
  const rightShoulder = getKeypoint3D(pose, 2);
  const rightElbow = getKeypoint3D(pose, 3);
  const correctedLeftArm = computeCorrectedArmPoints(
    frameData,
    'left',
    leftElbow,
    getKeypoint3D(pose, 7),
    { sequence: null, correctionProfile: false, correctionMode: null },
  );
  const correctedRightArm = computeCorrectedArmPoints(
    frameData,
    'right',
    rightElbow,
    getKeypoint3D(pose, 4),
    { sequence: null, correctionProfile: false, correctionMode: null },
  );
  const torsoMotion = computeSharedTorsoMotion(pose);
  const headFaceResult = computeHeadFaceStrategy(frameData, {
    mode: avatarState.faceMode,
    faceCalibration: null,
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

  if (hasReliableHandBasis(leftHand)) {
    setHandOrientationFromFrame(
      'Left',
      getKeypoint3D(leftHand, 0),
      getKeypoint3D(leftHand, 5),
      getKeypoint3D(leftHand, 9),
      getKeypoint3D(leftHand, 13),
      { smoothing: boneSmoothing },
    );
  }
  if (hasReliableHandBasis(rightHand)) {
    setHandOrientationFromFrame(
      'Right',
      getKeypoint3D(rightHand, 0),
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
    applyMorphMap(headFaceResult.morphs, morphSmoothing);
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
  elements.transitionFrames.addEventListener('change', () => rebuildSentence().catch((error) => setStatus(error.message)));
  elements.useInterpolation.addEventListener('change', () => rebuildSentence().catch((error) => setStatus(error.message)));
  elements.faceMode.addEventListener('change', () => showFrame(state.currentFrameIndex));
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
  elements.exposure.addEventListener('input', () => applyExposure());
  elements.resetExposure.addEventListener('click', resetExposure);
  elements.lightingSoft.addEventListener('click', () =>
    applyLightingPreset(lightingRig, renderer, 'soft'));
  elements.lightingAvaturn.addEventListener('click', () =>
    applyLightingPreset(lightingRig, renderer, 'avaturn'));
  elements.postFxOn.addEventListener('click', () => applyPostFxState({ enabled: true }));
  elements.postFxOff.addEventListener('click', () => applyPostFxState({ enabled: false }));
  elements.postFxAvaturn.addEventListener('click', applyAvaturnPostFxPreset);
  elements.resetPostFx.addEventListener('click', applyAvaturnPostFxPreset);
  elements.brightness.addEventListener('input', applyPostFxFromControls);
  elements.contrast.addEventListener('input', applyPostFxFromControls);
  elements.bloomOn.addEventListener('click', () => applyPostFxState({ bloomEnabled: true }));
  elements.bloomOff.addEventListener('click', () => applyPostFxState({ bloomEnabled: false }));
  elements.bloomStrength.addEventListener('input', applyPostFxFromControls);
  elements.lutOn.addEventListener('click', () => applyPostFxState({ lutEnabled: true }));
  elements.lutOff.addEventListener('click', () => applyPostFxState({ lutEnabled: false }));
  elements.lutIntensity.addEventListener('input', applyPostFxFromControls);
  elements.motionOff.addEventListener('click', () => applyPostFxState({ motionMode: MOTION_BLUR_MODES.off }));
  elements.motionAfterimage.addEventListener('click', () =>
    applyPostFxState({ motionMode: MOTION_BLUR_MODES.afterimage }));
  elements.motionVelocity.addEventListener('click', () =>
    applyPostFxState({ motionMode: MOTION_BLUR_MODES.velocity }));
  elements.motionAmount.addEventListener('input', applyPostFxFromControls);
  elements.wordSearch.addEventListener('keydown', (event) => {
    if (event.key === 'Enter') {
      addTypedWord();
    }
  });
}

function envMapIntensityForMaterial(material) {
  const name = String(material?.name || '').toLowerCase();

  if (name.includes('hair')) {
    return 1.2;
  }

  if (name.includes('look') || name.includes('cloth') || name.includes('shoes')) {
    return 0.85;
  }

  if (name.includes('body') || name.includes('head')) {
    return 0.65;
  }

  if (name.includes('eye') || name.includes('teeth')) {
    return 0.45;
  }

  return 0.8;
}

function applyMaterialEnvironment(mesh) {
  const materials = Array.isArray(mesh.material) ? mesh.material : [mesh.material];

  materials.filter(Boolean).forEach((material) => {
    if ('envMapIntensity' in material) {
      material.envMapIntensity = envMapIntensityForMaterial(material);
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
        if (child.morphTargetDictionary && rememberMorphMesh) {
          rememberMorphMesh(child);
        }
        applyMaterialEnvironment(child);
      }
    });

    const avatarBox = new THREE.Box3().setFromObject(avatar);
    const center = avatarBox.getCenter(new THREE.Vector3());
    avatar.position.sub(center);
    avatar.position.y = 0;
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
  postFx?.composer.setSize(width, height);
  postFx?.bloomPass.setSize(width, height);
  postFx?.afterimagePass.setSize(width, height);
}

window.addEventListener('resize', onResize);

function animate() {
  controls.update();
  updateVelocityBlurPass();

  if (state.postFx.enabled) {
    postFx.composer.render();
  } else {
    renderer.render(scene, camera);
  }

  window.requestAnimationFrame(animate);
}

postFx = createPostProcessing();
applyPostFxState(DEFAULT_POST_FX);
loadLutTexture();
setupEvents();
applyCameraView(DEFAULT_CAMERA_VIEW);
applyExposure(DEFAULT_EXPOSURE);
renderSelectedWords();
renderSentenceMeta();
loadDictionary().catch((error) => {
  console.error(error);
  elements.dictionaryStats.textContent = error.message;
  setStatus(error.message);
});
animate();
