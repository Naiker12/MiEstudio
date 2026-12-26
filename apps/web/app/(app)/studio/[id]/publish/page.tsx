import { Suspense } from "react";

import { PublishView } from "@/features/studio/publish-view";

async function PublishLoader({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <PublishView projectId={id} />;
}

export default function PublishPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  return (
    <Suspense fallback={<div className="p-8 text-sm text-muted">Cargando publicación…</div>}>
      <PublishLoader params={params} />
    </Suspense>
  );
}
