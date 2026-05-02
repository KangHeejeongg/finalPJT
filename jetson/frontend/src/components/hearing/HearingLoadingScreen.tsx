// 와이어프레임 h_loading: 자동 전환되는 화면이라 액션 버튼 없음.
// 개발 중엔 HearingDemoPanel로 상태 점프 가능.
export const HearingLoadingScreen = () => {
  return (
    <div className="flex h-full flex-col items-center justify-center gap-3 px-4 py-6 text-center">
      <div className="border-hearing-bg border-t-hearing-action size-[32px] animate-spin rounded-full border-[3px]" />
      <div className="text-text-primary text-base font-semibold">고객에게 전달하고 있어요</div>
      <div className="text-text-muted text-sm leading-relaxed">
        수어 아바타로 변환하고 있어요...
      </div>
    </div>
  );
};
