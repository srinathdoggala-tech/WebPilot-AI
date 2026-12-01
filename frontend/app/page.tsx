'use client';

import { useCallback, useEffect, useState } from 'react';
import { EvaluationPanel } from '@/components/EvaluationPanel';
import { StatusBar } from '@/components/StatusBar';
import { TaskComposer } from '@/components/TaskComposer';
import { TaskDetail } from '@/components/TaskDetail';
import { TaskList } from '@/components/TaskList';
import {
  cancelTask,
  fetchEvaluationReport,
  fetchSystemStatus,
  fetchTask,
  fetchTasks,
} from '@/lib/api';
import type { EvaluationReport, SystemStatusResponse, TaskResponse, TaskStatus } from '@/lib/types';

export default function CommandCenterPage() {
  const [activeTab, setActiveTab] = useState<'operations' | 'evaluation'>('operations');
  const [systemStatus, setSystemStatus] = useState<SystemStatusResponse | null>(null);
  const [systemError, setSystemError] = useState<string | null>(null);

  const [tasks, setTasks] = useState<TaskResponse[]>([]);
  const [totalTasks, setTotalTasks] = useState(0);
  const [statusFilter, setStatusFilter] = useState<TaskStatus | null>(null);
  const [selectedTaskId, setSelectedTaskId] = useState<string | null>(null);
  const [selectedTask, setSelectedTask] = useState<TaskResponse | null>(null);
  const [loadingTasks, setLoadingTasks] = useState(false);
  const [cancelling, setCancelling] = useState(false);

  const [evaluationReport, setEvaluationReport] = useState<EvaluationReport | null>(null);
  const [evaluationError, setEvaluationError] = useState<string | null>(null);

  const loadSystemAndTasks = useCallback(
    async (quiet = false) => {
      if (!quiet) {
        setLoadingTasks(true);
      }
      try {
        const [statusPayload, tasksPayload] = await Promise.all([
          fetchSystemStatus(),
          fetchTasks({ status: statusFilter, limit: 25, offset: 0 }),
        ]);
        setSystemStatus(statusPayload);
        setSystemError(null);
        setTasks(tasksPayload.tasks);
        setTotalTasks(tasksPayload.total);

        setSelectedTaskId((currentId) => {
          if (currentId && tasksPayload.tasks.some((item) => item.task_id === currentId)) {
            return currentId;
          }
          return tasksPayload.tasks[0]?.task_id ?? null;
        });
      } catch (err) {
        setSystemError(err instanceof Error ? err.message : 'Unable to reach WebPilot control plane.');
      } finally {
        if (!quiet) {
          setLoadingTasks(false);
        }
      }
    },
    [statusFilter],
  );

  const loadSelectedTask = useCallback(async (taskId: string | null) => {
    if (!taskId) {
      setSelectedTask(null);
      return;
    }
    try {
      const detail = await fetchTask(taskId);
      setSelectedTask(detail);
    } catch {
      // Keep last known view if transient network hiccup occurs
    }
  }, []);

  useEffect(() => {
    void loadSystemAndTasks(false);
  }, [loadSystemAndTasks]);

  useEffect(() => {
    void loadSelectedTask(selectedTaskId);
  }, [selectedTaskId, loadSelectedTask]);

  useEffect(() => {
    const hasActive =
      tasks.some((item) => item.status === 'queued' || item.status === 'running') ||
      selectedTask?.status === 'queued' ||
      selectedTask?.status === 'running';
    if (!hasActive) {
      return;
    }
    const timer = window.setInterval(() => {
      void loadSystemAndTasks(true);
      if (selectedTaskId) {
        void loadSelectedTask(selectedTaskId);
      }
    }, 2500);
    return () => window.clearInterval(timer);
  }, [tasks, selectedTask?.status, selectedTaskId, loadSystemAndTasks, loadSelectedTask]);

  useEffect(() => {
    if (activeTab !== 'evaluation' || evaluationReport || evaluationError) {
      return;
    }
    void fetchEvaluationReport()
      .then((data) => {
        setEvaluationReport(data);
        setEvaluationError(null);
      })
      .catch((err) => {
        setEvaluationError(err instanceof Error ? err.message : 'Failed to fetch evaluation report.');
      });
  }, [activeTab, evaluationReport, evaluationError]);

  async function handleTaskCreated(created: TaskResponse) {
    setSelectedTaskId(created.task_id);
    setSelectedTask(created);
    await loadSystemAndTasks(true);
  }

  async function handleCancelTask(taskId: string) {
    setCancelling(true);
    try {
      const updated = await cancelTask(taskId);
      setSelectedTask(updated);
      await loadSystemAndTasks(true);
    } finally {
      setCancelling(false);
    }
  }

  return (
    <div className="min-h-screen bg-[#090d16]">
      <StatusBar
        status={systemStatus}
        error={systemError}
        activeTab={activeTab}
        onTabChange={setActiveTab}
      />

      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
        {activeTab === 'operations' ? (
          <div className="grid gap-6 lg:grid-cols-12">
            <div className="space-y-6 lg:col-span-5">
              <TaskComposer
                defaultDomains={
                  systemStatus?.default_allowed_domains ?? [
                    'en.wikipedia.org',
                    'arxiv.org',
                    'github.com',
                    'docs.python.org',
                    'pypi.org',
                  ]
                }
                onCreated={handleTaskCreated}
              />
              <TaskList
                tasks={tasks}
                total={totalTasks}
                statusFilter={statusFilter}
                selectedTaskId={selectedTaskId}
                loading={loadingTasks}
                onFilterChange={(next) => {
                  setStatusFilter(next);
                  setSelectedTaskId(null);
                }}
                onSelect={(id) => setSelectedTaskId(id)}
                onRefresh={() => void loadSystemAndTasks(false)}
              />
            </div>

            <div className="lg:col-span-7">
              <TaskDetail task={selectedTask} cancelling={cancelling} onCancel={handleCancelTask} />
            </div>
          </div>
        ) : (
          <EvaluationPanel report={evaluationReport} error={evaluationError} />
        )}
      </main>
    </div>
  );
}
