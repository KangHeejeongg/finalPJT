import type { ReactNode } from 'react';

type StatusBarTone = 'neutral' | 'hearing' | 'signer';

type StatusBarProps = {
  left?: ReactNode;
  right?: ReactNode;
  tone?: StatusBarTone;
};

const toneStyles: Record<StatusBarTone, string> = {
  neutral: 'bg-surface-screen border-border-light',
  hearing: 'bg-hearing-bg border-hearing-bg',
  signer: 'bg-signer-bg border-signer-bg',
};

export const StatusBar = ({ left, right, tone = 'neutral' }: StatusBarProps) => {
  return (
    <div
      className={`flex flex-shrink-0 items-center justify-between border-b px-4 py-2 ${toneStyles[tone]}`}
    >
      <div className="flex items-center gap-2">{left}</div>
      <div className="flex items-center gap-2">{right}</div>
    </div>
  );
};
