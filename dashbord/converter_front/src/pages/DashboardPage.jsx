import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { extractErrorMessage, extractNetworkErrorMessage } from '../utils/apiError';

const API_BASE = 'http://localhost:8080';
const VIDEOS_API = `${API_BASE}/api/accuracy/videos`;
const EVALUATE_API = `${API_BASE}/api/accuracy/evaluate`;

function pct(value) {
  return `${Number(value ?? 0).toFixed(2)}%`;
}

function copyPct(value) {
  return Number(value ?? 0).toFixed(2);
}

function number(value) {
  return Number(value ?? 0).toFixed(2);
}

function bytesToMb(bytes) {
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`;
}

function buildSummary(results) {
  if (!results.length) {
    return {
      videoCount: 0,
      overallAccuracy: 0,
      overallMpjpe: 0,
      poseAccuracy: 0,
      faceAccuracy: 0,
      leftHandAccuracy: 0,
      rightHandAccuracy: 0,
    };
  }

  const avg = (selector) => results.reduce((sum, item) => sum + selector(item), 0) / results.length;
  return {
    videoCount: results.length,
    overallAccuracy: avg(item => item.overallAccuracy),
    overallMpjpe: avg(item => item.overallMpjpe),
    poseAccuracy: avg(item => item.pose?.accuracy ?? 0),
    faceAccuracy: avg(item => item.face?.accuracy ?? 0),
    leftHandAccuracy: avg(item => item.leftHand?.accuracy ?? 0),
    rightHandAccuracy: avg(item => item.rightHand?.accuracy ?? 0),
  };
}

async function loadVideo(video) {
  const el = document.createElement('video');
  el.crossOrigin = 'anonymous';
  el.muted = true;
  el.playsInline = true;
  el.preload = 'auto';
  el.src = `${API_BASE}${video.url}`;

  await new Promise((resolve, reject) => {
    el.onloadedmetadata = resolve;
    el.onerror = () => reject(new Error(`Failed to load ${video.fileName}`));
    el.load();
  });

  return el;
}

export default function DashboardPage({ holistic }) {
  const { initHolistic, processVideo, isModelReady } = holistic;
  const [videos, setVideos] = useState([]);
  const [results, setResults] = useState([]);
  const [status, setStatus] = useState('idle');
  const [current, setCurrent] = useState(null);
  const [progress, setProgress] = useState({ video: 0, totalVideos: 0, frame: 0, totalFrames: 0 });
  const [error, setError] = useState(null);
  const [copyStatus, setCopyStatus] = useState('');
  const [selectedVideoName, setSelectedVideoName] = useState('');
  const [selectedComparisonIndex, setSelectedComparisonIndex] = useState(0);

  useEffect(() => { initHolistic(); }, [initHolistic]);

  useEffect(() => {
    let ignore = false;
    async function fetchVideos() {
      setStatus('loading');
      setError(null);
      try {
        const res = await fetch(VIDEOS_API);
        if (!res.ok) throw new Error(await extractErrorMessage(res));
        const data = await res.json();
        if (!ignore) {
          setVideos(data);
          setStatus('idle');
        }
      } catch (err) {
        if (!ignore) {
          setError(extractNetworkErrorMessage(err));
          setStatus('error');
        }
      }
    }
    fetchVideos();
    return () => { ignore = true; };
  }, []);

  const summary = useMemo(() => buildSummary(results), [results]);
  const resultByVideoName = useMemo(() => new Map(results.map(result => [result.videoName, result])), [results]);
  const selectedResult = useMemo(
    () => results.find(result => result.videoName === selectedVideoName) ?? results[0],
    [results, selectedVideoName],
  );
  const selectedVideo = useMemo(
    () => videos.find(video => video.name === selectedResult?.videoName),
    [selectedResult, videos],
  );

  useEffect(() => {
    if (results.length && !selectedVideoName) {
      setSelectedVideoName(results[0].videoName);
    }
  }, [results, selectedVideoName]);

  useEffect(() => {
    setSelectedComparisonIndex(0);
  }, [selectedResult?.videoName]);

  const toRequestFrames = useCallback((frames, width, height) => frames.map(res => ({
    poseLandmarks: res.poseLandmarks ?? [],
    leftHandLandmarks: res.leftHandLandmarks ?? [],
    rightHandLandmarks: res.rightHandLandmarks ?? [],
    faceLandmarks: res.faceLandmarks ?? [],
    videoWidth: width,
    videoHeight: height,
  })), []);

  const evaluateOne = useCallback(async (video, videoIndex, totalVideos) => {
    setCurrent(video.name);
    const videoEl = await loadVideo(video);
    const totalFrames = Math.max(1, video.labelFrameCount || Math.round((videoEl.duration || 1) * 30));
    const fps = videoEl.duration && totalFrames > 1 ? (totalFrames - 1) / videoEl.duration : 30;

    const mediaPipeFrames = await processVideo(
      videoEl,
      fps,
      totalFrames,
      (frame, total) => setProgress({
        video: videoIndex,
        totalVideos,
        frame,
        totalFrames: total,
      }),
    );

    const res = await fetch(EVALUATE_API, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        videoName: video.name,
        frames: toRequestFrames(mediaPipeFrames, videoEl.videoWidth || 640, videoEl.videoHeight || 360),
      }),
    });
    if (!res.ok) throw new Error(await extractErrorMessage(res));
    return res.json();
  }, [processVideo, toRequestFrames]);

  const convertAll = useCallback(async () => {
    const targetVideos = videos.filter(video => video.labelFrameCount > 0);
    if (!targetVideos.length || status === 'running') return;

    setResults([]);
    setError(null);
    setCopyStatus('');
    setStatus('running');
    setProgress({ video: 0, totalVideos: targetVideos.length, frame: 0, totalFrames: 0 });

    try {
      const orderedResults = [];

      for (let videoIndex = 0; videoIndex < targetVideos.length; videoIndex += 1) {
        const result = await evaluateOne(targetVideos[videoIndex], videoIndex, targetVideos.length);
        orderedResults.push(result);
        setProgress(prev => ({ ...prev, video: videoIndex + 1, totalVideos: targetVideos.length }));
        setResults([...orderedResults]);
      }

      setStatus('done');
      setCurrent(null);
    } catch (err) {
      console.error('Dashboard conversion failed:', err);
      setError(extractNetworkErrorMessage(err));
      setStatus('error');
    }
  }, [evaluateOne, status, videos]);

  const copyResultsTable = useCallback(async () => {
    if (!results.length) return;

    const headers = [
      'Video',
      'Compared frames',
      'Label frames',
      'Overall accuracy (%)',
      'Pose accuracy (%)',
      'Face accuracy (%)',
      'Left hand accuracy (%)',
      'Right hand accuracy (%)',
      'MPJPE (px)',
    ];
    const rows = results.map(result => [
      result.videoName,
      result.comparedFrameCount,
      result.labelFrameCount,
      copyPct(result.overallAccuracy),
      copyPct(result.pose?.accuracy),
      copyPct(result.face?.accuracy),
      copyPct(result.leftHand?.accuracy),
      copyPct(result.rightHand?.accuracy),
      number(result.overallMpjpe),
    ]);
    const summaryRow = [
      'AVERAGE',
      '',
      '',
      copyPct(summary.overallAccuracy),
      copyPct(summary.poseAccuracy),
      copyPct(summary.faceAccuracy),
      copyPct(summary.leftHandAccuracy),
      copyPct(summary.rightHandAccuracy),
      number(summary.overallMpjpe),
    ];
    const text = [headers, ...rows, summaryRow].map(row => row.join('\t')).join('\n');

    try {
      await navigator.clipboard.writeText(text);
      setCopyStatus('Copied');
    } catch (err) {
      const textarea = document.createElement('textarea');
      textarea.value = text;
      textarea.setAttribute('readonly', '');
      textarea.style.position = 'fixed';
      textarea.style.left = '-9999px';
      document.body.appendChild(textarea);
      textarea.select();
      document.execCommand('copy');
      document.body.removeChild(textarea);
      setCopyStatus('Copied');
    }

    window.setTimeout(() => setCopyStatus(''), 1600);
  }, [results, summary]);

  const isRunning = status === 'running';

  return (
    <main className="dashboard">
      <section className="dashboard-toolbar">
        <div>
          <h2>Accuracy Dashboard</h2>
          <p>{videos.length} videos found. {videos.reduce((sum, video) => sum + video.labelFrameCount, 0)} label frames available.</p>
        </div>
        <button className="btn-primary" onClick={convertAll} disabled={!isModelReady || isRunning || !videos.length}>
          {isRunning ? 'Converting...' : 'Convert all'}
        </button>
      </section>

      <section className="summary-grid">
        <SummaryCard label="Videos" value={summary.videoCount} />
        <SummaryCard label="Overall" value={pct(summary.overallAccuracy)} />
        <SummaryCard label="MPJPE" value={`${number(summary.overallMpjpe)} px`} />
        <SummaryCard label="Pose" value={pct(summary.poseAccuracy)} />
        <SummaryCard label="Face" value={pct(summary.faceAccuracy)} />
        <SummaryCard label="Left hand" value={pct(summary.leftHandAccuracy)} />
        <SummaryCard label="Right hand" value={pct(summary.rightHandAccuracy)} />
      </section>

      {(isRunning || error) && (
        <section className="run-status">
          {isRunning && (
            <span>
              {current} processing: completed {progress.video}/{progress.totalVideos}, frame {progress.frame}/{progress.totalFrames}
            </span>
          )}
          {error && <span className="status-err">{error}</span>}
        </section>
      )}

      <section className="table-section">
        <div className="table-title">Video List</div>
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>File</th>
                <th>Size</th>
                <th>Label frames</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {videos.map(video => (
                <tr key={video.name}>
                  <td>{video.fileName}</td>
                  <td>{bytesToMb(video.sizeBytes)}</td>
                  <td>{video.labelFrameCount}</td>
                  <td>
                    {resultByVideoName.has(video.name)
                      ? pct(resultByVideoName.get(video.name).overallAccuracy)
                      : video.labelFrameCount > 0 ? 'Ready' : 'No labels'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="table-section">
        <div className="table-title table-title-actions">
          <span>Accuracy By Video</span>
          <div className="table-actions">
            {copyStatus && <span className="copy-status">{copyStatus}</span>}
            <button className="btn-secondary" onClick={copyResultsTable} disabled={!results.length}>
              Copy table
            </button>
          </div>
        </div>
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>Video</th>
                <th>Frames</th>
                <th>Overall</th>
                <th>Pose</th>
                <th>Face</th>
                <th>Left hand</th>
                <th>Right hand</th>
                <th>MPJPE</th>
              </tr>
            </thead>
            <tbody>
              {results.map(result => (
                <tr key={result.videoName}>
                  <td>{result.videoName}</td>
                  <td>{result.comparedFrameCount}/{result.labelFrameCount}</td>
                  <td>{pct(result.overallAccuracy)}</td>
                  <td>{pct(result.pose?.accuracy)}</td>
                  <td>{pct(result.face?.accuracy)}</td>
                  <td>{pct(result.leftHand?.accuracy)}</td>
                  <td>{pct(result.rightHand?.accuracy)}</td>
                  <td>{number(result.overallMpjpe)} px</td>
                </tr>
              ))}
              {!results.length && (
                <tr>
                  <td colSpan={8} className="empty-cell">Run Convert all to populate accuracy results.</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      <ComparisonViewer
        video={selectedVideo}
        result={selectedResult}
        selectedVideoName={selectedResult?.videoName ?? ''}
        selectedComparisonIndex={selectedComparisonIndex}
        onSelectVideo={setSelectedVideoName}
        onSelectFrame={setSelectedComparisonIndex}
        results={results}
      />
    </main>
  );
}

function SummaryCard({ label, value }) {
  return (
    <div className="summary-card">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function ComparisonViewer({
  video,
  result,
  selectedVideoName,
  selectedComparisonIndex,
  onSelectVideo,
  onSelectFrame,
  results,
}) {
  const videoRef = useRef(null);
  const canvasRef = useRef(null);
  const frames = result?.comparisonFrames ?? [];
  const frame = frames[selectedComparisonIndex] ?? frames[0];

  useEffect(() => {
    const videoEl = videoRef.current;
    if (!videoEl || !video || !result || !frame) return;

    const targetTime = result.labelFrameCount > 1 && videoEl.duration
      ? frame.labelFrameIndex * videoEl.duration / (result.labelFrameCount - 1)
      : 0;

    const drawAfterSeek = () => drawComparison(canvasRef.current, videoEl, frame);
    videoEl.pause();

    if (Number.isFinite(targetTime)) {
      videoEl.currentTime = Math.min(Math.max(targetTime, 0), videoEl.duration || targetTime);
    }

    videoEl.addEventListener('seeked', drawAfterSeek, { once: true });
    videoEl.addEventListener('loadeddata', drawAfterSeek, { once: true });
    window.setTimeout(drawAfterSeek, 120);

    return () => {
      videoEl.removeEventListener('seeked', drawAfterSeek);
      videoEl.removeEventListener('loadeddata', drawAfterSeek);
    };
  }, [video, result, frame]);

  if (!results.length) {
    return null;
  }

  return (
    <section className="compare-section">
      <div className="table-title table-title-actions">
        <span>OpenPose Comparison</span>
        <div className="compare-controls">
          <label>
            Video
            <select value={selectedVideoName} onChange={event => onSelectVideo(event.target.value)}>
              {results.map(item => (
                <option key={item.videoName} value={item.videoName}>{item.videoName}</option>
              ))}
            </select>
          </label>
          <label>
            Sample
            <select
              value={Math.min(selectedComparisonIndex, Math.max(frames.length - 1, 0))}
              onChange={event => onSelectFrame(Number(event.target.value))}
            >
              {frames.map((item, index) => (
                <option key={`${item.labelFrameIndex}-${item.predictedFrameIndex}`} value={index}>
                  label {item.labelFrameIndex + 1} / predicted {item.predictedFrameIndex + 1}
                </option>
              ))}
            </select>
          </label>
        </div>
      </div>

      <div className="compare-body">
        <div className="compare-stage">
          {video && (
            <video
              ref={videoRef}
              src={`${API_BASE}${video.url}`}
              crossOrigin="anonymous"
              muted
              playsInline
              preload="metadata"
            />
          )}
          <canvas ref={canvasRef} />
        </div>
        <div className="compare-side">
          <div className="legend-row"><span className="legend-dot predicted-dot" />Generated OpenPose</div>
          <div className="legend-row"><span className="legend-dot label-dot" />Ground truth OpenPose</div>
          <div className="compare-meta">
            <div><span>Overall</span><strong>{pct(result?.overallAccuracy)}</strong></div>
            <div><span>Pose</span><strong>{pct(result?.pose?.accuracy)}</strong></div>
            <div><span>Face</span><strong>{pct(result?.face?.accuracy)}</strong></div>
            <div><span>Left hand</span><strong>{pct(result?.leftHand?.accuracy)}</strong></div>
            <div><span>Right hand</span><strong>{pct(result?.rightHand?.accuracy)}</strong></div>
            <div><span>MPJPE</span><strong>{number(result?.overallMpjpe)} px</strong></div>
          </div>
        </div>
      </div>
    </section>
  );
}

function drawComparison(canvas, video, frame) {
  if (!canvas || !video || !frame) return;

  const rect = video.getBoundingClientRect();
  const width = Math.max(1, Math.round(rect.width));
  const height = Math.max(1, Math.round(rect.height));
  canvas.width = width;
  canvas.height = height;

  const ctx = canvas.getContext('2d');
  ctx.clearRect(0, 0, width, height);

  const nativeWidth = video.videoWidth || width;
  const nativeHeight = video.videoHeight || height;
  const scaleX = width / nativeWidth;
  const scaleY = height / nativeHeight;

  drawOpenPoseFrame(ctx, frame.label, scaleX, scaleY, '#4dd0e1', 2.4);
  drawOpenPoseFrame(ctx, frame.predicted, scaleX, scaleY, '#ff5c7a', 1.9);
}

function drawOpenPoseFrame(ctx, openPoseFrame, scaleX, scaleY, color, radius) {
  const person = openPoseFrame?.people?.[0];
  if (!person) return;

  drawKeypoints(ctx, person.pose_keypoints_2d, scaleX, scaleY, color, radius + 1);
  drawKeypoints(ctx, person.face_keypoints_2d, scaleX, scaleY, color, radius);
  drawKeypoints(ctx, person.hand_left_keypoints_2d, scaleX, scaleY, color, radius + 0.6);
  drawKeypoints(ctx, person.hand_right_keypoints_2d, scaleX, scaleY, color, radius + 0.6);
}

function drawKeypoints(ctx, values, scaleX, scaleY, color, radius) {
  if (!Array.isArray(values)) return;

  ctx.fillStyle = color;
  ctx.strokeStyle = 'rgba(0, 0, 0, 0.55)';
  ctx.lineWidth = 1;

  for (let i = 0; i + 2 < values.length; i += 3) {
    const confidence = Number(values[i + 2] ?? 0);
    if (confidence <= 0) continue;

    const x = Number(values[i]) * scaleX;
    const y = Number(values[i + 1]) * scaleY;
    if (!Number.isFinite(x) || !Number.isFinite(y)) continue;

    ctx.beginPath();
    ctx.arc(x, y, radius, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
  }
}
