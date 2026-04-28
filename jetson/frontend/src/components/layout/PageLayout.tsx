import type { ReactNode } from 'react';

type PageLayoutProps = {
    header?: ReactNode;
    footer?: ReactNode;
    children: ReactNode;
};

export const PageLayout = ({ header, footer, children }: PageLayoutProps) => {
  return (
    <div className="flex h-screen w-screen flex-col bg-surface-page">
        {header && <div className="flex-shrink-0">{header}</div>}
        <main className="flex-1 overflow-auto">{children}</main>
        {footer && <div className="flex-shrink-0">{footer}</div>}
    </div>
  )
}
