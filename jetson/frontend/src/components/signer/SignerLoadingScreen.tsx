// 와이어프레임 s_loading: 자동 전환되는 화면이라 액션 버튼 없음.
// 개발 중엔 SignerDemoPanel로 상태 점프 가능.
export const SignerLoadingScreen = () => (
  <div className="bg-surface-page flex h-full flex-col items-center justify-center gap-3 px-8 text-center">
    <div className="rounded-pill border-signer-bg border-t-signer-action size-8 animate-spin border-[3px]" />
    <div className="text-text-primary text-base font-semibold">직원에게 전달하고 있어요</div>
    <div className="text-text-muted text-sm leading-relaxed">
      잠시만요, 답변을 기다리고 있어요...
    </div>
  </div>
);
