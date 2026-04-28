import type { ReactNode } from 'react';

type StatusChipProps = {
  children: ReactNode;
};

export const StatusChip = ({ children }: StatusChipProps) => {
  return (
    <span className="rounded-pill border-border-light text-text-secondary inline-flex items-center gap-1.5 border bg-white/75 px-2.5 py-1 text-xs whitespace-nowrap backdrop-blur-sm">
      <span className="rounded-pill h-1.5 w-1.5 bg-[#6dc88a] shadow-[0_0_0_2px_rgba(109,200,138,0.18)]" />
      {children}
    </span>
  );
};
