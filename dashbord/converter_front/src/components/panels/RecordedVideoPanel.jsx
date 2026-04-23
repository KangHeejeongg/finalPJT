const DISPLAY_W = 640;
const DISPLAY_H = 360;

export default function RecordedVideoPanel({ blobUrl }) {
  if (!blobUrl) return null;

  return (
    <div className="panel">
      <div className="panel-title">원본 녹화 영상</div>
      <video
        src={blobUrl}
        width={DISPLAY_W}
        height={DISPLAY_H}
        controls
        style={{ display: 'block', background: '#111' }}
      />
    </div>
  );
}
