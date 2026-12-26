import { Suspense } from "react";

import { CarouselEditor } from "@/features/studio/carousel-editor";

async function EditorLoader({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <CarouselEditor projectId={id} />;
}

export default function StudioProjectPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  return (
    <Suspense fallback={<div className="p-8 text-sm text-muted">Cargando editor…</div>}>
      <EditorLoader params={params} />
    </Suspense>
  );
}
