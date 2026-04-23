export default function Header({ isModelReady }) {
  return (
    <header className="header">
      <h1 className="header-title">MediaPipe → OpenPose Converter</h1>
      <div className="header-status">
        {isModelReady ? (
          <span className="status-active">● 모델 준비됨</span>
        ) : (
          <span className="status-loading">⏳ 모델 로딩 중...</span>
        )}
      </div>
    </header>
  );
}
