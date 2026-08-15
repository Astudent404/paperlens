"use client";

import Link from "next/link";
import { Suspense, useEffect, useRef } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { listJobs, listPapers, retryJob } from "@/lib/api-client";
import type { JobResponse } from "@/lib/types";
import { isJobActive, isJobDone, isJobFailed, jobStatusLabel } from "@/lib/constants";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { toast } from "@/components/ui/sonner";
import { cn } from "@/lib/utils";

function statusBadge(job: JobResponse) {
  if (isJobDone(job.status)) return <Badge variant="success">已完成</Badge>;
  if (job.status === "INTERRUPTED") return <Badge variant="warning">已中断</Badge>;
  if (job.status.startsWith("FAILED"))
    return <Badge variant="danger">{jobStatusLabel(job.status)}</Badge>;
  if (job.status === "PENDING") return <Badge>排队中</Badge>;
  return (
    <Badge variant="accent">
      <span className="mr-1 h-1.5 w-1.5 animate-pulse rounded-full bg-accent" />
      进行中
    </Badge>
  );
}

function JobCard({
  job,
  title,
  highlighted,
}: {
  job: JobResponse;
  title: string | null;
  highlighted: boolean;
}) {
  const queryClient = useQueryClient();
  const retry = useMutation({
    mutationFn: () => retryJob(job.job_id),
    onSuccess: () => {
      toast.success("已重新排队");
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
    },
    onError: (err) =>
      toast.error(err instanceof Error ? err.message : "重试失败"),
  });

  return (
    <div
      id={`job-${job.job_id}`}
      className={cn(
        "flex flex-col gap-2 rounded-lg border bg-surface px-4 py-3 transition-colors",
        highlighted ? "border-accent" : "border-border",
      )}
    >
      <div className="flex items-center justify-between gap-4">
        <div className="flex min-w-0 items-center gap-3">
          {statusBadge(job)}
          {job.paper_id ? (
            <Link
              href={`/papers/${job.paper_id}`}
              className="truncate text-sm font-medium hover:text-accent"
            >
              {title ?? job.paper_id}
            </Link>
          ) : (
            <span className="truncate text-sm text-muted-foreground">
              {job.current_step || "导入任务"}
            </span>
          )}
        </div>
        <div className="flex shrink-0 items-center gap-3">
          <span className="text-xs text-muted-foreground">
            {new Date(job.created_at).toLocaleString("zh-CN")}
          </span>
          {isJobFailed(job.status) && (
            <Button
              variant="secondary"
              size="sm"
              disabled={retry.isPending}
              onClick={() => retry.mutate()}
            >
              {retry.isPending ? "提交中…" : "重试"}
            </Button>
          )}
          {isJobDone(job.status) && job.paper_id && (
            <Link
              href={`/papers/${job.paper_id}`}
              className="inline-flex h-8 items-center rounded-md border border-border bg-surface px-3 text-xs font-medium transition-colors hover:bg-background"
            >
              打开论文
            </Link>
          )}
        </div>
      </div>
      <div className="flex items-center gap-3">
        <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-border/60">
          <div
            className={cn(
              "h-full rounded-full transition-[width]",
              isJobFailed(job.status) ? "bg-danger" : "bg-accent",
            )}
            style={{ width: `${job.progress}%` }}
          />
        </div>
        <span className="w-10 text-right text-xs text-muted-foreground">
          {job.progress}%
        </span>
      </div>
      <div className="flex items-center justify-between gap-4">
        <p className="truncate text-xs text-muted-foreground">
          {job.current_step || jobStatusLabel(job.status)}
        </p>
      </div>
      {isJobFailed(job.status) && job.error && (
        <p className="text-xs text-danger">{job.error}</p>
      )}
    </div>
  );
}

function JobGroup({
  title,
  jobs,
  titles,
  highlightId,
}: {
  title: string;
  jobs: JobResponse[];
  titles: Map<string, string>;
  highlightId: string | null;
}) {
  if (jobs.length === 0) return null;
  return (
    <section className="flex flex-col gap-2">
      <h2 className="text-sm font-medium text-muted-foreground">
        {title}（{jobs.length}）
      </h2>
      <div className="flex flex-col gap-2">
        {jobs.map((job) => (
          <JobCard
            key={job.job_id}
            job={job}
            title={job.paper_id ? (titles.get(job.paper_id) ?? null) : null}
            highlighted={job.job_id === highlightId}
          />
        ))}
      </div>
    </section>
  );
}

function TasksInner() {
  const searchParams = useSearchParams();
  const highlightId = searchParams.get("highlight");
  const scrolledRef = useRef(false);

  const { data, isPending, isError, error, refetch } = useQuery({
    queryKey: ["jobs"],
    queryFn: listJobs,
    refetchInterval: 2_000,
  });

  // 任务卡片标题：从论文目录按 paper_id 关联
  const { data: papers } = useQuery({
    queryKey: ["papers", "titles"],
    queryFn: () => listPapers({}),
    refetchInterval: 10_000,
  });
  const titles = new Map((papers ?? []).map((p) => [p.paper_id, p.title]));

  // ?highlight=<job_id>：数据到达后滚动到对应卡片
  useEffect(() => {
    if (!highlightId || !data || scrolledRef.current) return;
    if (!data.some((job) => job.job_id === highlightId)) return;
    scrolledRef.current = true;
    document
      .getElementById(`job-${highlightId}`)
      ?.scrollIntoView({ behavior: "smooth", block: "center" });
  }, [highlightId, data]);

  const sorted = [...(data ?? [])].sort((a, b) =>
    b.created_at.localeCompare(a.created_at),
  );
  const active = sorted.filter((j) => isJobActive(j.status));
  const failed = sorted.filter((j) => isJobFailed(j.status));
  const done = sorted.filter((j) => isJobDone(j.status));

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-xl font-semibold">任务</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          导入与分析流水线的执行进度（每 2 秒自动刷新）。
        </p>
      </div>

      {isPending && (
        <div className="flex flex-col gap-2">
          {Array.from({ length: 3 }).map((_, i) => (
            <Skeleton key={i} className="h-20 w-full" />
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

      {data && sorted.length === 0 && (
        <div className="rounded-lg border border-dashed border-border-strong bg-surface px-6 py-16 text-center">
          <p className="text-sm font-medium">暂无任务</p>
          <p className="mt-1 text-sm text-muted-foreground">
            导入论文后，处理进度会显示在这里。
          </p>
        </div>
      )}

      {data && sorted.length > 0 && (
        <>
          <JobGroup title="进行中" jobs={active} titles={titles} highlightId={highlightId} />
          <JobGroup title="失败" jobs={failed} titles={titles} highlightId={highlightId} />
          <JobGroup title="已完成" jobs={done} titles={titles} highlightId={highlightId} />
        </>
      )}
    </div>
  );
}

export default function TasksPage() {
  return (
    <Suspense
      fallback={
        <div className="flex flex-col gap-2">
          {Array.from({ length: 3 }).map((_, i) => (
            <Skeleton key={i} className="h-20 w-full" />
          ))}
        </div>
      }
    >
      <TasksInner />
    </Suspense>
  );
}
