import { useCallback, useEffect, useRef, useState } from 'react';
import { useCamera } from '../hooks/useCamera';
import RawPanel from '../components/panels/RawPanel';
import MediaPipePanel from '../components/panels/MediaPipePanel';
import OpenPosePanel from '../components/panels/OpenPosePanel';
import RecordedVideoPanel from '../components/panels/RecordedVideoPanel';
import InferenceResultPanel from '../components/panels/InferenceResultPanel';
import RecordingControls from '../components/ui/RecordingControls';
import { extractErrorMessage, extractNetworkErrorMessage } from '../utils/apiError';

const API_URL = 'http://localhost:8080/api/keypoint/record';
const INFERENCE_API_URL = 'http://localhost:8080/api/inference/record';
const RECORD_FPS = 30;
const VIDEO_W = 640;
const VIDEO_H = 360;

export default function RecorderPage({ holistic }) {
  const videoElRef = useRef(null);
  const recordedVideoRef = useRef(null);

  const { videoRefCallback, streamRef } = useCamera();
  const { initHolistic, processVideo, isModelReady } = holistic;

  const [phase, setPhase] = useState('idle');
  const [progress, setProgress] = useState({ current: 0, total: 0 });
  const [mpFrames, setMpFrames] = useState(null);
  const [serverFrames, setServerFrames] = useState(null);
  const [blobUrl, setBlobUrl] = useState(null);
  const [error, setError] = useState(null);

  const [inferState, setInferState] = useState('idle');
  const [inferResult, setInferResult] = useState(null);
  const [inferError, setInferError] = useState(null);

  const mediaRecorderRef = useRef(null);
  const chunksRef = useRef([]);
  const recordStartRef = useRef(0);

  useEffect(() => { initHolistic(); }, [initHolistic]);

  const combinedRef = useCallback((el) => {
    videoElRef.current = el;
    videoRefCallback(el);
  }, [videoRefCallback]);

  const toRequestFrames = useCallback((frames) => frames.map(res => ({
    poseLandmarks: res.poseLandmarks ?? [],
    leftHandLandmarks: res.leftHandLandmarks ?? [],
    rightHandLandmarks: res.rightHandLandmarks ?? [],
    faceLandmarks: res.faceLandmarks ?? [],
    videoWidth: VIDEO_W,
    videoHeight: VIDEO_H,
  })), []);

  const startRecording = useCallback(() => {
    const stream = streamRef.current;
    if (!stream) return;

    if (recordedVideoRef.current?.src) {
      URL.revokeObjectURL(recordedVideoRef.current.src);
      recordedVideoRef.current = null;
    }
    setBlobUrl(null);

    chunksRef.current = [];
    const mimeType = MediaRecorder.isTypeSupported('video/webm;codecs=vp9')
      ? 'video/webm;codecs=vp9'
      : 'video/webm';

    const recorder = new MediaRecorder(stream, { mimeType });
    recorder.ondataavailable = e => { if (e.data.size > 0) chunksRef.current.push(e.data); };
    recorder.start(100);
    mediaRecorderRef.current = recorder;
    recordStartRef.current = Date.now();

    setPhase('recording');
    setMpFrames(null);
    setServerFrames(null);
    setError(null);
    setInferState('idle');
    setInferResult(null);
    setInferError(null);
  }, [streamRef]);

  const stopRecording = useCallback(async () => {
    const recorder = mediaRecorderRef.current;
    if (!recorder || recorder.state === 'inactive') return;

    const durationMs = Date.now() - recordStartRef.current;
    const totalFrames = Math.max(1, Math.round((durationMs / 1000) * RECORD_FPS));

    setPhase('processing');
    setProgress({ current: 0, total: totalFrames });

    const blob = await new Promise(resolve => {
      recorder.onstop = () => resolve(new Blob(chunksRef.current, { type: 'video/webm' }));
      recorder.stop();
    });

    const url = URL.createObjectURL(blob);
    setBlobUrl(url);
    const videoEl = document.createElement('video');
    videoEl.src = url;
    videoEl.muted = true;
    videoEl.playsInline = true;

    await new Promise((resolve, reject) => {
      videoEl.onloadeddata = resolve;
      videoEl.onerror = () => reject(new Error('Recorded video failed to load'));
      videoEl.load();
    });

    recordedVideoRef.current = videoEl;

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
      console.error('MediaPipe processing failed:', err);
      setError(err.message);
      setPhase('idle');
    }
  }, [processVideo]);

  const sendForInference = useCallback(async () => {
    if (!mpFrames?.length) return;
    setInferState('inferring');
    setInferError(null);
    setInferResult(null);

    try {
      const res = await fetch(INFERENCE_API_URL, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ frames: toRequestFrames(mpFrames) }),
      });
      if (!res.ok) throw new Error(await extractErrorMessage(res));
      setInferResult(await res.json());
      setInferState('done');
    } catch (err) {
      console.error('Inference failed:', err);
      setInferError(extractNetworkErrorMessage(err));
      setInferState('error');
    }
  }, [mpFrames, toRequestFrames]);

  const sendFrames = useCallback(async () => {
    if (!mpFrames?.length) return;
    setPhase('sending');
    setError(null);

    try {
      const res = await fetch(API_URL, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ frames: toRequestFrames(mpFrames) }),
      });
      if (!res.ok) throw new Error(await extractErrorMessage(res));
      const data = await res.json();
      setServerFrames(data.frames);
      setPhase('done');
    } catch (err) {
      console.error('Send failed:', err);
      setError(extractNetworkErrorMessage(err));
      setPhase('processed');
    }
  }, [mpFrames, toRequestFrames]);

  return (
    <>
      <div className="model-strip">
        <span className={isModelReady ? 'status-active' : 'status-loading'}>
          {isModelReady ? 'MediaPipe model ready' : 'Loading MediaPipe model...'}
        </span>
      </div>
      <video ref={combinedRef} className="hidden-video" autoPlay playsInline muted />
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
    </>
  );
}
