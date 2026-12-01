'use client';

import { useState, type FormEvent, type KeyboardEvent } from 'react';
import { AlertTriangle, Globe, Lock, Plus, Send, Sparkles, X } from 'lucide-react';
import { ApiClientError, createTask } from '@/lib/api';
import type { TaskResponse } from '@/lib/types';

const PRESET_TASKS = [
  {
    label: 'AI Agent Frameworks',
    task: 'Research open-source Python AI agent frameworks, compare their architecture, and link official documentation.',
    domains: ['github.com', 'ai.pydantic.dev', 'docs.python.org', 'pypi.org'],
  },
  {
    label: 'Python 3.12+ Typing',
    task: 'Summarize recent typing improvements in Python documentation and official PEPs with verified URLs.',
    domains: ['docs.python.org', 'peps.python.org'],
  },
  {
    label: 'FastAPI Release Notes',
    task: 'Find the latest FastAPI release highlights and summarize breaking changes from official GitHub releases.',
    domains: ['github.com', 'pypi.org'],
  },
];

interface TaskComposerProps {
  defaultDomains: string[];
  onCreated: (task: TaskResponse) => void;
}

export function TaskComposer({ defaultDomains, onCreated }: TaskComposerProps) {
  const [task, setTask] = useState('');
  const [domainInput, setDomainInput] = useState('');
  const [domains, setDomains] = useState<string[]>([]);
  const [maxSteps, setMaxSteps] = useState(12);
  const [timeoutSeconds, setTimeoutSeconds] = useState(120);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<{ message: string; code: string } | null>(null);

  function addDomain(raw: string) {
    const cleaned = raw.trim().toLowerCase();
    if (!cleaned) {
      return;
    }
    if (!domains.includes(cleaned)) {
      setDomains((prev) => [...prev, cleaned]);
    }
    setDomainInput('');
  }

  function handleDomainKeyDown(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === 'Enter' || e.key === ',') {
      e.preventDefault();
      addDomain(domainInput);
    }
  }

  function removeDomain(target: string) {
    setDomains((prev) => prev.filter((item) => item !== target));
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const pendingDomain = domainInput.trim().toLowerCase();
      const finalDomains = pendingDomain && !domains.includes(pendingDomain) ? [...domains, pendingDomain] : domains;
      if (pendingDomain) {
        setDomains(finalDomains);
        setDomainInput('');
      }
      const created = await createTask({
        task,
        allowed_domains: finalDomains.length > 0 ? finalDomains : undefined,
        max_steps: maxSteps,
        timeout_seconds: timeoutSeconds,
      });
      setTask('');
      onCreated(created);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, code: err.errorCode });
      } else {
        setError({
          message: err instanceof Error ? err.message : 'Unable to submit research task.',
          code: 'network_error',
        });
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section className="rounded-xl border border-slate-800/90 bg-slate-900/60 p-4 shadow-lg shadow-black/20">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-white">New Read-Only Research Task</h2>
          <p className="text-xs text-slate-400">
            Safety policy blocks purchases, emails, account edits, and external submissions before queuing.
          </p>
        </div>
        <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/25 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-medium text-emerald-300">
          <Lock className="h-3 w-3" />
          read_only
        </span>
      </div>

      <div className="mb-3 flex flex-wrap gap-1.5">
        {PRESET_TASKS.map((preset) => (
          <button
            key={preset.label}
            type="button"
            onClick={() => {
              setTask(preset.task);
              setDomains(preset.domains);
              setError(null);
            }}
            className="inline-flex items-center gap-1 rounded-md border border-slate-800 bg-slate-950/60 px-2 py-1 text-[11px] text-slate-300 transition hover:border-cyan-500/40 hover:text-cyan-200"
          >
            <Sparkles className="h-3 w-3 text-cyan-400" />
            {preset.label}
          </button>
        ))}
      </div>

      <form onSubmit={handleSubmit} className="space-y-3">
        <div>
          <div className="mb-1 flex items-center justify-between">
            <label htmlFor="task-prompt" className="text-xs font-medium text-slate-300">
              Research Prompt
            </label>
            <span className="font-mono text-[11px] text-slate-500">{task.length} / 1000</span>
          </div>
          <textarea
            id="task-prompt"
            rows={3}
            value={task}
            onChange={(e) => setTask(e.target.value)}
            placeholder="Describe what public information to research and verify..."
            className="w-full rounded-lg border border-slate-800 bg-slate-950/80 px-3 py-2 text-sm text-slate-100 placeholder:text-slate-500 focus:border-cyan-500/60 focus:outline-none focus:ring-1 focus:ring-cyan-500/40"
          />
        </div>

        <div>
          <label htmlFor="domain-input" className="mb-1 flex items-center gap-1.5 text-xs font-medium text-slate-300">
            <Globe className="h-3.5 w-3.5 text-cyan-400" />
            Allowed Domains (bare hostnames; leave empty for safe defaults)
          </label>
          <div className="flex gap-2">
            <input
              id="domain-input"
              type="text"
              value={domainInput}
              onChange={(e) => setDomainInput(e.target.value)}
              onKeyDown={handleDomainKeyDown}
              placeholder="e.g. docs.python.org"
              className="flex-1 rounded-lg border border-slate-800 bg-slate-950/80 px-3 py-1.5 font-mono text-xs text-slate-100 placeholder:text-slate-500 focus:border-cyan-500/60 focus:outline-none"
            />
            <button
              type="button"
              onClick={() => addDomain(domainInput)}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-700"
            >
              <Plus className="h-3.5 w-3.5" />
              Add
            </button>
          </div>

          <div className="mt-2 flex flex-wrap gap-1.5">
            {domains.length > 0 ? (
              domains.map((domain) => (
                <span
                  key={domain}
                  className="inline-flex items-center gap-1 rounded-md border border-cyan-500/30 bg-cyan-500/10 px-2 py-0.5 font-mono text-[11px] text-cyan-200"
                >
                  {domain}
                  <button
                    type="button"
                    onClick={() => removeDomain(domain)}
                    aria-label={`Remove ${domain}`}
                    className="text-cyan-300/70 hover:text-white"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </span>
              ))
            ) : (
              <span className="text-[11px] text-slate-500">
                Defaults: {defaultDomains.join(', ')}
              </span>
            )}
          </div>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label htmlFor="max-steps" className="mb-1 block text-xs font-medium text-slate-300">
              Max Steps ({maxSteps})
            </label>
            <input
              id="max-steps"
              type="range"
              min={1}
              max={50}
              value={maxSteps}
              onChange={(e) => setMaxSteps(Number(e.target.value))}
              className="w-full accent-cyan-400"
            />
          </div>
          <div>
            <label htmlFor="timeout-seconds" className="mb-1 block text-xs font-medium text-slate-300">
              Timeout ({timeoutSeconds}s)
            </label>
            <input
              id="timeout-seconds"
              type="range"
              min={10}
              max={900}
              step={10}
              value={timeoutSeconds}
              onChange={(e) => setTimeoutSeconds(Number(e.target.value))}
              className="w-full accent-cyan-400"
            />
          </div>
        </div>

        {error && (
          <div className="flex items-start gap-2 rounded-lg border border-rose-500/35 bg-rose-500/10 p-2.5 text-xs text-rose-200">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
            <div>
              <span className="font-mono text-[11px] uppercase tracking-wide text-rose-300">{error.code}: </span>
              {error.message}
            </div>
          </div>
        )}

        <button
          type="submit"
          disabled={submitting || !task.trim()}
          className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:cursor-not-allowed disabled:opacity-50"
        >
          <Send className="h-4 w-4" />
          {submitting ? 'Queuing Task...' : 'Queue Read-Only Research Task'}
        </button>
      </form>
    </section>
  );
}
