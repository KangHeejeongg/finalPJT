import type { KeypointFrame } from '@/types/ws';

type SignerAvatarStageProps = {
  keypointSequence?: KeypointFrame[];
  // three.js 본체에서 재생 완료 시 호출 - 현재는 인터페이스만 정의되어있음
  onEnded?: () => void;
};

// const stageBackground =
//   'radial-gradient(ellipse 70% 60% at 30% 20%, rgba(245, 174, 188, 0.18) 0%, transparent 60%), ' +
//   'radial-gradient(ellipse 60% 50% at 80% 85%, rgba(245, 174, 188, 0.12) 0%, transparent 65%), ' +
//   'var(--color-surface-page)';

export const SignerAvatarStage = ({ keypointSequence, onEnded }: SignerAvatarStageProps) => {
  void onEnded; // todo: three.js AvatarRenderer에서 애니메이션 재생 완료 시 onEnded 콜백 호출하도록 구현 필요
  const hasSequence = keypointSequence && keypointSequence.length > 0;
  return (
    <div>
      {hasSequence ? (
        // todo: three.js AvatarRenderer 컴포넌트로 교체 필요
        // props: { keypointSequence, onEnded }
        <div className="text-text-mute text-xs tracking-wider uppercase">
          Avatar Renderer Placeholder
        </div>
      ) : (
        <div className="text-text-muted flex flex-col items-center gap-3">
          <div className="border-signer-border bg-surface-screen flex h-56 w-40 items-center justify-center rounded-lg border-2 border-dashed">
            <span className="text-4xl">🧍</span>
          </div>
          <span className="text-xs tracking-wider uppercase">Avatar Placeholder</span>
        </div>
      )}
    </div>
  );
};
