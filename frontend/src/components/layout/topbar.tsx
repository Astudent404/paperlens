import { SystemStatus } from "./system-status";

export function Topbar() {
  return (
    <header className="flex h-14 shrink-0 items-center justify-between border-b border-border bg-surface px-6">
      <span className="text-sm font-semibold tracking-tight">PaperLens</span>
      <SystemStatus />
    </header>
  );
}
