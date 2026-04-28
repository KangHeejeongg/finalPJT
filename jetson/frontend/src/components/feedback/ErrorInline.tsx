import type { ReactNode } from 'react';

type ErrorInlineProps = {
    children: ReactNode;
    title?: string;
}

export const ErrorInline = ({ children, title }: ErrorInlineProps) => {
  return (
    <div className="flex gap-3 rounded-md border border-status-error-border bg-status-error-bg p-3">
        <span className="mt-0.5 inline-flex h-5 w-5 flex-shrink-0 items-center justify-center rounded-pill bg-red-500 text-xs font-bold text-text-on-accent">
            !
        </span>
        <div className="flex flex-col gap-1 text-status-error-text">
            {title && <p className="text-sm font-semibold">{title}</p>}
            <div className="text-sm">{children}</div>
        </div>
    </div>
  );
};
