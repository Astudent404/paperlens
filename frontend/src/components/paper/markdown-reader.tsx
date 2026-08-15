"use client";

import ReactMarkdown, { defaultUrlTransform } from "react-markdown";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import rehypeKatex from "rehype-katex";
import "katex/dist/katex.min.css";
import { rewriteAssetSrc } from "@/lib/markdown-utils";

type HeadingProps = React.ComponentPropsWithoutRef<"h2"> & {
  node?: { position?: { start?: { line?: number } } };
};

function headingId(node: HeadingProps["node"]): string | undefined {
  const line = node?.position?.start?.line;
  return line ? `h-${line}` : undefined;
}

/**
 * 知识文档渲染器。排版样式见 globals.css 的 .md-body。
 * 相对图片路径经 rewriteAssetSrc 映射到 backend assets 端点。
 */
export function MarkdownReader({
  markdown,
  paperId,
}: {
  markdown: string;
  paperId?: string;
}) {
  return (
    <div className="md-body">
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[rehypeKatex]}
        components={{
          h2: ({ node, ...props }: HeadingProps) => (
            <h2 id={headingId(node)} {...props} />
          ),
          h3: ({ node, ...props }: HeadingProps) => (
            <h3 id={headingId(node)} {...props} />
          ),
          a: (props) => {
            const { node, ...rest } = props;
            void node;
            return <a {...rest} target="_blank" rel="noreferrer" />;
          },
          img: (props) => {
            const { node, src, alt, ...rest } = props;
            void node;
            const resolved =
              typeof src === "string" && paperId
                ? rewriteAssetSrc(src, paperId)
                : typeof src === "string"
                  ? defaultUrlTransform(src)
                  : undefined;
            // 内容来自本地 workspace 产物，不用 next/image 优化
            // eslint-disable-next-line @next/next/no-img-element
            return <img src={resolved} alt={alt ?? ""} loading="lazy" {...rest} />;
          },
        }}
      >
        {markdown}
      </ReactMarkdown>
    </div>
  );
}
