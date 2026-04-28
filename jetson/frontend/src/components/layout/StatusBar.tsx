import type { ReactNode } from 'react';

type StatusBarProps = {
    label: string;
    right?: ReactNode;
};

export const StatusBar = ({ label, right }: StatusBarProps) => {
  return (
    <div className="flex flex-shrink-0 items-center justify-between border-b border-border-light bg-surface-screen px-4 py-2">
        <span className="text-xs font-semibold tracking-wider text-text-muted uppercase">
            {label}
        </span>
        {right && <div className="flex items-center gap-2">{right}</div>}
    </div>
  );
};
