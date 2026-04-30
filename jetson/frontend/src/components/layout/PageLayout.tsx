import type { ReactNode } from 'react';

type PageLayoutProps = {
  header?: ReactNode;
  notification?: ReactNode;
  footer?: ReactNode;
  children: ReactNode;
};

export const PageLayout = ({ header, notification, footer, children }: PageLayoutProps) => {
  return (
    <div className="bg-surface-page flex h-full w-full flex-col">
      {header && <div className="flex-shrink-0">{header}</div>}
      {notification && <div className="flex-shrink-0 px-4 pt-2">{notification}</div>}
      <main className="flex-1 overflow-auto">{children}</main>
      {footer && <div className="flex-shrink-0">{footer}</div>}
    </div>
  );
};
