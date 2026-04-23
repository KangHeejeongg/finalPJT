/**
 * 상태 머신 UI
 *   idle      → [녹화 시작]
 *   recording → [녹화 종료] + REC 표시
 *   processing→ 진행률 표시 (버튼 없음)
 *   processed → [녹화 시작] [서버 전송] [AI 추론] + 완료 표시
 *   sending   → [전송 중...] disabled
 *   done      → [녹화 시작] [AI 추론] + 완료 표시
 */
export default function RecordingControls({
  phase, progress, error,
  onStart, onStop, onSend,
  inferState, onInfer,
}) {
  const isIdle       = phase === 'idle';
  const isRecording  = phase === 'recording';
  const isProcessing = phase === 'processing';
  const isProcessed  = phase === 'processed';
  const isSending    = phase === 'sending';
  const isDone       = phase === 'done';

  const canInfer     = (isProcessed || isDone) && inferState !== 'inferring';
  const isInferring  = inferState === 'inferring';

  return (
    <div className="recording-bar">
      {(isIdle || isProcessed || isDone) && (
        <button className="btn-record" onClick={onStart}>
          ● 녹화 시작
        </button>
      )}

      {isRecording && (
        <button className="btn-stop" onClick={onStop}>
          ■ 녹화 종료
        </button>
      )}

      {isProcessed && (
        <button className="btn-send" onClick={onSend}>
          ▶ 서버 전송
        </button>
      )}

      {isSending && (
        <button className="btn-send" disabled>
          ⏳ 전송 중...
        </button>
      )}

      {canInfer && (
        <button className="btn-infer" onClick={onInfer}>
          ★ AI 추론
        </button>
      )}

      {isInferring && (isProcessed || isDone) && (
        <button className="btn-infer" disabled>
          ⏳ 추론 중...
        </button>
      )}

      <span className="record-status">
        {isRecording && (
          <span className="status-recording">● REC</span>
        )}
        {isProcessing && (
          <span className="status-sending">
            MediaPipe 처리 중... {progress.current} / {progress.total}
          </span>
        )}
        {isProcessed && !error && (
          <span className="status-ok">
            좌표 추출 완료 — {progress.total}프레임
          </span>
        )}
        {isSending && (
          <span className="status-sending">서버로 전송 중...</span>
        )}
        {isDone && (
          <span className="status-ok">✓ 서버 응답 완료 — OpenPose 출력 활성화</span>
        )}
        {error && (
          <span className="status-err">✗ {error}</span>
        )}
      </span>
    </div>
  );
}
