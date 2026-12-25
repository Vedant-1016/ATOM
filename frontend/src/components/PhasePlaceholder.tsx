import { Clock } from "lucide-react";

export function PhasePlaceholder({
  title,
  phase,
  description,
}: {
  title: string;
  phase: number;
  description: string;
}) {
  return (
    <div className="card mx-auto mt-10 max-w-2xl p-10 text-center">
      <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-xl border border-sky-500/30 bg-sky-500/10 text-sky-300">
        <Clock className="h-6 w-6" />
      </div>
      <div className="text-xs font-semibold uppercase tracking-wider text-sky-400">
        Scheduled for Phase {phase}
      </div>
      <h1 className="mt-2 text-2xl font-semibold text-white">{title}</h1>
      <p className="mt-3 text-sm leading-relaxed text-slate-400">{description}</p>
      <p className="mt-6 text-xs text-slate-500">
        No mock data is shown here as live functionality. Complete Phase 1 review to proceed incrementally.
      </p>
    </div>
  );
}
