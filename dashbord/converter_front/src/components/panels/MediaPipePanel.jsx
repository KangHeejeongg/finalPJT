import { useCallback, useEffect, useRef, useState } from 'react';

const DISPLAY_W = 640;
const DISPLAY_H = 360;
const DEFAULT_FPS = 30;

export default function MediaPipePanel({ videoRef, frames, fps, isProcessing, progress }) {
  const canvasRef = useRef(null);
  const ctxRef = useRef(null);

  const [frameIdx, setFrameIdx] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [playFps, setPlayFps] = useState(DEFAULT_FPS);

  const rafRef = useRef(null);
  const isPlayingRef = useRef(false);
  const frameIdxRef = useRef(0);
  const playFpsRef = useRef(DEFAULT_FPS);
  const framesRef = useRef(frames);
  const videoElRef = useRef(null); // videoRef.current 캐시
  const lastFrameTimeRef = useRef(0);

  const total = frames?.length ?? 0;

  useEffect(() => { framesRef.current = frames; }, [frames]);
  useEffect(() => { playFpsRef.current = playFps; }, [playFps]);
  useEffect(() => { videoElRef.current = videoRef.current; }, [videoRef, frames]);
  useEffect(() => {
    if (canvasRef.current) ctxRef.current = canvasRef.current.getContext('2d');
  }, []);

  // 단일 프레임 드로잉 (seek → draw)
  const drawFrame = useCallback((idx) => {
    const ctx = ctxRef.current;
    const videoEl = videoElRef.current;
    const f = framesRef.current;
    if (!ctx || !videoEl || !f) return;

    videoEl.currentTime = idx / (fps ?? DEFAULT_FPS);
    const doDraw = () => {
      ctx.drawImage(videoEl, 0, 0, DISPLAY_W, DISPLAY_H);
      drawLandmarks(ctx, f[idx]);
    };
    videoEl.addEventListener('seeked', doDraw, { once: true });
    setTimeout(doDraw, 300); // seeked 미발생 fallback
  }, [fps]);

  // rAF 재생 루프
  const startLoop = useCallback(() => {
    lastFrameTimeRef.current = 0;

    function loop(timestamp) {
      if (!isPlayingRef.current) return;

      const interval = 1000 / playFpsRef.current;
      if (timestamp - lastFrameTimeRef.current >= interval) {
        lastFrameTimeRef.current = timestamp;

        const next = frameIdxRef.current + 1;
        const total = framesRef.current?.length ?? 0;

        if (next >= total) {
          frameIdxRef.current = total - 1;
          isPlayingRef.current = false;
          setIsPlaying(false);
          return;
        }

        frameIdxRef.current = next;
        drawFrame(next);
        setFrameIdx(next);
      }

      rafRef.current = requestAnimationFrame(loop);
    }

    rafRef.current = requestAnimationFrame(loop);
  }, [drawFrame]);

  // 새 frames 도착 시 초기화
  useEffect(() => {
    if (!frames?.length) return;
    cancelAnimationFrame(rafRef.current);
    isPlayingRef.current = false;
    frameIdxRef.current = 0;
    setIsPlaying(false);
    setFrameIdx(0);
    videoElRef.current = videoRef.current;
    // 첫 프레임 표시 (약간 지연 후 video 로드 완료 대기)
    setTimeout(() => drawFrame(0), 100);
  }, [frames, videoRef, drawFrame]);

  // 수동 탐색 시 드로잉
  useEffect(() => {
    if (isPlaying || !frames) return;
    drawFrame(frameIdx);
  }, [frameIdx, isPlaying, frames, drawFrame]);

  const togglePlay = useCallback(() => {
    const total = framesRef.current?.length ?? 0;
    if (!isPlayingRef.current) {
      if (frameIdxRef.current >= total - 1) {
        frameIdxRef.current = 0;
        setFrameIdx(0);
      }
      isPlayingRef.current = true;
      setIsPlaying(true);
      startLoop();
    } else {
      isPlayingRef.current = false;
      setIsPlaying(false);
      cancelAnimationFrame(rafRef.current);
    }
  }, [startLoop]);

  const seekTo = useCallback((idx) => {
    cancelAnimationFrame(rafRef.current);
    isPlayingRef.current = false;
    frameIdxRef.current = idx;
    setIsPlaying(false);
    setFrameIdx(idx);
  }, []);

  // 처리 중 진행률 표시
  useEffect(() => {
    if (!isProcessing || !canvasRef.current) return;
    const ctx = canvasRef.current.getContext('2d');
    const ratio = progress.total > 0 ? progress.current / progress.total : 0;

    ctx.fillStyle = '#111';
    ctx.fillRect(0, 0, DISPLAY_W, DISPLAY_H);
    ctx.fillStyle = '#1e3a4f';
    ctx.fillRect(20, DISPLAY_H / 2 - 12, DISPLAY_W - 40, 24);
    ctx.fillStyle = '#2471a3';
    ctx.fillRect(20, DISPLAY_H / 2 - 12, (DISPLAY_W - 40) * ratio, 24);
    ctx.fillStyle = '#ccc';
    ctx.font = '13px monospace';
    ctx.textAlign = 'center';
    ctx.fillText(
      `MediaPipe 처리 중...  ${progress.current} / ${progress.total}`,
      DISPLAY_W / 2,
      DISPLAY_H / 2 + 44,
    );
  }, [isProcessing, progress]);

  return (
    <div className="panel">
      <div className="panel-title">MediaPipe</div>

      <div style={{ position: 'relative' }}>
        <canvas ref={canvasRef} width={DISPLAY_W} height={DISPLAY_H} />
        {!isProcessing && !frames && (
          <div style={{
            position: 'absolute', inset: 0,
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            color: '#555', fontSize: '0.9rem',
          }}>
            녹화 후 자동으로 좌표 추출됩니다
          </div>
        )}
      </div>

      {!isProcessing && total > 0 && (
        <div className="frame-nav">
          <button className="btn-play" onClick={togglePlay}>
            {isPlaying ? '⏸' : '▶'}
          </button>

          <button
            className="btn-frame"
            onClick={() => seekTo(Math.max(0, frameIdx - 1))}
            disabled={isPlaying || frameIdx === 0}
          >◀</button>
          <span className="frame-counter">{frameIdx + 1} / {total}</span>
          <button
            className="btn-frame"
            onClick={() => seekTo(Math.min(total - 1, frameIdx + 1))}
            disabled={isPlaying || frameIdx === total - 1}
          >▶</button>

          <input
            type="range"
            min={0} max={total - 1} value={frameIdx}
            onChange={e => seekTo(Number(e.target.value))}
            className="frame-slider"
          />

          <label className="fps-label">
            {playFps}fps
            <input
              type="range"
              min={1} max={60} value={playFps}
              onChange={e => setPlayFps(Number(e.target.value))}
              className="fps-slider"
            />
          </label>
        </div>
      )}
    </div>
  );
}

function drawLandmarks(ctx, results) {
  if (!results) return;
  const { drawConnectors, drawLandmarks: drawLm } = window;
  const { POSE_CONNECTIONS, HAND_CONNECTIONS, FACEMESH_TESSELATION } = window;

  if (results.faceLandmarks && FACEMESH_TESSELATION) {
    drawConnectors(ctx, results.faceLandmarks, FACEMESH_TESSELATION, { color: '#C0A020', lineWidth: 0.5 });
  }
  if (results.poseLandmarks) {
    drawConnectors(ctx, results.poseLandmarks, POSE_CONNECTIONS, { color: '#00FF00', lineWidth: 2 });
    drawLm(ctx, results.poseLandmarks, { color: '#00FF00', lineWidth: 1, radius: 3 });
  }
  if (results.leftHandLandmarks) {
    drawConnectors(ctx, results.leftHandLandmarks, HAND_CONNECTIONS, { color: '#00FFFF', lineWidth: 2 });
    drawLm(ctx, results.leftHandLandmarks, { color: '#00FFFF', lineWidth: 1, radius: 3 });
  }
  if (results.rightHandLandmarks) {
    drawConnectors(ctx, results.rightHandLandmarks, HAND_CONNECTIONS, { color: '#00DDFF', lineWidth: 2 });
    drawLm(ctx, results.rightHandLandmarks, { color: '#00DDFF', lineWidth: 1, radius: 3 });
  }
}
