import type { ReactNode } from 'react';

import type { KeypointFrame } from '@/types/ws';

type SignerAvatarStageProps = {
  keypointSequence?: KeypointFrame[];
  // three.js 본체에서 재생 완료 시 호출 - 현재는 인터페이스만 정의되어있음
  onEnded?: () => void;
  children?: ReactNode;
};

const stageBackground =
  'radial-gradient(ellipse 70% 60% at 30% 20%, rgba(245, 174, 188, 0.18) 0%, transparent 60%), ' +
  'radial-gradient(ellipse 60% 50% at 80% 85%, rgba(245, 174, 188, 0.12) 0%, transparent 65%), ' +
  'var(--color-surface-page)';

export const SignerAvatarStage = ({
  keypointSequence,
  onEnded,
  children,
}: SignerAvatarStageProps) => {
  void onEnded; // TODO(team): three.js AvatarRenderer 결선 시 사용
  const hasSequence = keypointSequence && keypointSequence.length > 0;

  return (
    <div
      className="relative flex h-full w-full items-center justify-center overflow-hidden"
      style={{ background: stageBackground }}
    >
      {hasSequence ? (
        // TODO(team): three.js AvatarRenderer 결선
        // props: { keypointSequence, onEnded }
        <div className="text-text-muted text-xs tracking-wider uppercase">Avatar Renderer Slot</div>
      ) : children !== undefined ? (
        children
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
