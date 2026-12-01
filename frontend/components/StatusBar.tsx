'use client';

import { Activity, Cpu, Database, ExternalLink, ShieldCheck } from 'lucide-react';
import type { PersistenceMode, SystemStatusResponse } from '@/lib/types';

function formatPersistence(mode: PersistenceMode): { label: string; tone: string } {
  switch (mode) {
    case 'postgres_persistent':
      return { label: 'PostgreSQL Durable', tone: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300' };
    case 'sqlite_persistent':
      return { label: 'SQLite Durable', tone: 'border-cyan-500/30 bg-cyan-500/10 text-cyan-300' };
    default:
      return { label: 'In-Memory Temporary', tone: 'border-amber-500/30 bg-amber-500/10 text-amber-300' };
  }
}

interface StatusBarProps {
  status: SystemStatusResponse | null;
  error: string | null;
  activeTab: 'operations' | 'evaluation';
  onTabChange: (tab: 'operations' | 'evaluation') => void;
}

export function StatusBar({ status, error, activeTab, onTabChange }: StatusBarProps) {
  const persistence = status ? formatPersistence(status.persistence_mode) : null;

  return (
    <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-[#090d16]/90 backdrop-blur-md">
      <div className="mx-auto flex max-w-7xl flex-col gap-3 px-4 py-3.5 sm:px-6 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-cyan-500/30 bg-cyan-500/10 text-cyan-400">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-base font-semibold tracking-tight text-white">WebPilot AI</h1>
                <span className="rounded-full border border-slate-700 bg-slate-800/80 px-2 py-0.5 font-mono text-[11px] text-slate-300">
                  v{status?.version ?? '0.1.0'}
                </span>
              </div>
              <p className="text-xs text-slate-400">
                Read-Only Browser Research Control Plane &bull; Fail-Closed Provenance
              </p>
            </div>
          </div>

          <nav className="flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-900/70 p-1 lg:hidden">
            <button
              type="button"
              onClick={() => onTabChange('operations')}
              className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                activeTab === 'operations' ? 'bg-cyan-500/20 text-cyan-200' : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Tasks
            </button>
            <button
              type="button"
              onClick={() => onTabChange('evaluation')}
              className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                activeTab === 'evaluation' ? 'bg-cyan-500/20 text-cyan-200' : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Benchmarks
            </button>
          </nav>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <nav className="mr-2 hidden items-center gap-1 rounded-lg border border-slate-800 bg-slate-900/70 p-1 lg:flex">
            <button
              type="button"
              onClick={() => onTabChange('operations')}
              className={`rounded-md px-3 py-1 font-medium transition ${
                activeTab === 'operations' ? 'bg-cyan-500/20 text-cyan-200' : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Research Operations
            </button>
            <button
              type="button"
              onClick={() => onTabChange('evaluation')}
              className={`rounded-md px-3 py-1 font-medium transition ${
                activeTab === 'evaluation' ? 'bg-cyan-500/20 text-cyan-200' : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Benchmark &amp; Provenance
            </button>
          </nav>

          {error ? (
            <span className="inline-flex items-center gap-1.5 rounded-md border border-rose-500/30 bg-rose-500/10 px-2.5 py-1 text-rose-300">
              <span className="h-2 w-2 rounded-full bg-rose-400" />
              API Offline
            </span>
          ) : status ? (
            <>
              <span className="inline-flex items-center gap-1.5 rounded-md border border-slate-800 bg-slate-900/80 px-2.5 py-1 text-slate-300">
                <span
                  className={`h-2 w-2 rounded-full ${
                    status.status === 'ok' ? 'bg-emerald-400' : 'bg-amber-400'
                  }`}
                />
                {status.status === 'ok' ? 'Control Plane OK' : 'Degraded'}
              </span>

              {persistence && (
                <span className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 ${persistence.tone}`}>
                  <Database className="h-3.5 w-3.5" />
                  {persistence.label}
                </span>
              )}

              <span className="inline-flex items-center gap-1.5 rounded-md border border-slate-800 bg-slate-900/80 px-2.5 py-1 font-mono text-slate-300">
                <Activity className="h-3.5 w-3.5 text-cyan-400" />
                {status.active_tasks}/{status.max_queued_tasks} active &bull; {status.max_concurrent_tasks}x workers
              </span>

              <span
                className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 ${
                  status.llm_configured
                    ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                    : 'border-slate-700 bg-slate-800/70 text-slate-400'
                }`}
              >
                <Cpu className="h-3.5 w-3.5" />
                {status.llm_configured ? `LLM Ready (${status.browser_mode})` : `No LLM Key (${status.browser_mode})`}
              </span>
            </>
          ) : (
            <span className="rounded-md border border-slate-800 bg-slate-900/80 px-2.5 py-1 text-slate-400">
              Connecting...
            </span>
          )}

          <a
            href="/docs"
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 rounded-md border border-slate-800 bg-slate-900/80 px-2.5 py-1 text-slate-300 transition hover:border-slate-700 hover:text-white"
          >
            OpenAPI
            <ExternalLink className="h-3 w-3" />
          </a>
        </div>
      </div>
    </header>
  );
}
