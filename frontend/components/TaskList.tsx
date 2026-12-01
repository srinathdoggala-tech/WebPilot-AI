'use client';

import { Ban, CheckCircle2, Clock, Loader2, RefreshCw, XCircle } from 'lucide-react';
import type { TaskResponse, TaskStatus } from '@/lib/types';

const STATUS_FILTERS: Array<{ value: TaskStatus | null; label: string }> = [
  { value: null, label: 'All' },
  { value: 'queued', label: 'Queued' },
  { value: 'running', label: 'Running' },
  { value: 'completed', label: 'Completed' },
  { value: 'failed', label: 'Failed' },
  { value: 'cancelled', label: 'Cancelled' },
];

export function statusBadge(status: TaskStatus) {
  switch (status) {
    case 'queued':
      return {
        label: 'queued',
        classes: 'border-amber-500/30 bg-amber-500/10 text-amber-300',
        Icon: Clock,
      };
    case 'running':
      return {
        label: 'running',
        classes: 'border-cyan-500/30 bg-cyan-500/10 text-cyan-300',
        Icon: Loader2,
      };
    case 'completed':
      return {
        label: 'completed',
        classes: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
        Icon: CheckCircle2,
      };
    case 'failed':
      return {
        label: 'failed',
        classes: 'border-rose-500/30 bg-rose-500/10 text-rose-300',
        Icon: XCircle,
      };
    case 'cancelled':
      return {
        label: 'cancelled',
        classes: 'border-slate-600 bg-slate-800 text-slate-300',
        Icon: Ban,
      };
  }
}

interface TaskListProps {
  tasks: TaskResponse[];
  total: number;
  statusFilter: TaskStatus | null;
  selectedTaskId: string | null;
  loading: boolean;
  onFilterChange: (status: TaskStatus | null) => void;
  onSelect: (taskId: string) => void;
  onRefresh: () => void;
}

export function TaskList({
  tasks,
  total,
  statusFilter,
  selectedTaskId,
  loading,
  onFilterChange,
  onSelect,
  onRefresh,
}: TaskListProps) {
  return (
    <section className="rounded-xl border border-slate-800/90 bg-slate-900/60 p-4 shadow-lg shadow-black/20">
      <div className="mb-3 flex items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-white">Task Queue &amp; History</h2>
          <p className="text-xs text-slate-400">{total} total task(s) recorded</p>
        </div>
        <button
          type="button"
          onClick={onRefresh}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-950/70 px-2.5 py-1 text-xs text-slate-300 transition hover:border-slate-700 hover:text-white"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      <div className="mb-3 flex flex-wrap gap-1.5">
        {STATUS_FILTERS.map((item) => {
          const active = statusFilter === item.value;
          return (
            <button
              key={item.label}
              type="button"
              onClick={() => onFilterChange(item.value)}
              className={`rounded-md border px-2.5 py-1 text-xs font-medium transition ${
                active
                  ? 'border-cyan-500/50 bg-cyan-500/15 text-cyan-200'
                  : 'border-slate-800 bg-slate-950/60 text-slate-400 hover:text-slate-200'
              }`}
            >
              {item.label}
            </button>
          );
        })}
      </div>

      {tasks.length === 0 ? (
        <div className="rounded-lg border border-dashed border-slate-800 bg-slate-950/40 px-4 py-8 text-center text-xs text-slate-500">
          No tasks match the current filter. Submit a read-only research task above to inspect its lifecycle and verified sources.
        </div>
      ) : (
        <div className="space-y-2">
          {tasks.map((item) => {
            const badge = statusBadge(item.status);
            const Icon = badge.Icon;
            const selected = item.task_id === selectedTaskId;
            const progress = Math.min(100, Math.round((item.steps_completed / Math.max(item.max_steps, 1)) * 100));

            return (
              <button
                key={item.task_id}
                type="button"
                onClick={() => onSelect(item.task_id)}
                className={`w-full rounded-lg border p-3 text-left transition ${
                  selected
                    ? 'border-cyan-500/60 bg-cyan-500/10'
                    : 'border-slate-800/80 bg-slate-950/60 hover:border-slate-700'
                }`}
              >
                <div className="mb-1.5 flex items-center justify-between gap-2">
                  <span className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium ${badge.classes}`}>
                    <Icon className={`h-3 w-3 ${item.status === 'running' ? 'animate-spin' : ''}`} />
                    {badge.label}
                  </span>
                  <span className="font-mono text-[11px] text-slate-500">
                    {item.steps_completed}/{item.max_steps} steps
                    {item.duration_ms !== null ? ` • ${item.duration_ms}ms` : ''}
                  </span>
                </div>
                <p className="line-clamp-2 text-xs font-medium text-slate-100">{item.task}</p>
                <div className="mt-2 flex items-center justify-between gap-2 text-[11px] text-slate-500">
                  <span className="truncate font-mono">{item.allowed_domains.join(', ')}</span>
                  <span className="shrink-0 font-mono">{new Date(item.created_at).toLocaleTimeString()}</span>
                </div>
                {(item.status === 'running' || item.status === 'queued') && (
                  <div className="mt-2 h-1 w-full overflow-hidden rounded-full bg-slate-800">
                    <div
                      className="h-full bg-cyan-400 transition-all"
                      style={{ width: `${Math.max(progress, item.status === 'running' ? 12 : 4)}%` }}
                    />
                  </div>
                )}
              </button>
            );
          })}
        </div>
      )}
    </section>
  );
}
