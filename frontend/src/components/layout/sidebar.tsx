"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useCallback, useSyncExternalStore } from "react";
import {
  Download,
  FilePlus2,
  Library,
  ListChecks,
  PanelLeftClose,
  PanelLeftOpen,
  Settings,
} from "lucide-react";
import { cn } from "@/lib/utils";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";

const STORAGE_KEY = "paperlens.sidebar.collapsed";

const NAV_ITEMS = [
  { href: "/library", label: "论文库", icon: Library },
  { href: "/import", label: "导入论文", icon: FilePlus2 },
  { href: "/tasks", label: "任务", icon: ListChecks },
  { href: "/export", label: "导出", icon: Download },
  { href: "/settings", label: "设置", icon: Settings },
] as const;

// localStorage 中的折叠状态：服务端与首次客户端渲染均视为展开（false），
// 挂载后由 useSyncExternalStore 同步为真实值。
function subscribe(callback: () => void) {
  window.addEventListener("storage", callback);
  return () => window.removeEventListener("storage", callback);
}

function getSnapshot() {
  return window.localStorage.getItem(STORAGE_KEY) === "1";
}

export function Sidebar() {
  const pathname = usePathname();
  const isCollapsed = useSyncExternalStore(subscribe, getSnapshot, () => false);

  const toggle = useCallback(() => {
    const next = !getSnapshot();
    window.localStorage.setItem(STORAGE_KEY, next ? "1" : "0");
    // 同窗口内 storage 事件不触发，手动分发以刷新本组件
    window.dispatchEvent(new StorageEvent("storage"));
  }, []);

  return (
    <aside
      className={cn(
        "flex h-dvh shrink-0 flex-col border-r border-border bg-surface transition-[width] duration-150",
        isCollapsed ? "w-14" : "w-52",
      )}
    >
      <nav className="flex flex-1 flex-col gap-1 p-2">
        {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
          const active = pathname.startsWith(href);
          const link = (
            <Link
              key={href}
              href={href}
              aria-label={label}
              className={cn(
                "flex h-9 items-center gap-3 rounded-md px-3 text-sm transition-colors",
                "focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-accent",
                active
                  ? "bg-accent-soft font-medium text-accent"
                  : "text-muted-foreground hover:bg-background hover:text-foreground",
                isCollapsed && "justify-center px-0",
              )}
            >
              <Icon className="h-4 w-4 shrink-0" />
              {!isCollapsed && <span>{label}</span>}
            </Link>
          );
          if (!isCollapsed) return link;
          return (
            <Tooltip key={href}>
              <TooltipTrigger asChild>{link}</TooltipTrigger>
              <TooltipContent side="right">{label}</TooltipContent>
            </Tooltip>
          );
        })}
      </nav>
      <div className="border-t border-border p-2">
        <button
          type="button"
          onClick={toggle}
          aria-label={isCollapsed ? "展开侧边栏" : "折叠侧边栏"}
          className={cn(
            "flex h-9 w-full items-center gap-3 rounded-md px-3 text-sm text-muted-foreground transition-colors hover:bg-background hover:text-foreground",
            isCollapsed && "justify-center px-0",
          )}
        >
          {isCollapsed ? (
            <PanelLeftOpen className="h-4 w-4 shrink-0" />
          ) : (
            <>
              <PanelLeftClose className="h-4 w-4 shrink-0" />
              <span>折叠</span>
            </>
          )}
        </button>
      </div>
    </aside>
  );
}
