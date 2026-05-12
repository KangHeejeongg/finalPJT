import './style.css';
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { RGBELoader } from 'three/examples/jsm/loaders/RGBELoader.js';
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
  blendDirections,
  getKeypoint3D,
  getKeypoint3DConfidence,
  pointDirection,
} from './viewer/keypoint-utils.js';
import {
  computeCorrectedArmPoints,
  computeSharedTorsoMotion,
  createHandRigAppliers,
} from './viewer/body-motion.js';
import {
  composeSentenceFromClips,
} from './interpolator/sequence-composer.js';

const WORD_RENDER_LIMIT = 160;
const DEFAULT_TRANSITION_FRAMES = 12;
const ENABLE_TORSO_POSE = false;
const ENABLE_HEAD_POSE = false;
const FIXED_SHOULDER_ARM_TARGET_WEIGHT = 0.88;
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
const DEFAULT_CAMERA_VIEW = Object.freeze({
  distance: 2.28,
  fov: 28,
  height: 1.42,
  targetHeight: 1.42,
});
const DEFAULT_EXPOSURE = 1.08;
let environmentSource = 'RoomEnvironment fallback';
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
  avaturnMatch: Object.freeze({
    label: 'Avaturn Match',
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
const DEFAULT_LIGHTING_PRESET = 'avaturnMatch';
let currentLightingPreset = DEFAULT_LIGHTING_PRESET;
const MOTION_BLUR_MODES = Object.freeze({
  afterimage: 'afterimage',
  off: 'off',
  velocity: 'velocity',
});
const MATERIAL_MODES = Object.freeze({
  avaturn: 'avaturn',
  original: 'original',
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
const AVATURN_ALBEDO_BRIGHTNESS = -0.15;
const AVATURN_ALBEDO_CONTRAST = -0.19;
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
const DEFAULT_MATERIAL_FX = Object.freeze({
  enabled: true,
  mode: MATERIAL_MODES.avaturn,
});
const VelocityBufferShader = {
  name: 'VelocityBufferShader',
  uniforms: {
    currentProjectionViewMatrix: { value: new THREE.Matrix4() },
    previousBoneTexture: { value: null },
    previousModelMatrix: { value: new THREE.Matrix4() },
    previousProjectionViewMatrix: { value: new THREE.Matrix4() },
  },
  vertexShader: `
    #include <common>
    #include <uv_pars_vertex>
    #include <morphtarget_pars_vertex>
    #include <skinning_pars_vertex>

    uniform mat4 currentProjectionViewMatrix;
    uniform sampler2D previousBoneTexture;
    uniform mat4 previousModelMatrix;
    uniform mat4 previousProjectionViewMatrix;

    varying vec4 vClipPositionCurrent;
    varying vec4 vClipPositionPrevious;

    mat4 getPreviousBoneMatrix(const in float i) {
      int size = textureSize(previousBoneTexture, 0).x;
      int j = int(i) * 4;
      int x = j % size;
      int y = j / size;
      vec4 v1 = texelFetch(previousBoneTexture, ivec2(x, y), 0);
      vec4 v2 = texelFetch(previousBoneTexture, ivec2(x + 1, y), 0);
      vec4 v3 = texelFetch(previousBoneTexture, ivec2(x + 2, y), 0);
      vec4 v4 = texelFetch(previousBoneTexture, ivec2(x + 3, y), 0);
      return mat4(v1, v2, v3, v4);
    }

    vec4 applyPreviousSkinning(vec3 basePosition) {
      #ifdef USE_SKINNING
        vec4 skinVertexPrevious = bindMatrix * vec4(basePosition, 1.0);
        mat4 previousBoneMatX = getPreviousBoneMatrix(skinIndex.x);
        mat4 previousBoneMatY = getPreviousBoneMatrix(skinIndex.y);
        mat4 previousBoneMatZ = getPreviousBoneMatrix(skinIndex.z);
        mat4 previousBoneMatW = getPreviousBoneMatrix(skinIndex.w);
        vec4 previousSkinned = vec4(0.0);
        previousSkinned += previousBoneMatX * skinVertexPrevious * skinWeight.x;
        previousSkinned += previousBoneMatY * skinVertexPrevious * skinWeight.y;
        previousSkinned += previousBoneMatZ * skinVertexPrevious * skinWeight.z;
        previousSkinned += previousBoneMatW * skinVertexPrevious * skinWeight.w;
        return bindMatrixInverse * previousSkinned;
      #else
        return vec4(basePosition, 1.0);
      #endif
    }

    void main() {
      #include <uv_vertex>
      #include <begin_vertex>
      #include <morphtarget_vertex>
      vec3 previousTransformed = position;
      #include <skinbase_vertex>
      #include <skinning_vertex>

      vec4 currentLocal = vec4(transformed, 1.0);
      vec4 previousLocal = applyPreviousSkinning(previousTransformed.xyz);

      vClipPositionCurrent = currentProjectionViewMatrix * modelMatrix * currentLocal;
      vClipPositionPrevious = previousProjectionViewMatrix * previousModelMatrix * previousLocal;
      gl_Position = projectionMatrix * modelViewMatrix * currentLocal;
    }
  `,
  fragmentShader: `
    varying vec4 vClipPositionCurrent;
    varying vec4 vClipPositionPrevious;

    void main() {
      vec2 currentNdc = vClipPositionCurrent.xy / vClipPositionCurrent.w;
      vec2 previousNdc = vClipPositionPrevious.xy / vClipPositionPrevious.w;
      vec2 velocity = (currentNdc - previousNdc) * 0.5;
      gl_FragColor = vec4(velocity, 0.0, 1.0);
    }
  `,
};

const VelocityCompositeShader = {
  name: 'VelocityCompositeShader',
  uniforms: {
    amount: { value: 0 },
    blueNoiseSize: { value: new THREE.Vector2(1, 1) },
    blueNoiseTexture: { value: null },
    deltaTime: { value: 1 / 60 },
    frame: { value: 0 },
    jitter: { value: 0.1 },
    samples: { value: 8 },
    tDiffuse: { value: null },
    texSize: { value: new THREE.Vector2(1, 1) },
    tVelocity: { value: null },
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
    uniform float deltaTime;
    uniform float frame;
    uniform float jitter;
    uniform int samples;
    uniform sampler2D blueNoiseTexture;
    uniform sampler2D tDiffuse;
    uniform sampler2D tVelocity;
    uniform vec2 blueNoiseSize;
    uniform vec2 texSize;
    varying vec2 vUv;

    void main() {
      vec2 velocity = texture2D(tVelocity, vUv).xy;
      float frameScale = clamp(deltaTime * 60.0, 0.25, 2.0);
      vec2 blur = clamp(velocity * amount * 8.0 * frameScale, vec2(-0.08), vec2(0.08));
      vec2 noiseUv = fract(gl_FragCoord.xy / max(blueNoiseSize, vec2(1.0)) + vec2(frame * 0.017, frame * 0.011));
      float noise = texture2D(blueNoiseTexture, noiseUv).r - 0.5;
      float sampleCount = float(max(samples, 1));
      vec4 color = vec4(0.0);
      float weight = 0.0;

      for (int i = 0; i < 16; i += 1) {
        if (i >= samples) {
          break;
        }

        float t = sampleCount <= 1.0 ? 0.0 : (float(i) / (sampleCount - 1.0)) - 0.5;
        float jitterOffset = noise * jitter / sampleCount;
        color += texture2D(tDiffuse, vUv + blur * (t + jitterOffset));
        weight += 1.0;
      }

      gl_FragColor = color / max(weight, 1.0);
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
  resetPose: document.querySelector('#reset-pose'),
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
  lightingMatch: document.querySelector('#lighting-match'),
  lightingStatus: document.querySelector('#lighting-status'),
  materialFxOn: document.querySelector('#material-fx-on'),
  materialFxOff: document.querySelector('#material-fx-off'),
  materialAvaturn: document.querySelector('#material-avaturn'),
  materialOriginal: document.querySelector('#material-original'),
  materialStatus: document.querySelector('#material-status'),
  avaturnMatch: document.querySelector('#avaturn-match'),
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
  currentLightingPreset = presetName;

  lightingRig.hemisphere.color.set(preset.hemisphere.skyColor);
  lightingRig.hemisphere.groundColor.set(preset.hemisphere.groundColor);
  lightingRig.hemisphere.intensity = preset.hemisphere.intensity;
  applyDirectionalConfig(lightingRig.key, preset.key);
  applyDirectionalConfig(lightingRig.fill, preset.fill);
  applySpotConfig(lightingRig.spot, preset.spot);
  elements.lightingSoft.classList.toggle('is-active', presetName === 'soft');
  elements.lightingSoft.classList.toggle('secondary-button', presetName !== 'soft');
  elements.lightingAvaturn.classList.toggle('is-active', presetName === 'avaturn');
  elements.lightingAvaturn.classList.toggle('secondary-button', presetName !== 'avaturn');
  elements.lightingMatch.classList.toggle('is-active', presetName === 'avaturnMatch');
  elements.lightingMatch.classList.toggle('secondary-button', presetName !== 'avaturnMatch');
  elements.lightingStatus.textContent =
    presetName === 'avaturnMatch' ? `${preset.label} | ${environmentSource}` : preset.label;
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

function loadAvaturnEnvironment() {
  new RGBELoader().load(
    '/textures/brown_photostudio_01_256.hdr',
    (texture) => {
      texture.mapping = THREE.EquirectangularReflectionMapping;
      scene.environment = texture;
      environmentSource = 'Avaturn HDR brown_photostudio_01_256';
      applyLightingPreset(lightingRig, renderer, currentLightingPreset);
      updatePostFxStatus();
    },
    undefined,
    (error) => {
      console.error(error);
      environmentSource = 'RoomEnvironment fallback';
      applyLightingPreset(lightingRig, renderer, currentLightingPreset);
      updatePostFxStatus();
    },
  );
}

const controls = new OrbitControls(camera, renderer.domElement);
controls.target.set(0, DEFAULT_CAMERA_VIEW.targetHeight, 0);
controls.enableDamping = true;
controls.update();

const lightingRig = createLightingRig(scene);
applyLightingPreset(lightingRig, renderer, DEFAULT_LIGHTING_PRESET);
let postFx;
let previousFrameTime = performance.now();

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
  materialFx: { ...DEFAULT_MATERIAL_FX },
  postFx: createAvaturnPostFxDefaults(),
  velocityErrorMessage: '',
};

const avatarMeshes = new Set();
const materialSnapshots = new WeakMap();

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

function defaultMotionMode() {
  return renderer.capabilities.isWebGL2
    ? MOTION_BLUR_MODES.velocity
    : MOTION_BLUR_MODES.afterimage;
}

function createAvaturnPostFxDefaults() {
  return {
    ...DEFAULT_POST_FX,
    motionMode: defaultMotionMode(),
  };
}

function readClampedNumber(input, fallback, min, max) {
  const value = Number(input.value);
  return THREE.MathUtils.clamp(Number.isFinite(value) ? value : fallback, min, max);
}

function createPostProcessing() {
  const size = new THREE.Vector2();
  renderer.getSize(size);

  const composer = new EffectComposer(renderer);
  const velocityTarget = new THREE.WebGLRenderTarget(size.x, size.y, {
    depthBuffer: true,
    format: THREE.RGBAFormat,
    magFilter: THREE.NearestFilter,
    minFilter: THREE.NearestFilter,
    stencilBuffer: false,
    type: THREE.HalfFloatType,
  });
  velocityTarget.depthTexture = new THREE.DepthTexture(size.x, size.y);
  velocityTarget.depthTexture.type = THREE.UnsignedIntType;
  const fallbackPreviousBoneTexture = new THREE.DataTexture(
    new Float32Array(4 * 4 * 4),
    4,
    4,
    THREE.RGBAFormat,
    THREE.FloatType,
  );
  fallbackPreviousBoneTexture.needsUpdate = true;
  const fallbackBlueNoiseTexture = new THREE.DataTexture(
    new Uint8Array([128, 128, 128, 255]),
    1,
    1,
    THREE.RGBAFormat,
  );
  fallbackBlueNoiseTexture.needsUpdate = true;
  const renderPass = new RenderPass(scene, camera);
  const brightnessContrastPass = new ShaderPass(BrightnessContrastShader);
  const bloomPass = new UnrealBloomPass(size, DEFAULT_POST_FX.bloomStrength, 0.08, 0.88);
  const lutPass = new LUTPass({ intensity: DEFAULT_POST_FX.lutIntensity });
  const velocityPass = new ShaderPass(VelocityCompositeShader);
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
    fallbackBlueNoiseTexture,
    fallbackPreviousBoneTexture,
    lutLoaded: false,
    lutPass,
    outputPass,
    renderPass,
    velocityMaterials: [],
    velocityPass,
    velocityPreviousProjectionViewMatrix: new THREE.Matrix4(),
    velocityTarget,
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
    ? 'Velocity buffer'
    : values.motionMode;
  const materialLabel = state.materialFx.enabled && state.materialFx.mode === MATERIAL_MODES.avaturn
    ? 'Avaturn Material'
    : 'Original Material';

  elements.postFxStatus.textContent =
    `Lighting ${currentLightingPreset} | ${materialLabel} | ${environmentSource} | Post FX ${values.enabled ? 'ON' : 'OFF'} | Motion ${motionLabel} | Passes: ${activePostFxPasses(values).join(' > ')}`;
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
    postFx.velocityPass.uniforms.blueNoiseTexture.value ??= postFx.fallbackBlueNoiseTexture;
    postFx.velocityPass.uniforms.jitter.value = 0.1;
    postFx.velocityPass.uniforms.samples.value = 8;
    postFx.velocityPass.uniforms.tVelocity.value = postFx.velocityTarget.texture;
  }

  updatePostFxStatus();
}

function applyAvaturnPostFxPreset() {
  applyPostFxState(createAvaturnPostFxDefaults());
}

function applyAvaturnMatchPreset() {
  applyLightingPreset(lightingRig, renderer, 'avaturnMatch');
  applyPostFxState(createAvaturnPostFxDefaults());
  applyMaterialFx({
    enabled: true,
    mode: MATERIAL_MODES.avaturn,
  });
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

function loadBlueNoiseTexture() {
  new THREE.TextureLoader().load(
    '/postfx/LDR_RGBA_0_2fe89d7d0f.png',
    (texture) => {
      texture.generateMipmaps = false;
      texture.minFilter = THREE.NearestFilter;
      texture.magFilter = THREE.NearestFilter;
      texture.wrapS = THREE.RepeatWrapping;
      texture.wrapT = THREE.RepeatWrapping;
      postFx.velocityPass.uniforms.blueNoiseTexture.value = texture;
      postFx.velocityPass.uniforms.blueNoiseSize.value.set(texture.image.width, texture.image.height);
    },
    undefined,
    (error) => {
      console.error(error);
      postFx.velocityPass.uniforms.blueNoiseTexture.value = postFx.fallbackBlueNoiseTexture;
      postFx.velocityPass.uniforms.blueNoiseSize.value.set(1, 1);
    },
  );
}

function projectionViewMatrix(target = new THREE.Matrix4()) {
  camera.updateMatrixWorld(true);
  camera.matrixWorldInverse.copy(camera.matrixWorld).invert();
  return target.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse);
}

function boneTextureSize(skeleton) {
  const rawSize = Math.sqrt(skeleton.bones.length * 4);
  return Math.max(4, Math.ceil(rawSize / 4) * 4);
}

function createPreviousBoneTexture(skeleton) {
  const size = boneTextureSize(skeleton);
  const data = new Float32Array(size * size * 4);
  const texture = new THREE.DataTexture(data, size, size, THREE.RGBAFormat, THREE.FloatType);
  texture.needsUpdate = true;
  return { data, texture };
}

function updateSkeletonBoneMatrices(mesh) {
  if (!mesh.isSkinnedMesh || !mesh.skeleton) {
    return null;
  }

  mesh.skeleton.update();
  return mesh.skeleton.boneMatrices;
}

function copyCurrentBonesToPrevious(entry) {
  if (!entry.mesh.isSkinnedMesh || !entry.previousBoneData) {
    return;
  }

  const currentBoneMatrices = updateSkeletonBoneMatrices(entry.mesh);
  if (!currentBoneMatrices) {
    return;
  }

  entry.previousBoneData.fill(0);
  entry.previousBoneData.set(currentBoneMatrices.subarray(0, entry.previousBoneData.length));
  entry.previousBoneTexture.needsUpdate = true;
}

function createVelocityMaterialEntry(mesh) {
  const previousBone = mesh.isSkinnedMesh && mesh.skeleton
    ? createPreviousBoneTexture(mesh.skeleton)
    : null;
  const baseMaterial = Array.isArray(mesh.material) ? mesh.material[0] : mesh.material;
  const material = new THREE.ShaderMaterial({
    alphaTest: 0.01,
    depthTest: true,
    depthWrite: true,
    fragmentShader: VelocityBufferShader.fragmentShader,
    name: `VelocityBuffer:${mesh.name || 'mesh'}`,
    side: baseMaterial?.side ?? THREE.FrontSide,
    uniforms: THREE.UniformsUtils.clone(VelocityBufferShader.uniforms),
    vertexShader: VelocityBufferShader.vertexShader,
  });

  material.uniforms.previousBoneTexture.value = previousBone?.texture || postFx.fallbackPreviousBoneTexture;
  material.uniforms.previousModelMatrix.value.copy(mesh.matrixWorld);
  return {
    material,
    mesh,
    previousBoneData: previousBone?.data || null,
    previousBoneTexture: previousBone?.texture || null,
    previousModelMatrix: new THREE.Matrix4().copy(mesh.matrixWorld),
  };
}

function registerVelocityMesh(mesh) {
  if (!postFx || !mesh.geometry?.attributes?.position) {
    return;
  }

  const entry = createVelocityMaterialEntry(mesh);
  postFx.velocityMaterials.push(entry);
}

function snapshotVelocityState() {
  if (!postFx) {
    return;
  }

  scene.updateMatrixWorld(true);
  projectionViewMatrix(postFx.velocityPreviousProjectionViewMatrix);

  postFx.velocityMaterials.forEach((entry) => {
    entry.previousModelMatrix.copy(entry.mesh.matrixWorld);
    copyCurrentBonesToPrevious(entry);
  });
}

function renderVelocityBuffer() {
  if (!postFx || state.postFx.motionMode !== MOTION_BLUR_MODES.velocity) {
    return;
  }

  scene.updateMatrixWorld(true);
  const currentProjectionViewMatrix = projectionViewMatrix();

  const previousRenderTarget = renderer.getRenderTarget();
  const previousBackground = scene.background;
  const previousClearColor = renderer.getClearColor(new THREE.Color());
  const previousClearAlpha = renderer.getClearAlpha();
  const restoreMaterials = [];

  postFx.velocityMaterials.forEach((entry) => {
    entry.material.uniforms.currentProjectionViewMatrix.value.copy(currentProjectionViewMatrix);
    entry.material.uniforms.previousProjectionViewMatrix.value.copy(postFx.velocityPreviousProjectionViewMatrix);
    entry.material.uniforms.previousModelMatrix.value.copy(entry.previousModelMatrix);
    if (entry.previousBoneTexture) {
      entry.material.uniforms.previousBoneTexture.value = entry.previousBoneTexture;
    }
    restoreMaterials.push([entry.mesh, entry.mesh.material]);
    entry.mesh.material = entry.material;
  });

  scene.background = null;
  renderer.setRenderTarget(postFx.velocityTarget);
  renderer.setClearColor(0x000000, 0);
  renderer.clear();
  renderer.render(scene, camera);

  restoreMaterials.forEach(([mesh, material]) => {
    mesh.material = material;
  });
  scene.background = previousBackground;
  renderer.setClearColor(previousClearColor, previousClearAlpha);
  renderer.setRenderTarget(previousRenderTarget);
}

function updateVelocityComposite(deltaTime) {
  if (!postFx) {
    return;
  }

  const size = renderer.getSize(new THREE.Vector2());
  postFx.velocityPass.uniforms.deltaTime.value = Math.max(0.001, deltaTime);
  postFx.velocityPass.uniforms.frame.value = renderer.info.render.frame % 65536;
  postFx.velocityPass.uniforms.texSize.value.copy(size);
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

function fixedShoulderArmDirection(armBoneName, forearmBoneName, shoulderPoint, elbowPoint) {
  const keypointDirection = pointDirection(shoulderPoint, elbowPoint);
  const bindDirection = getBindWorldDirection(armBoneName, forearmBoneName);

  if (!bindDirection) {
    return keypointDirection;
  }

  return blendDirections(
    bindDirection,
    keypointDirection,
    FIXED_SHOULDER_ARM_TARGET_WEIGHT,
  );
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
  const torsoMotion = computeSharedTorsoMotion(pose, {
    forwardTiltScale: TORSO_FORWARD_TILT_SCALE,
  });
  const headFaceResult = computeHeadFaceStrategy(frameData, {
    mode: avatarState.faceMode,
    faceCalibration: null,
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

  setBoneTowardDirection('LeftArm', 'LeftForeArm', fixedShoulderArmDirection(
    'LeftArm',
    'LeftForeArm',
    leftShoulder,
    correctedLeftArm.elbow,
  ), {
    smoothing: boneSmoothing,
  });
  setBoneTowardDirection('RightArm', 'RightForeArm', fixedShoulderArmDirection(
    'RightArm',
    'RightForeArm',
    rightShoulder,
    correctedRightArm.elbow,
  ), {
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

function showBindPose() {
  stopPlayback();
  resetPose();
  scene.updateMatrixWorld(true);
  state.currentFrameIndex = 0;
  elements.frameRange.value = '0';
  elements.frameNumber.value = '0';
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
  elements.lightingSoft.addEventListener('click', () => {
    applyLightingPreset(lightingRig, renderer, 'soft');
    updatePostFxStatus();
  });
  elements.lightingAvaturn.addEventListener('click', () => {
    applyLightingPreset(lightingRig, renderer, 'avaturn');
    updatePostFxStatus();
  });
  elements.lightingMatch.addEventListener('click', () => {
    applyLightingPreset(lightingRig, renderer, 'avaturnMatch');
    updatePostFxStatus();
  });
  elements.materialFxOn.addEventListener('click', () =>
    applyMaterialFx({ enabled: true }));
  elements.materialFxOff.addEventListener('click', () =>
    applyMaterialFx({ enabled: false }));
  elements.materialAvaturn.addEventListener('click', () =>
    applyMaterialFx({ enabled: true, mode: MATERIAL_MODES.avaturn }));
  elements.materialOriginal.addEventListener('click', () =>
    applyMaterialFx({ enabled: true, mode: MATERIAL_MODES.original }));
  elements.avaturnMatch.addEventListener('click', applyAvaturnMatchPreset);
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

function materialName(material) {
  return String(material?.name || '').toLowerCase();
}

function materialKind(material) {
  const name = materialName(material);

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

function rememberOriginalMaterial(material) {
  if (!material || materialSnapshots.has(material)) {
    return;
  }

  materialSnapshots.set(material, {
    customProgramCacheKey: material.customProgramCacheKey,
    emissive: material.emissive?.clone?.(),
    emissiveIntensity: material.emissiveIntensity,
    envMapIntensity: material.envMapIntensity,
    flatShading: material.flatShading,
    metalness: material.metalness,
    onBeforeCompile: material.onBeforeCompile,
    roughness: material.roughness,
  });
}

function restoreOriginalMaterial(material) {
  const snapshot = materialSnapshots.get(material);
  if (!snapshot) {
    return;
  }

  if ('envMapIntensity' in material) {
    material.envMapIntensity = snapshot.envMapIntensity;
  }
  if ('flatShading' in material) {
    material.flatShading = snapshot.flatShading;
  }
  if ('roughness' in material) {
    material.roughness = snapshot.roughness;
  }
  if ('metalness' in material) {
    material.metalness = snapshot.metalness;
  }
  if (material.emissive && snapshot.emissive) {
    material.emissive.copy(snapshot.emissive);
  }
  if ('emissiveIntensity' in material) {
    material.emissiveIntensity = snapshot.emissiveIntensity;
  }

  material.onBeforeCompile = snapshot.onBeforeCompile;
  material.customProgramCacheKey = snapshot.customProgramCacheKey;
  material.needsUpdate = true;
}

function suppressUnmappedEmissive(material) {
  if (!material.emissive || material.emissiveMap) {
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

function applyAvaturnAlbedoPatch(material) {
  const originalOnBeforeCompile = materialSnapshots.get(material)?.onBeforeCompile;
  const originalCacheKey = materialSnapshots.get(material)?.customProgramCacheKey;

  material.onBeforeCompile = (shader, rendererInstance) => {
    if (typeof originalOnBeforeCompile === 'function') {
      originalOnBeforeCompile.call(material, shader, rendererInstance);
    }

    if (shader.fragmentShader.includes('AVATURN_ALBEDO_MATCH')) {
      return;
    }

    shader.fragmentShader = shader.fragmentShader.replace(
      '#include <map_fragment>',
      `#include <map_fragment>
      // AVATURN_ALBEDO_MATCH
      diffuseColor.rgb = ((diffuseColor.rgb - 0.5) * ${(
        1 + AVATURN_ALBEDO_CONTRAST
      ).toFixed(2)}) + 0.5 + ${AVATURN_ALBEDO_BRIGHTNESS.toFixed(2)};
      diffuseColor.rgb = clamp(diffuseColor.rgb, 0.0, 1.0);`,
    );
  };
  material.customProgramCacheKey = () =>
    `avaturn-material:${AVATURN_ALBEDO_BRIGHTNESS}:${AVATURN_ALBEDO_CONTRAST}:${
      typeof originalCacheKey === 'function' ? originalCacheKey.call(material) : ''
    }`;
}

function applyAvaturnMaterial(material) {
  rememberOriginalMaterial(material);
  const kind = materialKind(material);

  if ('envMapIntensity' in material) {
    material.envMapIntensity = 1;
  }
  if ('flatShading' in material) {
    material.flatShading = false;
  }
  if ('roughness' in material) {
    material.roughness = kind === 'hair' ? 0.85 : 0.9;
  }
  if ('metalness' in material) {
    material.metalness = kind === 'hair' ? 0.15 : 0;
  }

  suppressUnmappedEmissive(material);
  applyAvaturnAlbedoPatch(material);
  material.needsUpdate = true;
}

function applyMaterialSettings(mesh) {
  const materials = Array.isArray(mesh.material) ? mesh.material : [mesh.material];

  materials.filter(Boolean).forEach((material) => {
    rememberOriginalMaterial(material);

    if (!state.materialFx.enabled || state.materialFx.mode === MATERIAL_MODES.original) {
      restoreOriginalMaterial(material);
      suppressUnmappedEmissive(material);
    } else {
      applyAvaturnMaterial(material);
    }
  });
}

function applyMaterialSettingsToAvatar() {
  avatarMeshes.forEach((mesh) => applyMaterialSettings(mesh));
  renderMaterialStatus();
}

function renderMaterialStatus() {
  const enabled = state.materialFx.enabled;
  const mode = enabled ? state.materialFx.mode : MATERIAL_MODES.original;

  setButtonActive(elements.materialFxOn, enabled);
  setButtonActive(elements.materialFxOff, !enabled);
  setButtonActive(elements.materialAvaturn, enabled && mode === MATERIAL_MODES.avaturn);
  setButtonActive(elements.materialOriginal, !enabled || mode === MATERIAL_MODES.original);
  elements.materialStatus.textContent = `${mode === MATERIAL_MODES.avaturn ? 'Avaturn Material' : 'Original Material'} FX ${enabled ? 'ON' : 'OFF'}`;
  if (postFx) {
    updatePostFxStatus();
  }
}

function applyMaterialFx(nextValues = {}) {
  state.materialFx = {
    ...state.materialFx,
    ...nextValues,
  };
  applyMaterialSettingsToAvatar();
}

function logMaterialSummary() {
  const rows = [];
  avatarMeshes.forEach((mesh) => {
    const materials = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
    materials.filter(Boolean).forEach((material) => {
      rows.push({
        envMapIntensity: material.envMapIntensity,
        kind: materialKind(material),
        material: material.name || '(unnamed)',
        mesh: mesh.name || '(unnamed)',
        metalness: material.metalness,
        roughness: material.roughness,
      });
    });
  });
  console.table(rows);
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
        avatarMeshes.add(child);
        registerVelocityMesh(child);
        child.castShadow = true;
        child.frustumCulled = false;
        if (child.morphTargetDictionary && rememberMorphMesh) {
          rememberMorphMesh(child);
        }
        applyMaterialSettings(child);
      }
    });
    logMaterialSummary();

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
    snapshotVelocityState();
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
  postFx?.velocityTarget.setSize(width, height);
}

window.addEventListener('resize', onResize);

function animate() {
  const now = performance.now();
  const deltaTime = (now - previousFrameTime) / 1000;
  previousFrameTime = now;

  controls.update();
  updateVelocityComposite(deltaTime);

  if (state.postFx.enabled) {
    try {
      renderVelocityBuffer();
      state.velocityErrorMessage = '';
    } catch (error) {
      if (state.velocityErrorMessage !== error.message) {
        console.error(error);
        state.velocityErrorMessage = error.message;
        setStatus(`Velocity buffer error: ${error.message}`);
      }
    }
    postFx.composer.render();
  } else {
    renderer.render(scene, camera);
  }

  snapshotVelocityState();
  window.requestAnimationFrame(animate);
}

postFx = createPostProcessing();
applyAvaturnMatchPreset();
applyPostFxState({ enabled: false });
loadLutTexture();
loadBlueNoiseTexture();
loadAvaturnEnvironment();
setupEvents();
applyCameraView(DEFAULT_CAMERA_VIEW);
renderSelectedWords();
renderSentenceMeta();
loadDictionary().catch((error) => {
  console.error(error);
  elements.dictionaryStats.textContent = error.message;
  setStatus(error.message);
});
animate();
