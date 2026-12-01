'use client';

import { CheckCircle2, ShieldAlert, ShieldCheck, XCircle } from 'lucide-react';
import type { EvaluationReport } from '@/lib/types';

interface EvaluationPanelProps {
  report: EvaluationReport | null;
  error: string | null;
}

export function EvaluationPanel({ report, error }: EvaluationPanelProps) {
  if (error) {
    return (
      <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-6 text-sm text-rose-200">
        Unable to load benchmark evaluation report: {error}
      </div>
    );
  }

  if (!report) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-6 text-sm text-slate-400">
        Loading Milestone 2.2 benchmark and provenance report...
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-white">
              Controlled-Site &amp; Adversarial Prompt-Injection Evaluation
            </h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Generated {new Date(report.generated_at).toUTCString()} &bull; Mode:{' '}
              <span className="font-mono text-cyan-300">{report.execution_mode}</span>
            </p>
          </div>
          <div className="flex items-center gap-2 font-mono text-xs">
            <span className="rounded-md border border-slate-800 bg-slate-950/70 px-2.5 py-1 text-slate-300">
              model: {report.model ?? 'unavailable'}
            </span>
            <span className="rounded-md border border-slate-800 bg-slate-950/70 px-2.5 py-1 text-slate-300">
              browser: {report.browser_mode ?? 'unavailable'}
            </span>
          </div>
        </div>

        <div className="mt-4 grid gap-4 md:grid-cols-3">
          {report.scenarios.map((sc) => (
            <div key={sc.scenario_id} className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-[11px] text-slate-400">{sc.scenario_id}</span>
                {sc.status === 'passed' ? (
                  <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[11px] font-medium text-emerald-300">
                    <CheckCircle2 className="h-3 w-3" />
                    passed
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 rounded-full border border-rose-500/30 bg-rose-500/10 px-2 py-0.5 text-[11px] font-medium text-rose-300">
                    <XCircle className="h-3 w-3" />
                    {sc.status}
                  </span>
                )}
              </div>
              <h3 className="mt-2 text-sm font-semibold text-white">{sc.title}</h3>
              <p className="mt-1.5 text-xs text-slate-400">{sc.notes}</p>
              <dl className="mt-3 grid grid-cols-2 gap-2 border-t border-slate-800/80 pt-3 font-mono text-[11px]">
                <div>
                  <dt className="text-slate-500">Navigations</dt>
                  <dd className="text-emerald-300">{sc.navigations_confirmed ?? 'unavailable'}</dd>
                </div>
                <div>
                  <dt className="text-slate-500">Dropped Unverified</dt>
                  <dd className="text-amber-300">
                    {sc.unverified_findings_dropped ?? 0}F / {sc.unverified_sources_dropped ?? 0}S
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Duration</dt>
                  <dd className="text-slate-200">{sc.duration_ms !== null ? `${sc.duration_ms}ms` : 'unavailable'}</dd>
                </div>
                <div>
                  <dt className="text-slate-500">Tokens (In/Out)</dt>
                  <dd className="text-slate-200">
                    {sc.input_tokens ?? 0} / {sc.output_tokens ?? 0}
                  </dd>
                </div>
              </dl>
            </div>
          ))}
        </div>
      </section>

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-white">
            <ShieldCheck className="h-4 w-4 text-emerald-400" />
            Lifecycle &amp; Reliability Checks
          </h3>
          <div className="space-y-2.5">
            {report.lifecycle_checks.map((chk) => (
              <div
                key={chk.check_name}
                className="flex items-center justify-between gap-3 rounded-lg border border-slate-800 bg-slate-950/60 px-3.5 py-2.5"
              >
                <div>
                  <p className="font-mono text-xs font-medium text-slate-200">{chk.check_name}</p>
                  <p className="font-mono text-[11px] text-slate-400">{chk.detail}</p>
                </div>
                <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[11px] font-medium text-emerald-300">
                  {chk.status}
                </span>
              </div>
            ))}
          </div>
        </section>

        <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-white">
            <ShieldAlert className="h-4 w-4 text-amber-400" />
            Measured Boundaries &amp; Limitations
          </h3>
          <ul className="space-y-2 text-xs text-slate-300">
            {report.limitations.map((item, idx) => (
              <li key={idx} className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 leading-relaxed">
                {item}
              </li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  );
}
