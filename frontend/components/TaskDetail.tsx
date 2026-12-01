'use client';

import {
  AlertOctagon,
  Ban,
  CheckCircle,
  Download,
  ExternalLink,
  FileJson,
  FileText,
  Globe,
  ShieldAlert,
  Terminal,
} from 'lucide-react';
import { getTaskExportUrl } from '@/lib/api';
import type { SourceStatus, TaskResponse } from '@/lib/types';
import { statusBadge } from './TaskList';

function provenanceBadge(status: SourceStatus): { label: string; classes: string } {
  switch (status) {
    case 'verified':
      return {
        label: 'verified',
        classes: 'border-emerald-500/35 bg-emerald-500/15 text-emerald-300',
      };
    case 'content_extracted':
      return {
        label: 'content_extracted',
        classes: 'border-cyan-500/35 bg-cyan-500/15 text-cyan-300',
      };
    default:
      return {
        label: 'visited',
        classes: 'border-slate-600 bg-slate-800 text-slate-300',
      };
  }
}

interface TaskDetailProps {
  task: TaskResponse | null;
  cancelling: boolean;
  onCancel: (taskId: string) => void;
}

export function TaskDetail({ task, cancelling, onCancel }: TaskDetailProps) {
  if (!task) {
    return (
      <section className="flex min-h-[480px] flex-col items-center justify-center rounded-xl border border-dashed border-slate-800 bg-slate-900/30 p-8 text-center">
        <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full border border-slate-800 bg-slate-900 text-slate-500">
          <Terminal className="h-5 w-5" />
        </div>
        <h3 className="text-sm font-semibold text-slate-200">Select a Research Task</h3>
        <p className="mt-1 max-w-md text-xs text-slate-400">
          Inspect live execution steps, fail-closed source provenance (`visited`, `content_extracted`, `verified`), token/cost telemetry, and downloadable reports.
        </p>
      </section>
    );
  }

  const badge = statusBadge(task.status);
  const StatusIcon = badge.Icon;
  const canCancel = task.status === 'queued' || task.status === 'running';
  const meta = task.execution_metadata ?? task.result?.execution_metadata ?? null;

  function handleDownloadJson() {
    if (!task) {
      return;
    }
    const blob = new Blob([JSON.stringify(task, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `webpilot-${task.task_id}.json`;
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <section className="space-y-4 rounded-xl border border-slate-800/90 bg-slate-900/60 p-5 shadow-lg shadow-black/20">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-800/80 pb-4">
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${badge.classes}`}>
              <StatusIcon className={`h-3.5 w-3.5 ${task.status === 'running' ? 'animate-spin' : ''}`} />
              {badge.label}
            </span>
            <span className="font-mono text-xs text-slate-400">{task.task_id}</span>
            <span className="rounded border border-slate-800 bg-slate-950/70 px-2 py-0.5 font-mono text-[11px] text-slate-400">
              {task.persistence_mode}
            </span>
          </div>
          <h2 className="text-base font-semibold text-white">{task.task}</h2>
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-400">
            <span className="inline-flex items-center gap-1">
              <Globe className="h-3.5 w-3.5 text-cyan-400" />
              Allowlist:
            </span>
            {task.allowed_domains.map((domain) => (
              <span
                key={domain}
                className="rounded border border-slate-800 bg-slate-950/80 px-2 py-0.5 font-mono text-[11px] text-slate-300"
              >
                {domain}
              </span>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {canCancel && (
            <button
              type="button"
              disabled={cancelling}
              onClick={() => onCancel(task.task_id)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-500/15 px-3 py-1.5 text-xs font-medium text-rose-200 transition hover:bg-rose-500/25 disabled:opacity-50"
            >
              <Ban className="h-3.5 w-3.5" />
              {cancelling ? 'Cancelling...' : 'Cancel Task'}
            </button>
          )}
          <a
            href={getTaskExportUrl(task.task_id)}
            download={`webpilot-${task.task_id}.md`}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-700"
          >
            <FileText className="h-3.5 w-3.5 text-cyan-400" />
            Export Markdown
            <Download className="h-3 w-3" />
          </a>
          <button
            type="button"
            onClick={handleDownloadJson}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-700"
          >
            <FileJson className="h-3.5 w-3.5 text-emerald-400" />
            JSON
          </button>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-lg border border-slate-800/80 bg-slate-950/60 p-3">
          <p className="text-[11px] text-slate-400">Steps Completed</p>
          <p className="mt-1 font-mono text-sm font-semibold text-white">
            {task.steps_completed} / {task.max_steps}
          </p>
        </div>
        <div className="rounded-lg border border-slate-800/80 bg-slate-950/60 p-3">
          <p className="text-[11px] text-slate-400">Duration</p>
          <p className="mt-1 font-mono text-sm font-semibold text-white">
            {task.duration_ms !== null ? `${task.duration_ms} ms` : 'pending'}
          </p>
        </div>
        <div className="rounded-lg border border-slate-800/80 bg-slate-950/60 p-3">
          <p className="text-[11px] text-slate-400">Timeout Budget</p>
          <p className="mt-1 font-mono text-sm font-semibold text-white">{task.timeout_seconds}s</p>
        </div>
        <div className="rounded-lg border border-slate-800/80 bg-slate-950/60 p-3">
          <p className="text-[11px] text-slate-400">Current Step</p>
          <p className="mt-1 truncate text-xs font-medium text-cyan-200">{task.current_step ?? task.status}</p>
        </div>
      </div>

      {task.error && (
        <div className="rounded-lg border border-rose-500/35 bg-rose-500/10 p-4">
          <div className="flex items-center gap-2 text-xs font-semibold text-rose-300">
            <AlertOctagon className="h-4 w-4" />
            <span>Error ({task.error.error_code})</span>
          </div>
          <p className="mt-1 text-xs text-rose-100">{task.error.message}</p>
        </div>
      )}

      {task.result && (
        <div className="space-y-4">
          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
            <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">Executive Summary</h3>
            <p className="text-sm leading-relaxed text-slate-100">{task.result.summary}</p>
          </div>

          <div>
            <div className="mb-2 flex items-center justify-between">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Evidence-Backed Findings ({task.result.findings.length})
              </h3>
            </div>
            {task.result.findings.length === 0 ? (
              <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200">
                Fail-closed provenance check: no verified findings were retained.
              </div>
            ) : (
              <div className="space-y-2.5">
                {task.result.findings.map((finding, idx) => {
                  const pBadge = provenanceBadge(finding.source_status);
                  return (
                    <div
                      key={`${finding.relevant_url}-${idx}`}
                      className="rounded-lg border border-slate-800 bg-slate-950/60 p-3.5"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <h4 className="text-sm font-semibold text-white">{finding.title}</h4>
                        <span className={`rounded-full border px-2 py-0.5 font-mono text-[11px] ${pBadge.classes}`}>
                          {pBadge.label}
                        </span>
                      </div>
                      <p className="mt-1.5 text-xs leading-relaxed text-slate-300">{finding.description}</p>
                      {finding.evidence_excerpt && (
                        <blockquote className="mt-2 border-l-2 border-cyan-500/50 pl-3 text-[11px] italic text-slate-400">
                          &ldquo;{finding.evidence_excerpt}&rdquo;
                        </blockquote>
                      )}
                      <a
                        href={finding.relevant_url}
                        target="_blank"
                        rel="noreferrer"
                        className="mt-2 inline-flex items-center gap-1 font-mono text-[11px] text-cyan-300 hover:text-cyan-200"
                      >
                        {finding.relevant_url}
                        <ExternalLink className="h-3 w-3" />
                      </a>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          <div>
            <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
              Verified &amp; Observed Sources ({task.result.sources.length})
            </h3>
            <div className="overflow-x-auto rounded-lg border border-slate-800">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 bg-slate-950/90 text-[11px] uppercase text-slate-400">
                  <tr>
                    <th className="px-3 py-2">Status</th>
                    <th className="px-3 py-2">Domain</th>
                    <th className="px-3 py-2">Title &amp; Evidence</th>
                    <th className="px-3 py-2">URL</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70 bg-slate-950/40">
                  {task.result.sources.map((src, idx) => {
                    const pBadge = provenanceBadge(src.status);
                    return (
                      <tr key={`${src.url}-${idx}`}>
                        <td className="whitespace-nowrap px-3 py-2">
                          <span className={`rounded-full border px-2 py-0.5 font-mono text-[11px] ${pBadge.classes}`}>
                            {pBadge.label}
                          </span>
                        </td>
                        <td className="whitespace-nowrap px-3 py-2 font-mono text-slate-300">{src.domain}</td>
                        <td className="px-3 py-2 text-slate-300">
                          <div className="font-medium text-slate-100">{src.title || '—'}</div>
                          {src.evidence_excerpt && (
                            <div className="mt-0.5 line-clamp-2 text-[11px] text-slate-400">{src.evidence_excerpt}</div>
                          )}
                        </td>
                        <td className="px-3 py-2 font-mono">
                          <a
                            href={src.url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 text-cyan-300 hover:underline"
                          >
                            Visit
                            <ExternalLink className="h-3 w-3" />
                          </a>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {meta && (
        <div className="rounded-lg border border-slate-800/90 bg-slate-950/70 p-4">
          <div className="mb-2.5 flex items-center justify-between">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Execution &amp; Provenance Telemetry
            </h3>
            <span className="font-mono text-[11px] text-slate-400">{meta.model ?? 'model unavailable'}</span>
          </div>
          <div className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
            <div>
              <span className="text-slate-400">Confirmed Navigations</span>
              <p className="mt-0.5 flex items-center gap-1 font-mono font-semibold text-emerald-300">
                <CheckCircle className="h-3.5 w-3.5" />
                {meta.navigations_confirmed}
              </p>
            </div>
            <div>
              <span className="text-slate-400">Dropped Unverified</span>
              <p className="mt-0.5 flex items-center gap-1 font-mono font-semibold text-amber-300">
                <ShieldAlert className="h-3.5 w-3.5" />
                {meta.unverified_findings_dropped}F / {meta.unverified_sources_dropped}S
              </p>
            </div>
            <div>
              <span className="text-slate-400">Tokens (In / Out / Cache)</span>
              <p className="mt-0.5 font-mono font-semibold text-slate-200">
                {meta.input_tokens} / {meta.output_tokens} / {meta.cache_read_tokens}
              </p>
            </div>
            <div>
              <span className="text-slate-400">Cost (USD)</span>
              <p className="mt-0.5 font-mono font-semibold text-slate-200">
                {meta.cost_usd !== null ? `$${meta.cost_usd.toFixed(6)}` : 'unavailable'}
              </p>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
