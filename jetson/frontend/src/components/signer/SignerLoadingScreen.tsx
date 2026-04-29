import type { SignerDispatch } from '../../hooks/useSignerFlow';

type Props = { dispatch: SignerDispatch };

// 와이어프레임 s_loading: 자동 전환되는 화면이라 액션 버튼 없음.
// 개발 중엔 SignerDemoPanel로 상태 점프 가능.
export const SignerLoadingScreen = (_props: Props) => (
  <div className="bg-surface-page flex h-full flex-col items-center justify-center gap-4 px-8 text-center">
    <div className="rounded-pill border-signer-bg border-t-signer-action size-8 animate-spin border-[3px]" />
    <div className="text-text-primary text-lg font-semibold">직원에게 전달 중입니다</div>
  </div>
);
