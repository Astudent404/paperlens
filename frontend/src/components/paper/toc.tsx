"use client";

import { useEffect, useState } from "react";
import type { TocItem } from "@/lib/markdown-utils";
import { cn } from "@/lib/utils";

/** 知识文档目录：点击平滑滚动，IntersectionObserver scroll spy 高亮。 */
export function PaperToc({ items }: { items: TocItem[] }) {
  const [activeId, setActiveId] = useState<string | null>(items[0]?.id ?? null);

  useEffect(() => {
    const headings = items
      .map((item) => document.getElementById(item.id))
      .filter((el): el is HTMLElement => el !== null);
    if (headings.length === 0) return;

    const visible = new Set<string>();
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) visible.add(entry.target.id);
          else visible.delete(entry.target.id);
        }
        // 取当前可见的最靠上的标题；都不可见时保持现状
        const first = headings.find((el) => visible.has(el.id));
        if (first) setActiveId(first.id);
      },
      { rootMargin: "-10% 0px -70% 0px" },
    );
    headings.forEach((el) => observer.observe(el));
    return () => observer.disconnect();
  }, [items]);

  if (items.length === 0) return null;

  const scrollTo = (id: string) => {
    document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
    setActiveId(id);
  };

  return (
    <nav aria-label="目录" className="flex flex-col gap-0.5">
      <p className="mb-2 text-xs font-medium text-muted-foreground">目录</p>
      {items.map((item) => (
        <button
          key={item.id}
          type="button"
          onClick={() => scrollTo(item.id)}
          className={cn(
            "rounded-md px-2 py-1 text-left text-[13px] leading-5 transition-colors",
            "focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-accent",
            item.level === 3 && "pl-5",
            item.id === activeId
              ? "bg-accent-soft font-medium text-accent"
              : "text-muted-foreground hover:text-foreground",
          )}
        >
          {item.text}
        </button>
      ))}
    </nav>
  );
}
