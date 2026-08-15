"use client";

import { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation } from "@tanstack/react-query";
import { Link2, Upload } from "lucide-react";
import { ApiError, importFile, importUrl } from "@/lib/api-client";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Tabs } from "@/components/ui/tabs";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { toast } from "@/components/ui/sonner";
import { cn } from "@/lib/utils";

// 后端默认 MAX_PDF_MB = 100（core/config.py），前端读不到该配置，这里写死对齐。
const MAX_PDF_BYTES = 100 * 1024 * 1024;

function errorMessage(err: unknown): string {
  if (err instanceof ApiError) return err.message;
  if (err instanceof Error) return err.message;
  return "提交失败，请稍后重试";
}

function formatSize(bytes: number): string {
  if (bytes >= 1024 * 1024) return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
  return `${Math.ceil(bytes / 1024)} KB`;
}

function validatePdf(file: File): string | null {
  if (!file.name.toLowerCase().endsWith(".pdf")) return "仅支持 PDF 文件";
  if (file.size > MAX_PDF_BYTES) return "文件超过 100MB 大小上限";
  return null;
}

function UrlTab() {
  const router = useRouter();
  const [url, setUrl] = useState("");

  const mutation = useMutation({
    mutationFn: importUrl,
    onSuccess: (res) => {
      toast.success("已加入处理队列");
      router.push(`/tasks?highlight=${res.job_id}`);
    },
    onError: (err) => toast.error(errorMessage(err)),
  });

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = url.trim();
    if (!trimmed) return;
    mutation.mutate(trimmed);
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-3">
      <Input
        value={url}
        onChange={(e) => setUrl(e.target.value)}
        placeholder="https://arxiv.org/abs/xxxx.xxxxx 或 PDF 直链"
        inputMode="url"
        aria-label="论文链接"
        className="h-11 text-[15px]"
      />
      <div className="flex items-center justify-between">
        <p className="text-xs text-muted-foreground">支持 arXiv 和直接 PDF URL。</p>
        <Button type="submit" disabled={!url.trim() || mutation.isPending}>
          {mutation.isPending ? "提交中…" : "开始处理"}
        </Button>
      </div>
      {mutation.isError && (
        <p className="text-sm text-danger">{errorMessage(mutation.error)}</p>
      )}
    </form>
  );
}

function UploadTab() {
  const router = useRouter();
  const [file, setFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);
  const [validationError, setValidationError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const mutation = useMutation({
    mutationFn: importFile,
    onSuccess: (res) => {
      toast.success("已加入处理队列");
      router.push(`/tasks?highlight=${res.job_id}`);
    },
    onError: (err) => toast.error(errorMessage(err)),
  });

  const pick = (candidate: File | null | undefined) => {
    if (!candidate) return;
    const problem = validatePdf(candidate);
    if (problem) {
      setValidationError(problem);
      setFile(null);
      return;
    }
    setValidationError(null);
    setFile(candidate);
  };

  return (
    <div className="flex flex-col gap-3">
      <div
        role="button"
        tabIndex={0}
        aria-label="选择或拖入 PDF 文件"
        onClick={() => inputRef.current?.click()}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            inputRef.current?.click();
          }
        }}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          pick(e.dataTransfer.files?.[0]);
        }}
        className={cn(
          "flex cursor-pointer flex-col items-center justify-center gap-2 rounded-lg border border-dashed px-6 py-14 text-center transition-colors",
          "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent",
          dragging
            ? "border-accent bg-accent-soft"
            : "border-border-strong bg-background hover:border-accent/50",
        )}
      >
        <Upload className="h-6 w-6 text-muted-foreground" />
        <p className="text-sm font-medium">Drop PDF here</p>
        <p className="text-xs text-muted-foreground">或点击选择 PDF 文件（≤ 100MB）</p>
      </div>
      <input
        ref={inputRef}
        type="file"
        accept="application/pdf,.pdf"
        className="hidden"
        aria-hidden="true"
        tabIndex={-1}
        onChange={(e) => {
          pick(e.target.files?.[0]);
          e.target.value = "";
        }}
      />

      {validationError && <p className="text-sm text-danger">{validationError}</p>}

      {file && (
        <div className="flex items-center justify-between rounded-lg border border-border bg-background px-4 py-3">
          <div className="flex min-w-0 flex-col">
            <span className="truncate text-sm font-medium">{file.name}</span>
            <span className="text-xs text-muted-foreground">{formatSize(file.size)}</span>
          </div>
          <Button
            onClick={() => mutation.mutate(file)}
            disabled={mutation.isPending}
          >
            {mutation.isPending ? "上传中…" : "开始处理"}
          </Button>
        </div>
      )}

      {mutation.isError && (
        <p className="text-sm text-danger">{errorMessage(mutation.error)}</p>
      )}
    </div>
  );
}

export default function ImportPage() {
  const [tab, setTab] = useState("url");

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-xl font-semibold">导入论文</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          导入后自动完成解析与知识提取，进度可在任务页查看。
        </p>
      </div>

      <Card>
        <CardHeader>
          <div className="flex items-center justify-between gap-4">
            <div className="flex flex-col gap-1">
              <CardTitle className="flex items-center gap-2">
                {tab === "url" ? (
                  <Link2 className="h-4 w-4 text-muted-foreground" />
                ) : (
                  <Upload className="h-4 w-4 text-muted-foreground" />
                )}
                {tab === "url" ? "通过链接导入" : "上传 PDF"}
              </CardTitle>
              <CardDescription>
                {tab === "url"
                  ? "粘贴论文链接，后台自动下载、解析并提取知识。"
                  : "拖拽或选择本地 PDF 文件上传。"}
              </CardDescription>
            </div>
            <Tabs
              tabs={[
                { value: "url", label: "URL" },
                { value: "upload", label: "上传 PDF" },
              ]}
              value={tab}
              onChange={setTab}
            />
          </div>
        </CardHeader>
        <CardContent>{tab === "url" ? <UrlTab /> : <UploadTab />}</CardContent>
      </Card>
    </div>
  );
}
