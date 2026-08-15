"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import {
  ExternalLink,
  FilePlus2,
  FileText,
  RefreshCw,
} from "lucide-react";
import { listPapers, paperPdfUrl, reanalyzePaper } from "@/lib/api-client";
import type { CatalogEntry, PaperSort } from "@/lib/types";
import { CATEGORIES, PAPER_STATUS_OPTIONS, paperStatusLabel } from "@/lib/constants";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { toast } from "@/components/ui/sonner";

function StatusBadge({ status }: { status: string }) {
  if (status === "READY")
    return (
      <Badge variant="success">
        <span className="mr-1 h-1.5 w-1.5 rounded-full bg-success" />
        已完成
      </Badge>
    );
  if (status === "FAILED") return <Badge variant="danger">失败</Badge>;
  if (["INGESTING", "PARSING", "PARSED", "ANALYZING", "DOWNLOADED"].includes(status))
    return (
      <Badge variant="warning">
        <span className="mr-1 h-1.5 w-1.5 animate-pulse rounded-full bg-warning" />
        {paperStatusLabel(status)}
      </Badge>
    );
  return <Badge>{paperStatusLabel(status)}</Badge>;
}

function authorsShort(authors: string): string {
  if (!authors) return "—";
  const list = authors.split(/[;,]/).map((a) => a.trim()).filter(Boolean);
  if (list.length <= 2) return list.join(", ");
  return `${list.slice(0, 2).join(", ")} 等`;
}

function tagBadges(methodTags: string) {
  const tags = methodTags.split(";").map((t) => t.trim()).filter(Boolean);
  if (tags.length === 0) return <span className="text-muted-foreground">—</span>;
  return (
    <span className="flex flex-wrap gap-1">
      {tags.slice(0, 2).map((tag) => (
        <Badge key={tag}>{tag}</Badge>
      ))}
      {tags.length > 2 && <Badge>+{tags.length - 2}</Badge>}
    </span>
  );
}

export default function LibraryPage() {
  const router = useRouter();
  const queryClient = useQueryClient();

  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [category, setCategory] = useState("");
  const [status, setStatus] = useState("");
  const [year, setYear] = useState("");
  const [sort, setSort] = useState<PaperSort>("imported_at_desc");
  const [reanalyzeTarget, setReanalyzeTarget] = useState<CatalogEntry | null>(null);

  // 搜索防抖 300ms
  useEffect(() => {
    const timer = setTimeout(() => setDebouncedSearch(search.trim()), 300);
    return () => clearTimeout(timer);
  }, [search]);

  const yearNumber = /^\d{4}$/.test(year.trim()) ? Number(year.trim()) : undefined;

  const { data, isPending, isError, error, refetch } = useQuery({
    queryKey: ["papers", { debouncedSearch, category, status, yearNumber, sort }],
    queryFn: () =>
      listPapers({
        search: debouncedSearch || undefined,
        category: category || undefined,
        status: status || undefined,
        year: yearNumber,
        sort,
      }),
  });

  const reanalyze = useMutation({
    mutationFn: (paperId: string) => reanalyzePaper(paperId),
    onSuccess: () => {
      toast.success("已加入重新分析队列，可在任务页查看进度");
      setReanalyzeTarget(null);
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "重新分析提交失败");
      setReanalyzeTarget(null);
    },
  });

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold">论文库</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            管理已经解析和提取的论文知识。
          </p>
        </div>
        <Link
          href="/import"
          className="inline-flex h-9 shrink-0 items-center justify-center gap-2 rounded-md bg-accent px-4 text-sm font-medium text-accent-foreground transition-colors hover:bg-accent-hover"
        >
          <FilePlus2 className="h-4 w-4" />
          导入论文
        </Link>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <Input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="搜索标题、作者、标签…"
          aria-label="搜索论文"
          className="w-64"
        />
        <Select
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          aria-label="按分类筛选"
        >
          <option value="">全部分类</option>
          {CATEGORIES.map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </Select>
        <Select
          value={status}
          onChange={(e) => setStatus(e.target.value)}
          aria-label="按状态筛选"
        >
          {PAPER_STATUS_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>{o.label}</option>
          ))}
        </Select>
        <Input
          value={year}
          onChange={(e) => setYear(e.target.value.replace(/[^\d]/g, "").slice(0, 4))}
          placeholder="年份"
          aria-label="按年份筛选"
          inputMode="numeric"
          className="w-24"
        />
        <Select
          value={sort}
          onChange={(e) => setSort(e.target.value as PaperSort)}
          aria-label="排序方式"
        >
          <option value="imported_at_desc">按导入时间</option>
          <option value="year_desc">按年份（新→旧）</option>
          <option value="year_asc">按年份（旧→新）</option>
          <option value="title_asc">按标题</option>
        </Select>
      </div>

      {isPending && (
        <div className="flex flex-col gap-2">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-14 w-full" />
          ))}
        </div>
      )}

      {isError && (
        <div className="flex items-center justify-between rounded-lg border border-danger/30 bg-danger-soft px-4 py-3">
          <span className="text-sm text-danger">
            加载失败：{error instanceof Error ? error.message : "未知错误"}
          </span>
          <Button variant="secondary" size="sm" onClick={() => refetch()}>
            重试
          </Button>
        </div>
      )}

      {data && data.length === 0 && (
        <div className="flex flex-col items-center gap-4 rounded-lg border border-dashed border-border-strong bg-surface px-6 py-16 text-center">
          <div className="flex flex-col gap-1">
            <p className="text-sm font-medium">
              {debouncedSearch || category || status || yearNumber
                ? "没有符合条件的论文"
                : "还没有论文"}
            </p>
            <p className="text-sm text-muted-foreground">
              {debouncedSearch || category || status || yearNumber
                ? "试试调整筛选条件。"
                : "粘贴 arXiv 或 PDF 链接，或直接上传一篇论文开始。"}
            </p>
          </div>
          {!(debouncedSearch || category || status || yearNumber) && (
            <Link
              href="/import"
              className="inline-flex h-9 items-center justify-center gap-2 rounded-md bg-accent px-4 text-sm font-medium text-accent-foreground transition-colors hover:bg-accent-hover"
            >
              <FilePlus2 className="h-4 w-4" />
              导入第一篇论文
            </Link>
          )}
        </div>
      )}

      {data && data.length > 0 && (
        <div className="overflow-x-auto rounded-lg border border-border bg-surface">
          <table className="w-full min-w-[900px]">
            <thead>
              <tr className="border-b border-border bg-background text-left">
                <th className="px-4 py-2.5 text-xs font-medium text-muted-foreground">标题</th>
                <th className="w-40 px-4 py-2.5 text-xs font-medium text-muted-foreground">作者</th>
                <th className="w-14 px-4 py-2.5 text-xs font-medium text-muted-foreground">年份</th>
                <th className="w-32 px-4 py-2.5 text-xs font-medium text-muted-foreground">一级分类</th>
                <th className="w-44 px-4 py-2.5 text-xs font-medium text-muted-foreground">Tags</th>
                <th className="w-24 px-4 py-2.5 text-xs font-medium text-muted-foreground">状态</th>
                <th className="w-28 px-4 py-2.5 text-xs font-medium text-muted-foreground">导入时间</th>
                <th className="w-28 px-4 py-2.5" aria-label="操作" />
              </tr>
            </thead>
            <tbody>
              {data.map((paper) => (
                <tr key={paper.paper_id} className="group border-b border-border last:border-0 hover:bg-background/60">
                  <td className="max-w-72 px-4 py-3">
                    <Link
                      href={`/papers/${paper.paper_id}`}
                      className="block truncate text-sm font-medium hover:text-accent"
                      title={paper.title}
                    >
                      {paper.title || "（未命名）"}
                    </Link>
                  </td>
                  <td className="max-w-40 truncate px-4 py-3 text-sm text-muted-foreground" title={paper.authors}>
                    {authorsShort(paper.authors)}
                  </td>
                  <td className="px-4 py-3 text-sm text-muted-foreground">{paper.year || "—"}</td>
                  <td className="max-w-32 truncate px-4 py-3 text-sm text-muted-foreground">
                    {paper.primary_category || "—"}
                  </td>
                  <td className="px-4 py-3">{tagBadges(paper.method_tags)}</td>
                  <td className="px-4 py-3"><StatusBadge status={paper.status} /></td>
                  <td className="px-4 py-3 text-sm text-muted-foreground">
                    {paper.imported_at ? paper.imported_at.slice(0, 10) : "—"}
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex items-center justify-end gap-1 opacity-0 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100">
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label="打开论文详情"
                        onClick={() => router.push(`/papers/${paper.paper_id}`)}
                      >
                        <ExternalLink className="h-4 w-4" />
                      </Button>
                      <a
                        href={paperPdfUrl(paper.paper_id)}
                        target="_blank"
                        rel="noreferrer"
                        aria-label="查看原文 PDF"
                        className="inline-flex h-9 w-9 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-border/40 hover:text-foreground focus-visible:outline-2 focus-visible:outline-accent"
                      >
                        <FileText className="h-4 w-4" />
                      </a>
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label="重新分析"
                        onClick={() => setReanalyzeTarget(paper)}
                      >
                        <RefreshCw className="h-4 w-4" />
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Dialog open={reanalyzeTarget !== null} onOpenChange={(open) => !open && setReanalyzeTarget(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>重新分析</DialogTitle>
            <DialogDescription>
              将使用当前 Prompt 重新分析「{reanalyzeTarget?.title || reanalyzeTarget?.paper_id}」。
              已有的分析结果会归档到历史版本。该操作会调用大模型 API。
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="secondary" onClick={() => setReanalyzeTarget(null)}>
              取消
            </Button>
            <Button
              disabled={reanalyze.isPending}
              onClick={() => reanalyzeTarget && reanalyze.mutate(reanalyzeTarget.paper_id)}
            >
              {reanalyze.isPending ? "提交中…" : "确认重新分析"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
