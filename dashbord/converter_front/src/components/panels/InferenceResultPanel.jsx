export default function InferenceResultPanel({ inferState, inferResult, inferError }) {
  const isIdle      = inferState === 'idle';
  const isInferring = inferState === 'inferring';
  const isDone      = inferState === 'done';
  const isError     = inferState === 'error';

  return (
    <div className="panel inference-panel">
      <div className="panel-title">AI 추론 결과</div>

      <div className="inference-body">
        {isIdle && (
          <p className="inference-placeholder">녹화 완료 후 AI 추론 버튼을 누르세요</p>
        )}

        {isInferring && (
          <div className="inference-loading">
            <span className="inference-spinner" />
            <span>FastAPI 추론 중...</span>
          </div>
        )}

        {isError && (
          <div className="inference-error">
            <p className="inference-error-title">추론 실패</p>
            <p className="inference-error-msg">{inferError}</p>
          </div>
        )}

        {isDone && (
          <div className="inference-result">
            <p className="inference-result-label">추론 완료</p>
            <pre className="inference-json">
              {JSON.stringify(inferResult, null, 2)}
            </pre>
          </div>
        )}
      </div>
    </div>
  );
}
