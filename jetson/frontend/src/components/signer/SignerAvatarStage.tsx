import type { ReactNode } from 'react';

type SignerAvatarStageProps = {
  children?: ReactNode;
};

const stageBackground =
  'radial-gradient(ellipse 70% 60% at 30% 20%, rgba(245, 174, 188, 0.18) 0%, transparent 60%), ' +
  'radial-gradient(ellipse 60% 50% at 80% 85%, rgba(245, 174, 188, 0.12) 0%, transparent 65%), ' +
  'var(--color-surface-page)';

export const SignerAvatarStage = ({ children }: SignerAvatarStageProps) => {
  return (
    <div
      className="relative flex h-full w-full items-center justify-center overflow-hidden"
      style={{ background: stageBackground }}
    >
      {children ?? (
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
