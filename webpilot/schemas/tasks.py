"""Task lifecycle and health endpoint schemas."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

from webpilot.schemas.research import ExecutionMetadata, ResearchResult

PersistenceMode = Literal['in_memory_temporary', 'sqlite_persistent', 'postgres_persistent']


class TaskStatus(StrEnum):
	"""Lifecycle statuses for a WebPilot research task."""

	QUEUED = 'queued'
	RUNNING = 'running'
	COMPLETED = 'completed'
	FAILED = 'failed'
	CANCELLED = 'cancelled'


class HealthResponse(BaseModel):
	"""Service health response payload."""

	status: Literal['ok']
	service: str
	version: str
	environment: str
	execution_mode: Literal['read_only_background', 'read_only_queued']
	worker_enabled: bool
	max_concurrent_tasks: int


class TaskCreateRequest(BaseModel):
	"""Request payload for submitting a new read-only research task."""

	task: str = Field(..., description='Natural-language research task description.')
	allowed_domains: list[str] | None = Field(
		default=None,
		description='Optional explicit domain allowlist. Defaults to a small safe allowlist when omitted.',
	)
	max_steps: int | None = Field(
		default=None,
		ge=1,
		le=50,
		description='Optional maximum agent steps for this task.',
	)
	timeout_seconds: float | None = Field(
		default=None,
		ge=10.0,
		le=900.0,
		description='Optional execution timeout in seconds for this task.',
	)


class TaskError(BaseModel):
	"""Sanitized error payload exposed on failed or timed-out tasks."""

	error_code: str
	message: str


class TaskResponse(BaseModel):
	"""Public task representation returned by task creation, lookup, and cancellation endpoints."""

	task_id: str
	task: str
	status: TaskStatus
	allowed_domains: list[str]
	policy_mode: Literal['read_only']
	created_at: datetime
	started_at: datetime | None = None
	completed_at: datetime | None = None
	updated_at: datetime
	duration_ms: int | None = None
	current_step: str | None = None
	steps_completed: int = 0
	max_steps: int
	timeout_seconds: float
	result: ResearchResult | None = None
	error: TaskError | None = None
	execution_metadata: ExecutionMetadata | None = None
	persistence_mode: PersistenceMode


class SystemStatusResponse(BaseModel):
	"""Extended system status payload for the Command Center UI."""

	status: Literal['ok', 'degraded']
	service: str
	version: str
	environment: str
	execution_mode: Literal['read_only_background', 'read_only_queued']
	persistence_mode: PersistenceMode
	database_connected: bool
	worker_enabled: bool
	browser_mode: Literal['chromium', 'cloud']
	llm_configured: bool
	max_concurrent_tasks: int
	max_queued_tasks: int
	active_tasks: int
	total_tasks: int
	default_allowed_domains: list[str]


class TaskListResponse(BaseModel):
	"""Paginated list of research tasks."""

	tasks: list[TaskResponse]
	total: int
	limit: int
	offset: int
	status_filter: TaskStatus | None = None


class ErrorResponse(BaseModel):
	"""Consistent error payload for HTTP client and server failures."""

	detail: str
	error_code: str
