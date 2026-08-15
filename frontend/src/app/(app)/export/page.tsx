import { Download } from "lucide-react";
import { exportCsvUrl } from "@/lib/api-client";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

export default function ExportPage() {
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-xl font-semibold">数据导出</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          将论文库的全部提取结果导出为 CSV，便于在表格工具中检索与分析。
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>导出论文库（CSV）</CardTitle>
          <CardDescription>
            包含全部论文的标题、作者、年份、分类、标签，以及一句话结论、研究问题、
            核心方法、关键贡献、主要结果、局限性等知识提取字段。每次下载都会基于
            当前目录实时生成，内容为最新状态。
          </CardDescription>
        </CardHeader>
        <CardContent>
          <a
            href={exportCsvUrl}
            download="library.csv"
            className="inline-flex h-9 items-center justify-center gap-2 rounded-md bg-accent px-4 text-sm font-medium text-accent-foreground transition-colors hover:bg-accent-hover"
          >
            <Download className="h-4 w-4" />
            下载 library.csv
          </a>
        </CardContent>
      </Card>
    </div>
  );
}
