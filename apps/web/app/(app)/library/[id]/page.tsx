import { Suspense } from "react";

import { AssetDetailView } from "@/features/library/asset-detail-view";

async function AssetDetailLoader({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <AssetDetailView id={id} />;
}

export default function AssetDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  return (
    <Suspense fallback={<div className="p-8 text-sm text-muted">Cargando clip…</div>}>
      <AssetDetailLoader params={params} />
    </Suspense>
  );
}
