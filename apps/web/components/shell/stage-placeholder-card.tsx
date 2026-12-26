import { cn } from "@/lib/utils";

export function StagePlaceholderCard({
  stageLabel,
  title,
  description,
  accent = "cream",
  children,
}: {
  stageLabel: string;
  title: string;
  description: string;
  accent?: "cream" | "pink" | "lime" | "lavender";
  children?: React.ReactNode;
}) {
  const accentStyles = {
    cream: "bg-card border-border",
    pink: "bg-pink/40 border-pink-strong/50",
    lime: "bg-lime border-lime",
    lavender: "bg-lavender/20 border-lavender/50",
  }[accent];

  return (
    <section
      className={cn(
        "rounded-panel border p-6 sm:p-8",
        accentStyles,
      )}
    >
      <span className="inline-flex items-center rounded-full bg-ink px-3 py-1 text-xs font-medium text-cream">
        {stageLabel}
      </span>
      <h2 className="mt-4 text-xl font-semibold tracking-tight text-ink sm:text-2xl">
        {title}
      </h2>
      <p className="mt-1.5 max-w-2xl text-sm text-ink/75">{description}</p>
      {children && <div className="mt-6">{children}</div>}
    </section>
  );
}
