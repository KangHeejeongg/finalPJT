import { useEffect, useRef } from 'react';

const DISPLAY_W = 640;
const DISPLAY_H = 360;

export default function RawPanel({ videoElRef, isRecording }) {
  const canvasRef = useRef(null);
  const animRef = useRef(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas.getContext('2d');

    function draw() {
      const video = videoElRef.current;
      if (video && video.readyState >= 2) {
        ctx.save();
        ctx.translate(DISPLAY_W, 0);
        ctx.scale(-1, 1);
        ctx.drawImage(video, 0, 0, DISPLAY_W, DISPLAY_H);
        ctx.restore();
      }
      animRef.current = requestAnimationFrame(draw);
    }

    draw();
    return () => cancelAnimationFrame(animRef.current);
  }, [videoElRef]);

  return (
    <div className="panel">
      <div className="panel-title">
        원본 카메라
        {isRecording && <span className="badge-rec">● REC</span>}
      </div>
      <canvas ref={canvasRef} width={DISPLAY_W} height={DISPLAY_H} />
    </div>
  );
}
