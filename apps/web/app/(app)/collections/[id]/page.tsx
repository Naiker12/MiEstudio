import { Suspense } from "react";

import { CollectionDetailView } from "@/features/library/collection-detail-view";

async function CollectionLoader({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <CollectionDetailView id={decodeURIComponent(id)} />;
}

export default function CollectionDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  return (
    <Suspense fallback={<div className="p-8 text-sm text-muted">Cargando colección…</div>}>
      <CollectionLoader params={params} />
    </Suspense>
  );
}
