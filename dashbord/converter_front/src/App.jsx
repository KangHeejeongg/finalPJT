import { useCallback, useEffect, useRef, useState } from 'react';
import { useCamera } from './hooks/useCamera';
import { useHolistic } from './hooks/useHolistic';
import RawPanel from './components/panels/RawPanel';
import MediaPipePanel from './components/panels/MediaPipePanel';
import OpenPosePanel from './components/panels/OpenPosePanel';
import RecordedVideoPanel from './components/panels/RecordedVideoPanel';
import InferenceResultPanel from './components/panels/InferenceResultPanel';
import Header from './components/ui/Header';
import RecordingControls from './components/ui/RecordingControls';
import { extractErrorMessage, extractNetworkErrorMessage } from './utils/apiError';

const API_URL = 'http://localhost:8080/api/keypoint/record';
const INFERENCE_API_URL = 'http://localhost:8080/api/inference/record';
const RECORD_FPS = 30;
const VIDEO_W = 640;
const VIDEO_H = 360;

/**
 * 상태 머신
 *   idle → recording → processing → processed → sending → done
 *   processed / done → recording (재녹화)
 */
export default function App() {
  const videoElRef = useRef(null);         // 라이브 카메라 video 엘리먼트
  const recordedVideoRef = useRef(null);   // 녹화 후 처리용 video 엘리먼트

  const { videoRefCallback, streamRef } = useCamera();
  const { initHolistic, processVideo, isModelReady } = useHolistic();

  const [phase, setPhase] = useState('idle');
  const [progress, setProgress] = useState({ current: 0, total: 0 });
  const [mpFrames, setMpFrames] = useState(null);    // MediaPipe results[]
  const [serverFrames, setServerFrames] = useState(null);
  const [blobUrl, setBlobUrl] = useState(null);
  const [error, setError] = useState(null);

  const [inferState, setInferState] = useState('idle'); // 'idle' | 'inferring' | 'done' | 'error'
  const [inferResult, setInferResult] = useState(null);
  const [inferError, setInferError] = useState(null);

  const mediaRecorderRef = useRef(null);
  const chunksRef = useRef([]);
  const recordStartRef = useRef(0);

  // 앱 로드 시 Holistic 모델 워밍업
  useEffect(() => { initHolistic(); }, [initHolistic]);

  const combinedRef = useCallback((el) => {
    videoElRef.current = el;
    videoRefCallback(el);
  }, [videoRefCallback]);

  // ── 녹화 시작 ──────────────────────────────────────────
  const startRecording = useCallback(() => {
    const stream = streamRef.current;
    if (!stream) return;

    // 이전 녹화 blob URL 정리
    if (recordedVideoRef.current?.src) {
      URL.revokeObjectURL(recordedVideoRef.current.src);
      recordedVideoRef.current = null;
    }
    setBlobUrl(null);

    chunksRef.current = [];
    const mimeType = MediaRecorder.isTypeSupported('video/webm;codecs=vp9')
      ? 'video/webm;codecs=vp9'
      : 'video/webm';

    const mr = new MediaRecorder(stream, { mimeType });
    mr.ondataavailable = e => { if (e.data.size > 0) chunksRef.current.push(e.data); };
    mr.start(100);
    mediaRecorderRef.current = mr;
    recordStartRef.current = Date.now();

    setPhase('recording');
    setMpFrames(null);
    setServerFrames(null);
    setError(null);
    setInferState('idle');
    setInferResult(null);
    setInferError(null);
  }, [streamRef]);

  // ── 녹화 종료 → MediaPipe 처리 ────────────────────────
  const stopRecording = useCallback(async () => {
    const mr = mediaRecorderRef.current;
    if (!mr || mr.state === 'inactive') return;

    const durationMs = Date.now() - recordStartRef.current;
    const totalFrames = Math.max(1, Math.round((durationMs / 1000) * RECORD_FPS));

    setPhase('processing');
    setProgress({ current: 0, total: totalFrames });

    // MediaRecorder 정지 → blob 수집
    const blob = await new Promise(resolve => {
      mr.onstop = () => resolve(new Blob(chunksRef.current, { type: 'video/webm' }));
      mr.stop();
    });

    // blob → video 엘리먼트 로드
    const url = URL.createObjectURL(blob);
    setBlobUrl(url);
    const videoEl = document.createElement('video');
    videoEl.src = url;
    videoEl.muted = true;
    videoEl.playsInline = true;

    await new Promise((resolve, reject) => {
      videoEl.onloadeddata = resolve;
      videoEl.onerror = () => reject(new Error('비디오 로드 실패'));
      videoEl.load();
    });

    recordedVideoRef.current = videoEl;

    // MediaPipe 일괄 처리
    try {
      const results = await processVideo(
        videoEl,
        RECORD_FPS,
        totalFrames,
        (current, total) => setProgress({ current, total }),
      );
      setMpFrames(results);
      setPhase('processed');
    } catch (err) {
      console.error('MediaPipe 처리 실패:', err);
      setError(err.message);
      setPhase('idle');
    }
  }, [processVideo]);

  // ── AI 추론 ───────────────────────────────────────────
  const sendForInference = useCallback(async () => {
    if (!mpFrames?.length) return;
    setInferState('inferring');
    setInferError(null);
    setInferResult(null);

    const frames = mpFrames.map(res => ({
      poseLandmarks:      res.poseLandmarks      ?? [],
      leftHandLandmarks:  res.leftHandLandmarks  ?? [],
      rightHandLandmarks: res.rightHandLandmarks ?? [],
      faceLandmarks:      res.faceLandmarks      ?? [],
      videoWidth:  VIDEO_W,
      videoHeight: VIDEO_H,
    }));

    try {
      const res = await fetch(INFERENCE_API_URL, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ frames }),
      });
      if (!res.ok) throw new Error(await extractErrorMessage(res));
      const data = await res.json();
      setInferResult(data);
      setInferState('done');
    } catch (err) {
      console.error('AI 추론 실패:', err);
      setInferError(extractNetworkErrorMessage(err));
      setInferState('error');
    }
  }, [mpFrames]);

  // ── 서버 전송 ──────────────────────────────────────────
  const sendFrames = useCallback(async () => {
    if (!mpFrames?.length) return;
    setPhase('sending');
    setError(null);

    const frames = mpFrames.map(res => ({
      poseLandmarks:      res.poseLandmarks      ?? [],
      leftHandLandmarks:  res.leftHandLandmarks  ?? [],
      rightHandLandmarks: res.rightHandLandmarks ?? [],
      faceLandmarks:      res.faceLandmarks      ?? [],
      videoWidth:  VIDEO_W,
      videoHeight: VIDEO_H,
    }));

    try {
      const res = await fetch(API_URL, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ frames }),
      });
      if (!res.ok) throw new Error(await extractErrorMessage(res));
      const data = await res.json();
      setServerFrames(data.frames);
      setPhase('done');
    } catch (err) {
      console.error('전송 실패:', err);
      setError(extractNetworkErrorMessage(err));
      setPhase('processed');
    }
  }, [mpFrames]);

  return (
    <div className="app">
      <video ref={combinedRef} style={{ position: 'absolute', width: 0, height: 0, opacity: 0, pointerEvents: 'none' }} autoPlay playsInline muted />
      <Header isModelReady={isModelReady} />
      <RecordingControls
        phase={phase}
        progress={progress}
        error={error}
        onStart={startRecording}
        onStop={stopRecording}
        onSend={sendFrames}
        inferState={inferState}
        onInfer={sendForInference}
      />
      <main className="panels">
        <RawPanel videoElRef={videoElRef} isRecording={phase === 'recording'} />
        <MediaPipePanel
          videoRef={recordedVideoRef}
          frames={mpFrames}
          fps={RECORD_FPS}
          isProcessing={phase === 'processing'}
          progress={progress}
        />
        <OpenPosePanel
          isServerData={phase === 'done' && !!serverFrames?.length}
          serverFrames={serverFrames}
        />
        <RecordedVideoPanel blobUrl={blobUrl} />
        <InferenceResultPanel
          inferState={inferState}
          inferResult={inferResult}
          inferError={inferError}
        />
      </main>
    </div>
  );
}
