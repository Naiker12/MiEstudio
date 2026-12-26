import { Suspense } from "react";

import { SearchView } from "@/features/library/search-view";

export default function SearchPage() {
  return (
    <Suspense fallback={<div className="p-8 text-sm text-muted">Cargando buscador…</div>}>
      <SearchView />
    </Suspense>
  );
}
