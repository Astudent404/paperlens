"use client";

import { useQuery } from "@tanstack/react-query";
import { getSystemStatus } from "@/lib/api-client";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

const ITEM_LABELS: { key: "backend" | "workspace" | "mineru" | "deepseek_configured"; label: string }[] = [
  { key: "backend", label: "后端服务" },
  { key: "workspace", label: "工作区可写" },
  { key: "mineru", label: "MinerU 可用" },
  { key: "deepseek_configured", label: "DeepSeek 已配置" },
];

export function SystemStatus() {
  const { data, isError } = useQuery({
    queryKey: ["system-status"],
    queryFn: getSystemStatus,
    refetchInterval: 30_000,
  });

  const abnormalItems = isError
    ? ["后端服务不可达"]
    : data
      ? ITEM_LABELS.filter(({ key }) => !data[key]).map(({ label }) => label)
      : [];

  const healthy = !isError && abnormalItems.length === 0;

  const indicator = (
    <span className="flex items-center gap-2 rounded-md px-2 py-1 text-xs text-muted-foreground">
      <span
        className={cn(
          "h-2 w-2 rounded-full",
          healthy ? "bg-success" : "bg-warning",
        )}
      />
      {data || isError ? (healthy ? "系统正常" : "存在异常") : "检测中…"}
    </span>
  );

  if (healthy || (!data && !isError)) return indicator;

  return (
    <Tooltip>
      <TooltipTrigger asChild>{indicator}</TooltipTrigger>
      <TooltipContent>
        <div className="flex flex-col gap-1">
          <span className="font-medium">异常项：</span>
          {abnormalItems.map((label) => (
            <span key={label}>· {label}</span>
          ))}
        </div>
      </TooltipContent>
    </Tooltip>
  );
}
