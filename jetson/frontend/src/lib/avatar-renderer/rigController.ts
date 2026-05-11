import * as THREE from 'three';

export type MorphMesh = THREE.Mesh & {
  morphTargetDictionary?: Record<string, number>;
  morphTargetInfluences?: number[];
};

export type AvatarRigState = {
  bindRotations: Map<string, THREE.Quaternion>;
  bones: Map<string, THREE.Bone>;
  morphMeshes: MorphMesh[];
  morphValues: Record<string, number>;
  supportedMorphNames: Set<string>;
};

export type ApplyBoneQuaternion = (
  name: string,
  targetQuaternion: THREE.Quaternion,
  smoothing?: number,
) => void;

export const createRigController = (avatarState: AvatarRigState) => {
  const rememberBone = (bone: THREE.Bone) => {
    avatarState.bones.set(bone.name, bone);
    avatarState.bindRotations.set(bone.name, bone.quaternion.clone());
  };

  const applyBoneQuaternion: ApplyBoneQuaternion = (name, targetQuaternion, smoothing = 1) => {
    const bone = avatarState.bones.get(name);

    if (!bone) {
      return;
    }

    if (smoothing < 1) {
      bone.quaternion.slerp(targetQuaternion, smoothing);
      return;
    }

    bone.quaternion.copy(targetQuaternion);
  };

  const setBoneRotation = (name: string, rotation: THREE.Euler, smoothing = 1) => {
    const bindRotation = avatarState.bindRotations.get(name);

    if (!bindRotation) {
      return;
    }

    const offset = new THREE.Quaternion().setFromEuler(rotation);
    const targetQuaternion = bindRotation.clone().multiply(offset);
    applyBoneQuaternion(name, targetQuaternion, smoothing);
  };

  const setMorphValue = (name: string, value: number, smoothing = 1) => {
    const currentValue = avatarState.morphValues[name] ?? 0;
    const nextValue = smoothing < 1
      ? THREE.MathUtils.lerp(currentValue, value, smoothing)
      : value;

    avatarState.morphValues[name] = nextValue;

    avatarState.morphMeshes.forEach((mesh) => {
      const targetIndex = mesh.morphTargetDictionary?.[name];

      if (targetIndex === undefined || !mesh.morphTargetInfluences) {
        return;
      }

      mesh.morphTargetInfluences[targetIndex] = nextValue;
    });
  };

  const applyMorphMap = (morphs: Record<string, number> | null | undefined, smoothing = 1) => {
    if (!morphs) {
      return;
    }

    Object.entries(morphs).forEach(([name, value]) => {
      if (avatarState.supportedMorphNames.size && !avatarState.supportedMorphNames.has(name)) {
        return;
      }

      setMorphValue(name, value, smoothing);
    });
  };

  const resetPose = () => {
    avatarState.bindRotations.forEach((quaternion, name) => {
      const bone = avatarState.bones.get(name);

      if (bone) {
        bone.quaternion.copy(quaternion);
      }
    });

    Object.keys(avatarState.morphValues).forEach((name) => {
      setMorphValue(name, 0);
    });
  };

  return {
    applyBoneQuaternion,
    applyMorphMap,
    rememberBone,
    resetPose,
    setBoneRotation,
    setMorphValue,
  };
};
