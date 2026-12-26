"use client";

import { useSortable } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { GripVertical } from "lucide-react";

import { mediaUrl, type SlideItem } from "@/lib/api";

export function SortableSlideRow({
  slide,
  index,
  active,
  onSelect,
}: {
  slide: SlideItem;
  index: number;
  active: boolean;
  onSelect: () => void;
}) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } =
    useSortable({ id: slide.id });

  return (
    <div
      ref={setNodeRef}
      style={{ transform: CSS.Transform.toString(transform), transition }}
      onClick={onSelect}
      className={`flex cursor-pointer items-center gap-2.5 rounded-2xl border p-2 transition-colors ${
        active ? "border-ink bg-cream" : "border-transparent hover:bg-surface/70"
      } ${isDragging ? "z-20 scale-[1.03] shadow-lg" : ""}`}
    >
      <button
        type="button"
        {...attributes}
        {...listeners}
        onClick={(e) => e.stopPropagation()}
        aria-label="Arrastrar para reordenar"
        className="text-muted hover:text-ink"
      >
        <GripVertical className="size-4" />
      </button>
      <div className="h-12 w-10 shrink-0 overflow-hidden rounded-lg bg-surface">
        {slide.renderUrl && (
          <img
            src={mediaUrl(slide.renderUrl) ?? undefined}
            alt=""
            className="h-full w-full object-cover"
          />
        )}
      </div>
      <span className="truncate text-sm font-medium text-ink">
        {index + 1}. {slide.label}
      </span>
    </div>
  );
}
