"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  Braces,
  FileText,
  MoreHorizontal,
  RefreshCw,
  Trash2,
  TriangleAlert,
} from "lucide-react";
import {
  ApiError,
  deletePaper,
  getAnalysis,
  getAnalysisMarkdown,
  getPaper,
  getParsedMarkdown,
  paperPdfUrl,
  reanalyzePaper,
} from "@/lib/api-client";
import { extractToc } from "@/lib/markdown-utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs } from "@/components/ui/tabs";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { toast } from "@/components/ui/sonner";
import { MarkdownReader } from "./markdown-reader";
import { MetadataSidebar } from "./metadata-sidebar";
import { PaperToc } from "./toc";

type TabValue = "knowledge" | "parsed" | "raw";

const TAB_ITEMS = [
  { value: "knowledge", label: "知识文档" },
  { value: "parsed", label: "解析原文" },
  { value: "raw", label: "Raw JSON" },
];

/** 「更多」下拉菜单：轻量手实现，无额外依赖。 */
function MoreMenu({
  onRawJson,
  onDelete,
}: {
  onRawJson: () => void;
  onDelete: () => void;
}) {
  const [open, setOpen] = useState(false);
  return (
    <div className="relative">
      <Button
        variant="secondary"
        size="icon"
        aria-label="更多操作"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        <MoreHorizontal className="h-4 w-4" />
      </Button>
      {open && (
        <>
          <div
            className="fixed inset-0 z-30"
            aria-hidden="true"
            onClick={() => setOpen(false)}
          />
          <div className="absolute right-0 z-40 mt-1 w-44 rounded-lg border border-border bg-surface p-1 shadow-popover">
            <button
              type="button"
              onClick={() => {
                setOpen(false);
                onRawJson();
              }}
              className="flex w-full items-center gap-2 rounded-md px-3 py-2 text-left text-sm transition-colors hover:bg-background focus-visible:outline-2 focus-visible:outline-accent"
            >
              <Braces className="h-4 w-4 text-muted-foreground" />
              Raw JSON 视图
            </button>
            <button
              type="button"
              onClick={() => {
                setOpen(false);
                onDelete();
              }}
              className="flex w-full items-center gap-2 rounded-md px-3 py-2 text-left text-sm text-danger transition-colors hover:bg-danger-soft focus-visible:outline-2 focus-visible:outline-accent"
            >
              <Trash2 className="h-4 w-4" />
              删除论文
            </button>
          </div>
        </>
      )}
    </div>
  );
}

function MarkdownState({
  isPending,
  error,
  children,
}: {
  isPending: boolean;
  error: unknown;
  children: React.ReactNode;
}) {
  if (isPending)
    return (
      <div className="flex flex-col gap-3">
        <Skeleton className="h-7 w-2/3" />
        <Skeleton className="h-4 w-full" />
        <Skeleton className="h-4 w-full" />
        <Skeleton className="h-4 w-5/6" />
        <Skeleton className="h-40 w-full" />
      </div>
    );
  if (error) {
    const message =
      error instanceof ApiError && error.httpStatus === 404
        ? error.message
        : `加载失败：${error instanceof Error ? error.message : "未知错误"}`;
    return (
      <div className="rounded-lg border border-border bg-surface px-4 py-8 text-center text-sm text-muted-foreground">
        {message}
      </div>
    );
  }
  return <>{children}</>;
}

export function PaperDetail({ paperId }: { paperId: string }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<TabValue>("knowledge");
  const [confirmReanalyze, setConfirmReanalyze] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const detail = useQuery({
    queryKey: ["paper", paperId],
    queryFn: () => getPaper(paperId),
    retry: (failureCount, err) =>
      !(err instanceof ApiError && err.httpStatus < 500) && failureCount < 1,
  });

  const manifest = detail.data?.manifest;
  const entry = detail.data?.entry ?? null;
  const analysisFailed = manifest?.status === "FAILED";

  const analysisMd = useQuery({
    queryKey: ["paper", paperId, "analysis-md"],
    queryFn: () => getAnalysisMarkdown(paperId),
    enabled: tab === "knowledge" && !analysisFailed && !!manifest,
    retry: false,
  });

  const parsedMd = useQuery({
    queryKey: ["paper", paperId, "parsed-md"],
    queryFn: () => getParsedMarkdown(paperId),
    enabled: tab === "parsed" && !!manifest,
    retry: false,
  });

  const rawJson = useQuery({
    queryKey: ["paper", paperId, "analysis-json"],
    queryFn: () => getAnalysis(paperId),
    enabled: tab === "raw" && !!manifest,
    retry: false,
  });

  const tocItems = useMemo(
    () => (analysisMd.data ? extractToc(analysisMd.data) : []),
    [analysisMd.data],
  );

  const reanalyze = useMutation({
    mutationFn: () => reanalyzePaper(paperId),
    onSuccess: () => {
      toast.success("已加入重新分析队列，可在任务页查看进度");
      setConfirmReanalyze(false);
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "重新分析提交失败");
      setConfirmReanalyze(false);
    },
  });

  const remove = useMutation({
    mutationFn: () => deletePaper(paperId),
    onSuccess: () => {
      toast.success("论文已删除");
      queryClient.invalidateQueries({ queryKey: ["papers"] });
      router.push("/library");
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "删除失败");
      setConfirmDelete(false);
    },
  });

  // ---------- 404 / 加载中 ----------

  if (detail.isPending) {
    return (
      <div className="flex flex-col gap-4">
        <Skeleton className="h-8 w-2/3" />
        <Skeleton className="h-4 w-1/3" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }

  if (detail.isError || !manifest) {
    const notFound =
      detail.error instanceof ApiError &&
      (detail.error.httpStatus === 404 || detail.error.httpStatus === 400);
    return (
      <div className="flex flex-col items-center gap-4 rounded-lg border border-dashed border-border-strong bg-surface px-6 py-20 text-center">
        <p className="text-sm font-medium">
          {notFound ? "论文不存在" : "加载失败"}
        </p>
        <p className="text-sm text-muted-foreground">
          {notFound
            ? "它可能已被删除，或链接有误。"
            : detail.error instanceof Error
              ? detail.error.message
              : "未知错误"}
        </p>
        <Button variant="secondary" onClick={() => router.push("/library")}>
          返回论文库
        </Button>
      </div>
    );
  }

  const title = entry?.title || manifest.paper_id;
  const metaLine = [
    entry?.authors
      ? entry.authors.split(/[;,]/).map((a) => a.trim()).filter(Boolean).slice(0, 3).join(", ") +
        (entry.authors.split(/[;,]/).filter((a) => a.trim()).length > 3 ? " 等" : "")
      : null,
    entry?.year || null,
    entry?.venue || null,
  ]
    .filter(Boolean)
    .join(" · ");
  const headerTags = (entry?.method_tags ?? "")
    .split(";")
    .map((t) => t.trim())
    .filter(Boolean)
    .slice(0, 4);

  return (
    <div className="flex flex-col gap-6">
      {/* Header */}
      <div className="flex flex-col gap-3">
        <Link
          href="/library"
          className="inline-flex w-fit items-center gap-1 text-xs text-muted-foreground transition-colors hover:text-foreground"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          返回论文库
        </Link>
        <div className="flex items-start justify-between gap-6">
          <div className="flex min-w-0 flex-col gap-2">
            <h1 className="text-2xl font-semibold leading-snug">{title}</h1>
            {metaLine && (
              <p className="text-sm text-muted-foreground">{metaLine}</p>
            )}
            {headerTags.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {headerTags.map((tag) => (
                  <Badge key={tag}>{tag}</Badge>
                ))}
              </div>
            )}
          </div>
          <div className="flex shrink-0 items-center gap-2">
            <a
              href={paperPdfUrl(paperId)}
              target="_blank"
              rel="noreferrer"
              className="inline-flex h-9 items-center gap-2 rounded-md border border-border bg-surface px-4 text-sm font-medium transition-colors hover:bg-background"
            >
              <FileText className="h-4 w-4" />
              打开 PDF
            </a>
            <Button variant="secondary" onClick={() => setConfirmReanalyze(true)}>
              <RefreshCw className="h-4 w-4" />
              重新分析
            </Button>
            <MoreMenu
              onRawJson={() => setTab("raw")}
              onDelete={() => setConfirmDelete(true)}
            />
          </div>
        </div>
        <Tabs
          tabs={TAB_ITEMS}
          value={tab}
          onChange={(v) => setTab(v as TabValue)}
        />
      </div>

      {/* 三栏：TOC / 内容 / Metadata */}
      <div className="grid grid-cols-1 gap-8 lg:grid-cols-[200px_minmax(0,1fr)] xl:grid-cols-[200px_minmax(0,1fr)_260px]">
        <div className="hidden lg:block">
          <div className="sticky top-6">
            {tab === "knowledge" && <PaperToc items={tocItems} />}
          </div>
        </div>

        <div className="min-w-0">
          {tab === "knowledge" &&
            (analysisFailed ? (
              <div className="flex flex-col items-start gap-4 rounded-lg border border-warning/40 bg-warning-soft px-5 py-6">
                <div className="flex items-start gap-3">
                  <TriangleAlert className="mt-0.5 h-5 w-5 shrink-0 text-warning" />
                  <div className="flex flex-col gap-1">
                    <p className="text-sm font-medium">AI 分析失败</p>
                    <p className="text-sm text-muted-foreground">
                      论文解析完成，但 AI 分析失败。你的 PDF 和 MinerU
                      解析结果已保存，不需要重新解析。
                    </p>
                  </div>
                </div>
                <Button onClick={() => setConfirmReanalyze(true)}>
                  <RefreshCw className="h-4 w-4" />
                  重新分析
                </Button>
              </div>
            ) : (
              <MarkdownState isPending={analysisMd.isPending} error={analysisMd.error}>
                {analysisMd.data && (
                  <MarkdownReader markdown={analysisMd.data} paperId={paperId} />
                )}
              </MarkdownState>
            ))}

          {tab === "parsed" && (
            <MarkdownState isPending={parsedMd.isPending} error={parsedMd.error}>
              {parsedMd.data && (
                <MarkdownReader markdown={parsedMd.data} paperId={paperId} />
              )}
            </MarkdownState>
          )}

          {tab === "raw" && (
            <MarkdownState isPending={rawJson.isPending} error={rawJson.error}>
              {rawJson.data && (
                <pre className="overflow-x-auto rounded-lg border border-border bg-surface p-4 text-xs leading-6">
                  {JSON.stringify(rawJson.data, null, 2)}
                </pre>
              )}
            </MarkdownState>
          )}
        </div>

        <div className="hidden xl:block">
          <div className="sticky top-6">
            <MetadataSidebar entry={entry} manifest={manifest} />
          </div>
        </div>
      </div>

      {/* 窄屏 Metadata 折叠到底部 */}
      <div className="rounded-lg border border-border bg-surface p-5 xl:hidden">
        <MetadataSidebar entry={entry} manifest={manifest} />
      </div>

      {/* 重新分析确认 */}
      <Dialog open={confirmReanalyze} onOpenChange={setConfirmReanalyze}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>重新分析</DialogTitle>
            <DialogDescription>
              将使用当前 Prompt 重新分析「{title}」。已有的分析结果会归档到历史版本。
              该操作会调用大模型 API。
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="secondary" onClick={() => setConfirmReanalyze(false)}>
              取消
            </Button>
            <Button disabled={reanalyze.isPending} onClick={() => reanalyze.mutate()}>
              {reanalyze.isPending ? "提交中…" : "确认重新分析"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* 删除确认 */}
      <Dialog open={confirmDelete} onOpenChange={setConfirmDelete}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>删除论文</DialogTitle>
            <DialogDescription>
              将删除「{title}」的本地全部产物（PDF、解析结果、分析结果与目录记录），
              该操作不可恢复。
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="secondary" onClick={() => setConfirmDelete(false)}>
              取消
            </Button>
            <Button
              variant="danger"
              disabled={remove.isPending}
              onClick={() => remove.mutate()}
            >
              {remove.isPending ? "删除中…" : "确认删除"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
