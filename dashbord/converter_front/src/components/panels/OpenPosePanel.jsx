import { useEffect, useRef, useState, useCallback } from 'react';

const DISPLAY_W = 640;
const DISPLAY_H = 360;
const SCALE_X = 1;
const SCALE_Y = 1;
const DEFAULT_FPS = 30;

const OP_POSE_CONNECTIONS = [
  [0, 1], [1, 2], [2, 3], [3, 4],
  [1, 5], [5, 6], [6, 7],
  [1, 8], [8, 9], [9, 10], [10, 11],
  [8, 12], [12, 13], [13, 14],
  [0, 15], [15, 17],
  [0, 16], [16, 18],
  [14, 19], [19, 20], [14, 21],
  [11, 22], [22, 23], [11, 24],
];

const OP_HAND_CONNECTIONS = [
  [0, 1], [1, 2], [2, 3], [3, 4],
  [0, 5], [5, 6], [6, 7], [7, 8],
  [0, 9], [9, 10], [10, 11], [11, 12],
  [0, 13], [13, 14], [14, 15], [15, 16],
  [0, 17], [17, 18], [18, 19], [19, 20],
];

function parseFlat(flat) {
  const points = [];
  for (let i = 0; i + 2 < flat.length; i += 3) {
    points.push({ sx: flat[i] * SCALE_X, sy: flat[i + 1] * SCALE_Y, c: flat[i + 2] });
  }
  return points;
}

function drawConnections(ctx, points, connections, color) {
  ctx.strokeStyle = color;
  ctx.lineWidth = 2;
  for (const [a, b] of connections) {
    const pa = points[a], pb = points[b];
    if (pa && pb && pa.c > 0 && pb.c > 0) {
      ctx.beginPath();
      ctx.moveTo(pa.sx, pa.sy);
      ctx.lineTo(pb.sx, pb.sy);
      ctx.stroke();
    }
  }
}

function drawDots(ctx, points, color, radius = 3) {
  ctx.fillStyle = color;
  for (const pt of points) {
    if (pt.c > 0) {
      ctx.beginPath();
      ctx.arc(pt.sx, pt.sy, radius, 0, Math.PI * 2);
      ctx.fill();
    }
  }
}

function drawIndexLabels(ctx, points) {
  ctx.fillStyle = '#FFFFFF';
  ctx.font = '9px monospace';
  points.forEach((pt, i) => {
    if (pt.c > 0) ctx.fillText(i, pt.sx + 4, pt.sy - 3);
  });
}

function renderFrame(ctx, openPoseData) {
  ctx.clearRect(0, 0, DISPLAY_W, DISPLAY_H);
  if (!openPoseData) return;

  const person = openPoseData.people?.[0];
  if (!person) return;

  const posePoints      = parseFlat(person.pose_keypoints_2d       ?? []);
  const facePoints      = parseFlat(person.face_keypoints_2d       ?? []);
  const handLeftPoints  = parseFlat(person.hand_left_keypoints_2d  ?? []);
  const handRightPoints = parseFlat(person.hand_right_keypoints_2d ?? []);

  drawDots(ctx, facePoints, '#AA00FF', 1.5);
  drawConnections(ctx, posePoints, OP_POSE_CONNECTIONS, '#FF3333');
  drawDots(ctx, posePoints, '#FF6666', 4);
  drawIndexLabels(ctx, posePoints);
  drawConnections(ctx, handLeftPoints,  OP_HAND_CONNECTIONS, '#FFFF00');
  drawDots(ctx, handLeftPoints,  '#FFFF00', 3);
  drawConnections(ctx, handRightPoints, OP_HAND_CONNECTIONS, '#FFAA00');
  drawDots(ctx, handRightPoints, '#FFAA00', 3);
}

export default function OpenPosePanel({ isServerData, serverFrames }) {
  const canvasRef = useRef(null);
  const ctxRef = useRef(null);

  // UI용 state (카운터·슬라이더 표시)
  const [frameIdx, setFrameIdx] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [fps, setFps] = useState(DEFAULT_FPS);
  const [stats, setStats] = useState({ poseOk: false, leftOk: false, rightOk: false, faceOk: false });

  // rAF 루프용 ref — stale closure 없이 최신값 참조
  const rafRef = useRef(null);
  const isPlayingRef = useRef(false);
  const frameIdxRef = useRef(0);
  const fpsRef = useRef(DEFAULT_FPS);
  const serverFramesRef = useRef(serverFrames);
  const lastFrameTimeRef = useRef(0);
  const lastStatsTimeRef = useRef(0);

  useEffect(() => { fpsRef.current = fps; }, [fps]);
  useEffect(() => { serverFramesRef.current = serverFrames; }, [serverFrames]);

  // canvas context 한 번만 가져오기
  useEffect(() => {
    if (canvasRef.current) ctxRef.current = canvasRef.current.getContext('2d');
  }, []);

  // 직접 드로잉 — React 사이클 밖
  const draw = useCallback((idx) => {
    const data = serverFramesRef.current?.[idx];
    renderFrame(ctxRef.current, data);

    // stats는 500ms마다만 업데이트
    const now = Date.now();
    if (now - lastStatsTimeRef.current > 500) {
      lastStatsTimeRef.current = now;
      const person = data?.people?.[0];
      setStats({
        poseOk:  person?.pose_keypoints_2d?.some((v, i)       => i % 3 === 2 && v > 0) ?? false,
        leftOk:  person?.hand_left_keypoints_2d?.some((v, i)  => i % 3 === 2 && v > 0) ?? false,
        rightOk: person?.hand_right_keypoints_2d?.some((v, i) => i % 3 === 2 && v > 0) ?? false,
        faceOk:  person?.face_keypoints_2d?.some((v, i)       => i % 3 === 2 && v > 0) ?? false,
      });
    }
  }, []);

  // rAF 루프 — setInterval 대신 timestamp 기반으로 정확한 fps 제어
  const startLoop = useCallback(() => {
    lastFrameTimeRef.current = 0;

    function loop(timestamp) {
      if (!isPlayingRef.current) return;

      const interval = 1000 / fpsRef.current;
      if (timestamp - lastFrameTimeRef.current >= interval) {
        lastFrameTimeRef.current = timestamp;

        const next = frameIdxRef.current + 1;
        const total = serverFramesRef.current?.length ?? 0;

        if (next >= total) {
          frameIdxRef.current = total - 1;
          isPlayingRef.current = false;
          setIsPlaying(false);
          return;
        }

        frameIdxRef.current = next;
        draw(next);
        setFrameIdx(next); // 슬라이더·카운터 갱신 (드로잉과 분리)
      }

      rafRef.current = requestAnimationFrame(loop);
    }

    rafRef.current = requestAnimationFrame(loop);
  }, [draw]);

  // 서버 데이터 도착 시 초기화
  useEffect(() => {
    if (!isServerData) return;
    cancelAnimationFrame(rafRef.current);
    isPlayingRef.current = false;
    frameIdxRef.current = 0;
    setFrameIdx(0);
    setIsPlaying(false);
    // 첫 프레임 즉시 드로잉
    if (ctxRef.current) draw(0);
  }, [isServerData, serverFrames, draw]);

  // 수동 탐색 시 드로잉 (재생 중이 아닐 때만)
  useEffect(() => {
    if (isPlaying || !isServerData) return;
    draw(frameIdx);
  }, [frameIdx, isPlaying, isServerData, draw]);

  const togglePlay = useCallback(() => {
    const total = serverFramesRef.current?.length ?? 0;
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

  const total = serverFrames?.length ?? 0;

  const seekTo = useCallback((idx) => {
    cancelAnimationFrame(rafRef.current);
    isPlayingRef.current = false;
    frameIdxRef.current = idx;
    setIsPlaying(false);
    setFrameIdx(idx);
  }, []);

  return (
    <div className="panel">
      <div className="panel-title">
        OpenPose 변환
        {isServerData && <span className="badge-server">서버 데이터</span>}
      </div>

      <div style={{ position: 'relative' }}>
        <canvas ref={canvasRef} width={DISPLAY_W} height={DISPLAY_H} />
        {!isServerData && (
          <div style={{
            position: 'absolute', inset: 0,
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            color: '#555', fontSize: '0.9rem',
          }}>
            녹화 후 서버 전송 시 표시됩니다
          </div>
        )}
      </div>

      {isServerData && total > 0 && (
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
            {fps}fps
            <input
              type="range"
              min={1} max={60} value={fps}
              onChange={e => setFps(Number(e.target.value))}
              className="fps-slider"
            />
          </label>
        </div>
      )}

      <div className="stats">
        Pose: {stats.poseOk ? '✓' : '✗'} |
        L-Hand: {stats.leftOk ? '✓' : '✗'} |
        R-Hand: {stats.rightOk ? '✓' : '✗'} |
        Face: {stats.faceOk ? '✓' : '✗'}
      </div>
    </div>
  );
}
