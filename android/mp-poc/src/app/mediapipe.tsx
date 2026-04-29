import React, { useCallback, useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Camera, useCameraDevice, useCameraPermission } from 'react-native-vision-camera';
import {
  Delegate,
  RunningMode,
  useFaceLandmarkDetection,
  usePoseDetection,
  type DetectionError,
  type Dims,
  type FaceLandmarkDetectionResultBundle,
  type FaceLandmarkerResult,
  type FrameProcessInfo,
  type PoseDetectionResultBundle,
  type PoseLandmarkerResult,
  type ViewCoordinator,
} from 'react-native-mediapipe';

import { FaceOverlay } from '@/components/mediapipe/face-overlay';
import { PoseOverlay } from '@/components/mediapipe/pose-overlay';

const POSE_MODEL_URL = 'pose_landmarker_lite.task';
const FACE_MODEL_URL = 'face_landmarker.task';

type Mode = 'pose' | 'face';

interface PoseState {
  result: PoseLandmarkerResult;
  viewCoordinator: ViewCoordinator;
  frameInfo: FrameProcessInfo;
}

interface FaceState {
  result: FaceLandmarkerResult;
  viewSize: Dims;
  mirrored: boolean;
  frameWidth: number;
  frameHeight: number;
}

export default function MediaPipeScreen() {
  const { hasPermission, requestPermission } = useCameraPermission();
  const device = useCameraDevice('front');

  const [mode, setMode] = useState<Mode>('pose');
  const [viewSize, setViewSize] = useState({ width: 1, height: 1 });
  const [poseState, setPoseState] = useState<PoseState | null>(null);
  const [faceState, setFaceState] = useState<FaceState | null>(null);

  // ── Pose callbacks ──────────────────────────────────────────────────────────
  const onPoseResults = useCallback(
    (bundle: PoseDetectionResultBundle, vc: ViewCoordinator) => {
      const first = bundle.results[0];
      if (!first) return;
      setPoseState({ result: first, viewCoordinator: vc, frameInfo: bundle });
    },
    []
  );
  const onPoseError = useCallback((err: DetectionError) => {
    console.error('[Pose]', err);
  }, []);

  const poseSolution = usePoseDetection(
    { onResults: onPoseResults, onError: onPoseError },
    RunningMode.LIVE_STREAM,
    POSE_MODEL_URL,
    { delegate: Delegate.CPU, mirrorMode: 'mirror-front-only', fpsMode: 20 }
  );

  // ── Face callbacks ──────────────────────────────────────────────────────────
  const onFaceResults = useCallback(
    (bundle: FaceLandmarkDetectionResultBundle, vs: Dims, mir: boolean) => {
      const first = bundle.results[0];
      if (!first) return;
      setFaceState({
        result: first,
        viewSize: vs,
        mirrored: mir,
        frameWidth: bundle.inputImageWidth,
        frameHeight: bundle.inputImageHeight,
      });
    },
    []
  );
  const onFaceError = useCallback((err: DetectionError) => {
    console.error('[Face]', err);
  }, []);

  const faceSolution = useFaceLandmarkDetection(
    onFaceResults,
    onFaceError,
    RunningMode.LIVE_STREAM,
    FACE_MODEL_URL,
    { delegate: Delegate.CPU, mirrorMode: 'mirror-front-only' }
  );

  // ── Camera event handlers → both solutions ──────────────────────────────────
  useEffect(() => {
    if (device) {
      poseSolution.cameraDeviceChangeHandler(device);
      faceSolution.cameraDeviceChangeHandler(device);
    }
  }, [device]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleLayout = useCallback(
    (e: { nativeEvent: { layout: { width: number; height: number } } }) => {
      const { width, height } = e.nativeEvent.layout;
      setViewSize({ width, height });
      poseSolution.cameraViewLayoutChangeHandler(e as any);
      faceSolution.cameraViewLayoutChangeHandler(e as any);
    },
    [poseSolution, faceSolution]
  );

  const handleOrientation = useCallback(
    (o: any) => {
      poseSolution.cameraOrientationChangedHandler(o);
      faceSolution.cameraOrientationChangedHandler(o);
    },
    [poseSolution, faceSolution]
  );

  if (!hasPermission) {
    return (
      <SafeAreaView style={styles.center}>
        <Text style={styles.permissionText}>카메라 권한이 필요합니다</Text>
        <Pressable style={styles.permissionBtn} onPress={requestPermission}>
          <Text style={styles.permissionBtnText}>권한 허용</Text>
        </Pressable>
      </SafeAreaView>
    );
  }

  if (!device) {
    return (
      <SafeAreaView style={styles.center}>
        <Text style={styles.permissionText}>카메라를 찾을 수 없습니다</Text>
      </SafeAreaView>
    );
  }

  const activeFrameProcessor =
    mode === 'pose' ? poseSolution.frameProcessor : faceSolution.frameProcessor;

  return (
    <View style={styles.container}>
      {/* Camera */}
      <Camera
        style={StyleSheet.absoluteFill}
        device={device}
        isActive={true}
        pixelFormat="rgb"
        resizeMode="cover"
        frameProcessor={activeFrameProcessor}
        onLayout={handleLayout}
        onOutputOrientationChanged={handleOrientation}
      />

      {/* Overlays */}
      {mode === 'pose' && poseState && (
        <PoseOverlay
          result={poseState.result}
          viewCoordinator={poseState.viewCoordinator}
          frameInfo={poseState.frameInfo}
          width={viewSize.width}
          height={viewSize.height}
        />
      )}
      {mode === 'face' && faceState && (
        <FaceOverlay
          result={faceState.result}
          viewSize={faceState.viewSize}
          mirrored={faceState.mirrored}
          frameWidth={faceState.frameWidth}
          frameHeight={faceState.frameHeight}
          width={viewSize.width}
          height={viewSize.height}
        />
      )}

      {/* Mode selector */}
      <SafeAreaView edges={['bottom']} style={styles.controls}>
        <View style={styles.modeRow}>
          <ModeButton label="POSE" active={mode === 'pose'} onPress={() => setMode('pose')} />
          <ModeButton label="FACE" active={mode === 'face'} onPress={() => setMode('face')} />
          <ModeButton label="HANDS" active={false} disabled onPress={() => {}} />
        </View>
        <Text style={styles.note}>
          {mode === 'pose' && '전신 33개 관절 · Pose Landmarker Lite'}
          {mode === 'face' && '얼굴 478개 포인트 · Face Landmarker'}
        </Text>
      </SafeAreaView>
    </View>
  );
}

function ModeButton({
  label,
  active,
  disabled,
  onPress,
}: {
  label: string;
  active: boolean;
  disabled?: boolean;
  onPress: () => void;
}) {
  return (
    <Pressable
      onPress={onPress}
      disabled={disabled}
      style={[styles.modeBtn, active && styles.modeBtnActive, disabled && styles.modeBtnDisabled]}
    >
      <Text style={[styles.modeBtnText, active && styles.modeBtnTextActive, disabled && styles.modeBtnTextDisabled]}>
        {label}
      </Text>
      {disabled && <Text style={styles.comingSoon}>준비중</Text>}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#000' },
  center: { flex: 1, justifyContent: 'center', alignItems: 'center', backgroundColor: '#000' },
  permissionText: { color: '#fff', fontSize: 16, marginBottom: 20 },
  permissionBtn: { backgroundColor: '#208AEF', paddingHorizontal: 24, paddingVertical: 12, borderRadius: 8 },
  permissionBtnText: { color: '#fff', fontWeight: '600', fontSize: 15 },
  controls: {
    position: 'absolute',
    bottom: 0,
    left: 0,
    right: 0,
    alignItems: 'center',
    paddingBottom: 12,
    paddingHorizontal: 16,
    gap: 8,
  },
  modeRow: {
    flexDirection: 'row',
    gap: 10,
    backgroundColor: 'rgba(0,0,0,0.55)',
    borderRadius: 14,
    padding: 6,
  },
  modeBtn: {
    paddingHorizontal: 22,
    paddingVertical: 10,
    borderRadius: 10,
    alignItems: 'center',
    minWidth: 90,
  },
  modeBtnActive: { backgroundColor: '#208AEF' },
  modeBtnDisabled: { opacity: 0.4 },
  modeBtnText: { color: '#ccc', fontWeight: '600', fontSize: 14 },
  modeBtnTextActive: { color: '#fff' },
  modeBtnTextDisabled: { color: '#888' },
  comingSoon: { color: '#888', fontSize: 9, marginTop: 2 },
  note: { color: 'rgba(255,255,255,0.7)', fontSize: 11 },
});
