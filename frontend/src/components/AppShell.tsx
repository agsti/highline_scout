import type { ReactNode } from "react";

interface AppShellProps {
  map: ReactNode;
  chrome: ReactNode;
  sidebar?: ReactNode;
  heading?: string;
  directory?: ReactNode;
}

export function AppShell({ map, chrome, sidebar, heading, directory }: AppShellProps) {
  return (
    <div className="flex h-dvh flex-col overflow-hidden bg-background text-foreground md:flex-row">
      <div className="relative min-h-0 min-w-0 flex-1 overflow-hidden">
        {heading ? <h1 className="sr-only">{heading}</h1> : null}
        {directory}
        <main className="absolute inset-0">{map}</main>
        {chrome}
      </div>
      {sidebar ? (
        <div className="absolute inset-x-0 bottom-0 z-[1100] md:static md:z-auto">
          {sidebar}
        </div>
      ) : null}
    </div>
  );
}
