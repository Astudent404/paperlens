"use client";

import { useState } from "react";
import { Check, Copy } from "lucide-react";
import type { CatalogEntry, PaperManifest } from "@/lib/types";
import { paperStatusLabel } from "@/lib/constants";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="text-sm leading-6">{children}</dd>
    </div>
  );
}

function formatTime(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("zh-CN");
}

function Sha256({ value }: { value: string }) {
  const [copied, setCopied] = useState(false);
  if (!value) return <span>—</span>;
  const short = `${value.slice(0, 10)}…`;
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // 剪贴板不可用时静默
    }
  };
  return (
    <span className="flex items-center gap-1.5">
      <code className="text-xs" title={value}>{short}</code>
      <button
        type="button"
        onClick={copy}
        aria-label="复制 SHA256"
        className="rounded p-0.5 text-muted-foreground transition-colors hover:text-foreground focus-visible:outline-2 focus-visible:outline-accent"
      >
        {copied ? <Check className="h-3.5 w-3.5 text-success" /> : <Copy className="h-3.5 w-3.5" />}
      </button>
    </span>
  );
}

/** 详情页右侧 Metadata 侧栏（§74）：entry（目录行）+ manifest（提取元数据）。 */
export function MetadataSidebar({
  entry,
  manifest,
}: {
  entry: CatalogEntry | null;
  manifest: PaperManifest;
}) {
  const tags = (entry?.method_tags ?? "")
    .split(";")
    .map((t) => t.trim())
    .filter(Boolean);

  return (
    <aside className="flex flex-col gap-5">
      <dl className="flex flex-col gap-4">
        <Field label="状态">{paperStatusLabel(manifest.status)}</Field>
        <Field label="一级分类">{entry?.primary_category || "—"}</Field>
        {entry?.secondary_category && (
          <Field label="二级分类">{entry.secondary_category}</Field>
        )}
        {tags.length > 0 && (
          <Field label="Tags">
            <span className="flex flex-wrap gap-1">
              {tags.slice(0, 6).map((tag) => (
                <Badge key={tag}>{tag}</Badge>
              ))}
              {tags.length > 6 && <Badge>+{tags.length - 6}</Badge>}
            </span>
          </Field>
        )}
        <Field label="年份">{entry?.year || "—"}</Field>
        <Field label="Venue">{entry?.venue || "—"}</Field>
        <Field label="DOI">
          {entry?.doi ? (
            <a
              href={`https://doi.org/${entry.doi}`}
              target="_blank"
              rel="noreferrer"
              className="break-all text-accent hover:underline"
            >
              {entry.doi}
            </a>
          ) : (
            "—"
          )}
        </Field>
        <Field label="arXiv">
          {manifest.arxiv_id || entry?.arxiv_id ? (
            <a
              href={`https://arxiv.org/abs/${manifest.arxiv_id ?? entry?.arxiv_id}`}
              target="_blank"
              rel="noreferrer"
              className="text-accent hover:underline"
            >
              {manifest.arxiv_id ?? entry?.arxiv_id}
            </a>
          ) : (
            "—"
          )}
        </Field>
      </dl>
      <Separator />
      <dl className="flex flex-col gap-4">
        <Field label="分析模型">{manifest.model ?? entry?.model ?? "—"}</Field>
        <Field label="Prompt Version">
          {manifest.prompt_version ?? entry?.prompt_version ?? "—"}
        </Field>
        <Field label="分析时间">
          {formatTime(manifest.analysis_finished_at ?? entry?.analyzed_at)}
        </Field>
        <Field label="导入时间">{formatTime(entry?.imported_at ?? manifest.created_at)}</Field>
        <Field label="SHA256">
          <Sha256 value={manifest.file_sha256 ?? entry?.sha256 ?? ""} />
        </Field>
      </dl>
    </aside>
  );
}
