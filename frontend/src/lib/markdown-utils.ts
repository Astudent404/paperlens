/** 从 Markdown 提取 H2/H3 目录。id 用行号（h-<line>），与
 * markdown-reader 中 heading renderer 的 node.position.start.line 一致。 */

export interface TocItem {
  id: string;
  text: string;
  level: 2 | 3;
}

const HEADING_RE = /^(#{2,3})\s+(.+?)\s*#*\s*$/;

export function extractToc(markdown: string): TocItem[] {
  const items: TocItem[] = [];
  let inFence = false;
  markdown.split("\n").forEach((line, index) => {
    const trimmed = line.trim();
    if (trimmed.startsWith("```")) {
      inFence = !inFence;
      return;
    }
    if (inFence) return;
    const match = HEADING_RE.exec(trimmed);
    if (!match) return;
    items.push({
      id: `h-${index + 1}`,
      text: match[2].replace(/[*`[\]]/g, ""),
      level: match[1].length as 2 | 3,
    });
  });
  return items;
}

/** 把 markdown 里的相对图片路径重写为 backend assets 端点 URL。 */
export function rewriteAssetSrc(src: string, paperId: string): string {
  if (/^(https?:)?\/\//.test(src) || src.startsWith("data:")) return src;
  let path = src;
  while (path.startsWith("../")) path = path.slice(3);
  if (path.startsWith("./")) path = path.slice(2);
  if (path.startsWith("parsed/")) path = path.slice("parsed/".length);
  return `/api/papers/${paperId}/assets/${path}`;
}
