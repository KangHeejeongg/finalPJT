import { useEffect, useRef } from 'react';
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';

import type { ViewerFrame } from '@/lib/avatar-renderer/avatarTypes';
import {
  computeCorrectedArmPoints,
  computeSharedTorsoMotion,
  createHandRigAppliers,
  getKeypoint3D,
  pointDirection,
} from '@/lib/avatar-renderer/bodyMotion';
import { computeHeadFaceStrategy, DEFAULT_FACE_MODE } from '@/lib/avatar-renderer/headFaceStrategies';
import { type AvatarRigState, createRigController, type MorphMesh } from '@/lib/avatar-renderer/rigController';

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

const MODEL_URL = '/models/model.glb';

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

const createAvatarState = (): AvatarRigState => ({
  bindRotations: new Map(),
  bones: new Map(),
  morphMeshes: [],
  morphValues: createMorphValues(),
  supportedMorphNames: new Set(),
});

const isMorphMesh = (object: THREE.Object3D): object is MorphMesh => (
  object instanceof THREE.Mesh &&
  Boolean(object.morphTargetDictionary) &&
  Boolean(object.morphTargetInfluences)
);

const disposeMaterial = (material: THREE.Material | THREE.Material[]) => {
  if (Array.isArray(material)) {
    material.forEach((item) => item.dispose());
    return;
  }

  material.dispose();
};

const disposeObjectTree = (object: THREE.Object3D) => {
  object.traverse((child) => {
    if (!(child instanceof THREE.Mesh)) {
      return;
    }

    child.geometry.dispose();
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

const createThreeRuntime = (container: HTMLDivElement, onReady?: () => void): RendererRuntime => {
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(35, 1, 0.1, 100);
  const renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true });
  const controls = new OrbitControls(camera, renderer.domElement);
  const loader = new GLTFLoader();
  const avatarState = createAvatarState();
  const {
    applyBoneQuaternion,
    applyMorphMap,
    rememberBone,
    resetPose,
    setBoneRotation,
  } = createRigController(avatarState);

  let animationFrame: number | null = null;
  let disposed = false;
  let modelRoot: THREE.Object3D | null = null;
  let modelLoaded = false;
  let pendingFrame: PendingFrame | null = null;

  camera.position.set(0, 1.5, 1.65);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  container.appendChild(renderer.domElement);
  setRendererSize(container, camera, renderer);

  controls.target.set(0, 1.45, 0);
  controls.enableDamping = true;
  controls.enablePan = false;

  scene.add(new THREE.AmbientLight('#ffffff', 1.8));

  const keyLight = new THREE.DirectionalLight('#fff7ed', 2.8);
  keyLight.position.set(3, 5, 3);
  scene.add(keyLight);

  const rimLight = new THREE.DirectionalLight('#bfdbfe', 1.6);
  rimLight.position.set(-3, 2, -2);
  scene.add(rimLight);

  const floor = new THREE.Mesh(
    new THREE.CircleGeometry(3.5, 48),
    new THREE.MeshStandardMaterial({
      color: '#0f172a',
      metalness: 0.02,
      roughness: 0.92,
      transparent: true,
      opacity: 0.18,
    }),
  );
  floor.rotation.x = -Math.PI / 2;
  floor.position.y = -0.03;
  scene.add(floor);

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

  const applyHeadPose = (headPose: ReturnType<typeof computeHeadFaceStrategy>['headPose'], smoothing = 1) => {
    setBoneRotation(
      'Neck',
      new THREE.Euler(headPose.neckPitch, headPose.neckYaw, headPose.neckRoll),
      smoothing,
    );
    setBoneRotation(
      'Head',
      new THREE.Euler(headPose.headPitch, headPose.headYaw, headPose.headRoll),
      smoothing,
    );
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
    const targetQuaternion = offset.multiply(bindRotation.clone());

    applyBoneQuaternion(boneName, targetQuaternion, smoothing);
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

  const applyFrameData = (frame: ViewerFrame, frameIndex: number) => {
    if (!modelLoaded) {
      pendingFrame = { frame, frameIndex };
      return;
    }

    const pose = frame.people.pose_keypoints_3d;
    const leftHand = frame.people.hand_left_keypoints_3d;
    const rightHand = frame.people.hand_right_keypoints_3d;

    resetPose();
    scene.updateMatrixWorld(true);

    const leftShoulder = getKeypoint3D(pose, 5);
    const leftElbow = getKeypoint3D(pose, 6);
    const leftWrist = getKeypoint3D(pose, 7);
    const rightShoulder = getKeypoint3D(pose, 2);
    const rightElbow = getKeypoint3D(pose, 3);
    const rightWrist = getKeypoint3D(pose, 4);
    const correctedLeftArm = computeCorrectedArmPoints(
      frame,
      'left',
      leftElbow,
      leftWrist,
      { correctionProfile: false, sequence: null },
    );
    const correctedRightArm = computeCorrectedArmPoints(
      frame,
      'right',
      rightElbow,
      rightWrist,
      { correctionProfile: false, sequence: null },
    );
    const torsoMotion = computeSharedTorsoMotion(pose);
    const headFaceResult = computeHeadFaceStrategy(frame, {
      faceCalibration: null,
      mode: DEFAULT_FACE_MODE,
    });

    setBoneTowardDirection('Spine1', 'Spine2', torsoMotion.spine1Direction, {
      bindBlend: torsoMotion.spine1BindBlend,
    });
    scene.updateMatrixWorld(true);

    setBoneTowardDirection('Spine2', 'Neck', torsoMotion.spine2Direction, {
      bindBlend: torsoMotion.spine2BindBlend,
    });
    scene.updateMatrixWorld(true);

    applyHeadPose(headFaceResult.headPose);
    scene.updateMatrixWorld(true);

    setBoneTowardDirection('LeftShoulder', 'LeftArm', torsoMotion.leftShoulderDirection, {
      bindBlend: torsoMotion.shoulderBindBlend,
    });
    setBoneTowardDirection('RightShoulder', 'RightArm', torsoMotion.rightShoulderDirection, {
      bindBlend: torsoMotion.shoulderBindBlend,
    });
    scene.updateMatrixWorld(true);

    setBoneTowardDirection('LeftArm', 'LeftForeArm', pointDirection(leftShoulder, correctedLeftArm.elbow));
    setBoneTowardDirection('RightArm', 'RightForeArm', pointDirection(rightShoulder, correctedRightArm.elbow));
    scene.updateMatrixWorld(true);

    setBoneTowardDirection('LeftForeArm', 'LeftHand', pointDirection(correctedLeftArm.elbow, correctedLeftArm.wrist));
    setBoneTowardDirection('RightForeArm', 'RightHand', pointDirection(correctedRightArm.elbow, correctedRightArm.wrist));
    scene.updateMatrixWorld(true);

    setHandOrientationFromFrame(
      'Left',
      getKeypoint3D(leftHand, 0),
      getKeypoint3D(leftHand, 5),
      getKeypoint3D(leftHand, 9),
      getKeypoint3D(leftHand, 13),
    );
    setHandOrientationFromFrame(
      'Right',
      getKeypoint3D(rightHand, 0),
      getKeypoint3D(rightHand, 5),
      getKeypoint3D(rightHand, 9),
      getKeypoint3D(rightHand, 13),
    );
    scene.updateMatrixWorld(true);

    applyFingerChainsFromFrame('Left', leftHand);
    applyFingerChainsFromFrame('Right', rightHand);
    applyMorphMap(headFaceResult.morphs);
  };

  loader.load(
    MODEL_URL,
    (gltf) => {
      if (disposed) {
        disposeObjectTree(gltf.scene);
        return;
      }

      modelRoot = gltf.scene;
      modelRoot.position.set(0, 0, 0);
      modelRoot.traverse((object) => {
        if (object instanceof THREE.Bone) {
          rememberBone(object);
        }

        if (isMorphMesh(object)) {
          avatarState.morphMeshes.push(object);
          Object.keys(object.morphTargetDictionary ?? {}).forEach((name) => {
            avatarState.supportedMorphNames.add(name);
          });
        }
      });
      scene.add(modelRoot);
      scene.updateMatrixWorld(true);
      modelLoaded = true;

      if (pendingFrame) {
        applyFrameData(pendingFrame.frame, pendingFrame.frameIndex);
        pendingFrame = null;
      }

      onReady?.();
    },
    undefined,
    (error) => {
      console.error('Failed to load avatar model.', error);
    },
  );

  animationFrame = window.requestAnimationFrame(renderLoop);

  return {
    applyFrameData,
    dispose: () => {
      disposed = true;
      resizeObserver.disconnect();

      if (animationFrame !== null) {
        window.cancelAnimationFrame(animationFrame);
      }

      controls.dispose();
      disposeObjectTree(scene);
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
