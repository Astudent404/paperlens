import { PaperDetail } from "@/components/paper/paper-detail";

export default async function PaperDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <PaperDetail paperId={id} />;
}
