"use client";

import { useQuery } from "@tanstack/react-query";
import { Check, X } from "lucide-react";
import { getSystemStatus } from "@/lib/api-client";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

const ITEMS = [
  {
    key: "backend",
    label: "Backend",
    hint: "FastAPI 后端进程运行中",
    guidance: "请启动后端：cd backend && uv run uvicorn paperlens.main:app --port 8200",
  },
  {
    key: "mineru",
    label: "MinerU",
    hint: "PDF 解析命令可用",
    guidance: "MinerU 不可用，请确认已安装并在 PATH 上（或在 .env 配置 MINERU_COMMAND）。",
  },
  {
    key: "deepseek_configured",
    label: "DeepSeek API",
    hint: "知识提取所用的大模型凭证",
    guidance: "请在 .env 中设置 DEEPSEEK_API_KEY。",
  },
  {
    key: "workspace",
    label: "Workspace",
    hint: "论文与产物的工作目录可读写",
    guidance: "工作区不可写，请检查 workspace 目录的路径与权限。",
  },
] as const;

type ItemKey = (typeof ITEMS)[number]["key"];

export default function SettingsPage() {
  const { data, isPending, isError, error, refetch } = useQuery({
    queryKey: ["system-status"],
    queryFn: getSystemStatus,
  });

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-xl font-semibold">设置</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          运行环境检查与基础配置。
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Environment</CardTitle>
          <CardDescription>
            任一组件异常时，导入与知识提取流程可能不可用。
          </CardDescription>
        </CardHeader>
        <CardContent>
          {isPending && (
            <div className="flex flex-col gap-2">
              {Array.from({ length: 4 }).map((_, i) => (
                <Skeleton key={i} className="h-12 w-full" />
              ))}
            </div>
          )}

          {isError && (
            <div className="flex items-center justify-between rounded-lg border border-danger/30 bg-danger-soft px-4 py-3">
              <span className="text-sm text-danger">
                无法获取状态（后端可能未运行）：
                {error instanceof Error ? error.message : "未知错误"}
              </span>
              <Button variant="secondary" size="sm" onClick={() => refetch()}>
                重试
              </Button>
            </div>
          )}

          {data && (
            <ul className="flex flex-col divide-y divide-border">
              {ITEMS.map(({ key, label, hint, guidance }) => {
                const ok = data[key as ItemKey];
                return (
                  <li key={key} className="flex items-start gap-3 py-3.5">
                    <span
                      className={
                        ok
                          ? "mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-success-soft text-success"
                          : "mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-danger-soft text-danger"
                      }
                    >
                      {ok ? (
                        <Check className="h-3.5 w-3.5" />
                      ) : (
                        <X className="h-3.5 w-3.5" />
                      )}
                    </span>
                    <div className="flex flex-col gap-0.5">
                      <span className="text-sm font-medium">{label}</span>
                      <span className="text-xs text-muted-foreground">{hint}</span>
                      {!ok && (
                        <span className="mt-1 text-xs text-danger">{guidance}</span>
                      )}
                    </div>
                    <span
                      className={
                        ok
                          ? "ml-auto text-xs text-success"
                          : "ml-auto text-xs text-danger"
                      }
                    >
                      {ok ? "正常" : "异常"}
                    </span>
                  </li>
                );
              })}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
