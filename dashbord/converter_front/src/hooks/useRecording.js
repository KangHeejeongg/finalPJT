import { useEffect, useRef, useState } from 'react';

const API_URL = 'http://localhost:8080/api/keypoint/record';
const VIDEO_W = 640;
const VIDEO_H = 360;

export function useRecording(addResultsListener) {
  const [status, setStatus] = useState('idle');
  const [frameCount, setFrameCount] = useState(0);
  const [serverFrames, setServerFrames] = useState(null);
  const [error, setError] = useState(null);

  const framesRef = useRef([]);
  const statusRef = useRef('idle');

  useEffect(() => { statusRef.current = status; }, [status]);

  // useEffect 의존성 없이 리스너 한 번만 등록 — 매 프레임 effect 재실행 없음
  useEffect(() => {
    return addResultsListener((res) => {
      if (statusRef.current !== 'recording' || !res?.poseLandmarks) return;

      framesRef.current.push({
        poseLandmarks:      res.poseLandmarks,
        leftHandLandmarks:  res.leftHandLandmarks  ?? [],
        rightHandLandmarks: res.rightHandLandmarks ?? [],
        faceLandmarks:      res.faceLandmarks      ?? [],
        videoWidth:  VIDEO_W,
        videoHeight: VIDEO_H,
      });

      if (framesRef.current.length % 5 === 0) {
        setFrameCount(framesRef.current.length);
      }
    });
  }, [addResultsListener]);

  const startRecording = () => {
    framesRef.current = [];
    setFrameCount(0);
    setServerFrames(null);
    setError(null);
    setStatus('recording');
  };

  const stopRecording = () => {
    setFrameCount(framesRef.current.length);
    setStatus('stopped');
  };

  const sendFrames = async () => {
    if (framesRef.current.length === 0) {
      setError('수집된 프레임이 없습니다');
      return;
    }
    setStatus('sending');
    setError(null);

    try {
      const res = await fetch(API_URL, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ frames: framesRef.current }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);

      const data = await res.json();
      setServerFrames(data.frames);
      setStatus('done');
    } catch (err) {
      console.error('전송 실패:', err);
      setError(err.message);
      setStatus('stopped');
    }
  };

  return { status, frameCount, serverFrames, error, startRecording, stopRecording, sendFrames };
}
