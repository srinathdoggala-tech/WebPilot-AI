import type {
  EvaluationReport,
  SystemStatusResponse,
  TaskCreatePayload,
  TaskListResponse,
  TaskResponse,
  TaskStatus,
} from './types';

export class ApiClientError extends Error {
  readonly status: number;
  readonly errorCode: string;

  constructor(message: string, status: number, errorCode: string) {
    super(message);
    this.name = 'ApiClientError';
    this.status = status;
    this.errorCode = errorCode;
  }
}

async function requestJson<T>(input: string, init?: RequestInit): Promise<T> {
  const response = await fetch(input, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
    cache: 'no-store',
  });

  if (!response.ok) {
    let detail = `Request failed with status ${response.status}`;
    let errorCode = 'http_error';
    try {
      const payload = (await response.json()) as { detail?: string; error_code?: string };
      if (typeof payload.detail === 'string') {
        detail = payload.detail;
      }
      if (typeof payload.error_code === 'string') {
        errorCode = payload.error_code;
      }
    } catch {
      // keep fallback message
    }
    throw new ApiClientError(detail, response.status, errorCode);
  }

  return (await response.json()) as T;
}

export function fetchSystemStatus(): Promise<SystemStatusResponse> {
  return requestJson<SystemStatusResponse>('/api/system/status');
}

export function fetchTasks(params: {
  status?: TaskStatus | null;
  limit?: number;
  offset?: number;
}): Promise<TaskListResponse> {
  const query = new URLSearchParams();
  if (params.status) {
    query.set('status', params.status);
  }
  query.set('limit', String(params.limit ?? 20));
  query.set('offset', String(params.offset ?? 0));
  return requestJson<TaskListResponse>(`/api/tasks?${query.toString()}`);
}

export function fetchTask(taskId: string): Promise<TaskResponse> {
  return requestJson<TaskResponse>(`/api/tasks/${encodeURIComponent(taskId)}`);
}

export function createTask(payload: TaskCreatePayload): Promise<TaskResponse> {
  return requestJson<TaskResponse>('/api/tasks', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function cancelTask(taskId: string): Promise<TaskResponse> {
  return requestJson<TaskResponse>(`/api/tasks/${encodeURIComponent(taskId)}/cancel`, {
    method: 'POST',
  });
}

export function fetchEvaluationReport(): Promise<EvaluationReport> {
  return requestJson<EvaluationReport>('/api/evaluation');
}

export function getTaskExportUrl(taskId: string): string {
  return `/api/tasks/${encodeURIComponent(taskId)}/export`;
}
