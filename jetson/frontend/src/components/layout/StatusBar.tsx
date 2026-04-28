import type { ReactNode } from 'react';

type StatusBarProps = {
    left?: ReactNode;
    right?: ReactNode;
};

export const StatusBar = ({ left, right }: StatusBarProps) => {
  return (
    <div className="flex flex-shrink-0 items-center justify-between border-b border-border-light bg-surface-screen px-4 py-2">
        <div className="flex items-center gap-2">{left}</div>
        <div className="flex items-center gap-2">{right}</div>
    </div>
  );
};
