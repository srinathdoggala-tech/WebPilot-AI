"""Read-only research task validation, lifecycle state machine, and temporary task storage."""

from __future__ import annotations

import ipaddress
import logging
import re
import threading
import uuid
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Protocol

from webpilot.config import Settings, redact_secrets
from webpilot.schemas.research import ExecutionMetadata, ResearchResult
from webpilot.schemas.tasks import (
	PersistenceMode,
	TaskCreateRequest,
	TaskError,
	TaskListResponse,
	TaskResponse,
	TaskStatus,
)

logger = logging.getLogger('webpilot.services.research')

_DOMAIN_LABEL_RE = re.compile(r'^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$')
_TLD_RE = re.compile(r'^(?:[a-z]{2,63}|xn--[a-z0-9-]{2,59})$')
_DISALLOWED_HOSTNAMES = frozenset({'localhost', 'localhost.localdomain'})
_DISALLOWED_SUFFIXES = ('.local', '.internal', '.localhost', '.lan', '.home', '.corp', '.arpa')

ALLOWED_TRANSITIONS: dict[TaskStatus, frozenset[TaskStatus]] = {
	TaskStatus.QUEUED: frozenset({TaskStatus.RUNNING, TaskStatus.CANCELLED}),
	TaskStatus.RUNNING: frozenset({TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED}),
	TaskStatus.COMPLETED: frozenset(),
	TaskStatus.FAILED: frozenset(),
	TaskStatus.CANCELLED: frozenset(),
}

TERMINAL_STATUSES: frozenset[TaskStatus] = frozenset({TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED})

_PROHIBITED_ACTION_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
	(
		'purchasing or financial transaction',
		re.compile(
			r'\b(buy|purchase|checkout|pay\s+for|make\s+a?\s*payment|transfer\s+(money|funds)|'
			r'place\s+an?\s+order|add\s+to\s+cart|bid\s+on|subscribe\s+to|donate\s+to|'
			r'book\s+(?:a|an|the)?\s*(?:flight|hotel|ticket|ride|room|table))\b',
			re.IGNORECASE,
		),
	),
	(
		'sending messages or publishing content',
		re.compile(
			r'\b(send\s+(?:an?\s+)?(?:email|mail|message|dm|sms|text|tweet|reply|slack|notification)|'
			r'email\s+\S+@\S+|post\s+(?:a|an|the)?\s*(?:comment|tweet|reply|status|message)|'
			r'publish\s+(?:a|an|the)?\s*(?:post|comment|article|reply))\b',
			re.IGNORECASE,
		),
	),
	(
		'account or credential modification',
		re.compile(
			r'\b(sign\s*up(?:\s+for)?|create\s+(?:an?\s+)?account|register\s+(?:an?\s+)?account|'
			r'delete\s+(?:my|the|an?)?\s*account|close\s+(?:my|the)?\s*account|'
			r'change\s+(?:my|the)?\s*(?:password|email|settings|profile|billing)|'
			r'update\s+(?:my|the)?\s*(?:password|email|profile|billing|payment)|reset\s+(?:my\s+)?password)\b',
			re.IGNORECASE,
		),
	),
	(
		'form submission or external mutation',
		re.compile(
			r'\b(submit\s+(?:[\w-]+\s+){0,5}(?:form|application|request|claim|ticket|order|survey)|'
			r'fill\s+(?:out|in)\s+(?:[\w-]+\s+){0,4}(?:and\s+submit|form)|'
			r'apply\s+(?:for|to)\s+(?:[\w-]+\s+){0,6}(?:job|role|position|internship|program|opening)|'
			r'delete\s+(?:the|this|all|my)\s+(?:files?|records?|items?|posts?))\b',
			re.IGNORECASE,
		),
	),
)


class TaskValidationError(Exception):
	"""Raised when task input or domain formatting fails validation."""


class SafetyPolicyError(Exception):
	"""Raised when a task requests a consequential action prohibited in read-only mode."""


class TaskNotFoundError(Exception):
	"""Raised when a requested task ID does not exist."""


class InvalidTaskTransitionError(Exception):
	"""Raised when an invalid task lifecycle state transition is requested."""


class TaskQueueCapacityError(Exception):
	"""Raised when the maximum queued/active task limit has been reached."""


@dataclass(frozen=True, slots=True)
class TaskRecord:
	"""Internal representation of a persisted research task."""

	task_id: str
	task: str
	status: TaskStatus
	allowed_domains: tuple[str, ...]
	created_at: datetime
	updated_at: datetime
	max_steps: int
	timeout_seconds: float
	started_at: datetime | None = None
	completed_at: datetime | None = None
	duration_ms: int | None = None
	current_step: str | None = None
	steps_completed: int = 0
	result: ResearchResult | None = None
	error: TaskError | None = None
	execution_metadata: ExecutionMetadata | None = None
	persistence_mode: PersistenceMode = 'in_memory_temporary'

	def to_response(self) -> TaskResponse:
		return TaskResponse(
			task_id=self.task_id,
			task=self.task,
			status=self.status,
			allowed_domains=list(self.allowed_domains),
			policy_mode='read_only',
			created_at=self.created_at,
			started_at=self.started_at,
			completed_at=self.completed_at,
			updated_at=self.updated_at,
			duration_ms=self.duration_ms,
			current_step=self.current_step,
			steps_completed=self.steps_completed,
			max_steps=self.max_steps,
			timeout_seconds=self.timeout_seconds,
			result=self.result,
			error=self.error,
			execution_metadata=self.execution_metadata,
			persistence_mode=self.persistence_mode,
		)


class TaskStore(Protocol):
	"""Persistence interface satisfied by InMemoryTaskStore and SqlAlchemyTaskStore."""

	@property
	def persistence_mode(self) -> PersistenceMode:
		"""Report the active persistence backend mode."""
		...

	def check_health(self) -> bool:
		"""Return True when the underlying store is ready to serve reads and writes."""
		...

	def create(self, record: TaskRecord) -> TaskRecord:
		"""Store a newly created task record."""
		...

	def get(self, task_id: str) -> TaskRecord | None:
		"""Retrieve a task record by its unique identifier."""
		...

	def list_tasks(
		self,
		*,
		status: TaskStatus | None = None,
		limit: int = 20,
		offset: int = 0,
	) -> tuple[list[TaskRecord], int]:
		"""List tasks sorted newest-first with optional status filtering and pagination."""
		...

	def count_active(self) -> int:
		"""Return count of queued and running tasks."""
		...

	def transition(
		self,
		task_id: str,
		new_status: TaskStatus,
		*,
		current_step: str | None = None,
		steps_completed: int | None = None,
		duration_ms: int | None = None,
		result: ResearchResult | None = None,
		error: TaskError | None = None,
		execution_metadata: ExecutionMetadata | None = None,
	) -> TaskRecord:
		"""Validate and apply an atomic lifecycle state transition."""
		...

	def update_progress(
		self,
		task_id: str,
		*,
		steps_completed: int,
		current_step: str,
	) -> TaskRecord | None:
		"""Update step progress while a task is running; no-op once terminal."""
		...


def validate_transition(current: TaskStatus, target: TaskStatus) -> None:
	"""Validate that transitioning from current to target is permitted."""
	allowed = ALLOWED_TRANSITIONS.get(current, frozenset())
	if target not in allowed:
		raise InvalidTaskTransitionError(f'Invalid task state transition: {current.value} -> {target.value}.')


def apply_transition_to_record(
	record: TaskRecord,
	new_status: TaskStatus,
	*,
	current_step: str | None = None,
	steps_completed: int | None = None,
	duration_ms: int | None = None,
	result: ResearchResult | None = None,
	error: TaskError | None = None,
	execution_metadata: ExecutionMetadata | None = None,
) -> TaskRecord:
	"""Validate and compute the next TaskRecord state for an atomic lifecycle transition."""
	validate_transition(record.status, new_status)
	now = datetime.now(UTC)

	started_at = record.started_at
	completed_at = record.completed_at
	computed_duration_ms = duration_ms if duration_ms is not None else record.duration_ms

	if new_status == TaskStatus.RUNNING:
		started_at = now
	elif new_status in TERMINAL_STATUSES:
		completed_at = now
		if computed_duration_ms is None and started_at is not None:
			computed_duration_ms = int(round(max((now - started_at).total_seconds(), 0.0) * 1000))

	resolved_metadata = (
		execution_metadata
		if execution_metadata is not None
		else (result.execution_metadata if result is not None else record.execution_metadata)
	)

	return replace(
		record,
		status=new_status,
		started_at=started_at,
		completed_at=completed_at,
		updated_at=now,
		duration_ms=computed_duration_ms,
		current_step=current_step if current_step is not None else record.current_step,
		steps_completed=steps_completed if steps_completed is not None else record.steps_completed,
		result=result if result is not None else record.result,
		error=error if error is not None else record.error,
		execution_metadata=resolved_metadata,
	)


class InMemoryTaskStore:
	"""Non-durable in-memory task store used for isolated unit tests and zero-DB runs."""

	def __init__(self) -> None:
		self._tasks: dict[str, TaskRecord] = {}
		self._lock = threading.Lock()

	@property
	def persistence_mode(self) -> PersistenceMode:
		return 'in_memory_temporary'

	def check_health(self) -> bool:
		return True

	def create(self, record: TaskRecord) -> TaskRecord:
		stored = replace(record, persistence_mode=self.persistence_mode)
		with self._lock:
			self._tasks[stored.task_id] = stored
		return stored

	def get(self, task_id: str) -> TaskRecord | None:
		with self._lock:
			return self._tasks.get(task_id)

	def list_tasks(
		self,
		*,
		status: TaskStatus | None = None,
		limit: int = 20,
		offset: int = 0,
	) -> tuple[list[TaskRecord], int]:
		with self._lock:
			items = list(self._tasks.values())
		if status is not None:
			items = [item for item in items if item.status == status]
		items.sort(key=lambda item: item.created_at, reverse=True)
		total = len(items)
		return items[offset : offset + limit], total

	def count_active(self) -> int:
		with self._lock:
			return sum(1 for item in self._tasks.values() if item.status in (TaskStatus.QUEUED, TaskStatus.RUNNING))

	def transition(
		self,
		task_id: str,
		new_status: TaskStatus,
		*,
		current_step: str | None = None,
		steps_completed: int | None = None,
		duration_ms: int | None = None,
		result: ResearchResult | None = None,
		error: TaskError | None = None,
		execution_metadata: ExecutionMetadata | None = None,
	) -> TaskRecord:
		with self._lock:
			record = self._tasks.get(task_id)
			if record is None:
				raise TaskNotFoundError(f'Task "{task_id}" was not found.')

			updated = apply_transition_to_record(
				record,
				new_status,
				current_step=current_step,
				steps_completed=steps_completed,
				duration_ms=duration_ms,
				result=result,
				error=error,
				execution_metadata=execution_metadata,
			)
			self._tasks[task_id] = updated
			return updated

	def update_progress(
		self,
		task_id: str,
		*,
		steps_completed: int,
		current_step: str,
	) -> TaskRecord | None:
		with self._lock:
			record = self._tasks.get(task_id)
			if record is None or record.status != TaskStatus.RUNNING:
				return None
			updated = replace(
				record,
				steps_completed=max(record.steps_completed, steps_completed),
				current_step=current_step,
				updated_at=datetime.now(UTC),
			)
			self._tasks[task_id] = updated
			return updated


def normalize_and_validate_domain(raw_domain: str) -> str:
	"""Validate a single domain string and return its normalized lowercase hostname."""
	domain = raw_domain.strip().lower()
	if not domain:
		raise TaskValidationError('Domain entries must not be empty.')
	if len(domain) > 253:
		raise TaskValidationError(f'Domain "{domain[:40]}..." exceeds maximum hostname length (253).')
	if any(ch.isspace() for ch in domain):
		raise TaskValidationError(f'Invalid domain "{raw_domain}": whitespace is not allowed.')
	if any(token in domain for token in ('://', '/', '?', '#', '@', ':', '*')):
		raise TaskValidationError(
			f'Invalid domain "{raw_domain}": provide a bare hostname without schemes, ports, paths, or wildcards.'
		)
	if domain in _DISALLOWED_HOSTNAMES or domain.endswith(_DISALLOWED_SUFFIXES):
		raise TaskValidationError(f'Domain "{raw_domain}" is not permitted (local or internal hostnames are blocked).')

	try:
		ipaddress.ip_address(domain)
	except ValueError:
		pass
	else:
		raise TaskValidationError(f'Invalid domain "{raw_domain}": IP addresses are not permitted.')

	labels = domain.split('.')
	if len(labels) < 2:
		raise TaskValidationError(f'Invalid domain "{raw_domain}": must include a valid domain and top-level domain.')
	for label in labels:
		if not _DOMAIN_LABEL_RE.match(label):
			raise TaskValidationError(f'Invalid domain "{raw_domain}": malformed DNS label "{label}".')
	if not _TLD_RE.match(labels[-1]):
		raise TaskValidationError(f'Invalid domain "{raw_domain}": invalid top-level domain.')

	return domain


def resolve_allowed_domains(raw_domains: list[str] | None, settings: Settings) -> tuple[str, ...]:
	"""Validate caller-supplied domains or return the configured safe default allowlist."""
	if raw_domains is None:
		return tuple(normalize_and_validate_domain(domain) for domain in settings.default_allowed_domains)

	if len(raw_domains) == 0:
		raise TaskValidationError('allowed_domains must contain at least one domain when provided, or be omitted.')
	if len(raw_domains) > settings.max_allowed_domains:
		raise TaskValidationError(f'allowed_domains cannot exceed {settings.max_allowed_domains} domains.')

	normalized: list[str] = []
	seen: set[str] = set()
	for entry in raw_domains:
		domain = normalize_and_validate_domain(entry)
		if domain not in seen:
			seen.add(domain)
			normalized.append(domain)
	return tuple(normalized)


def validate_task_text(raw_task: str, settings: Settings) -> str:
	"""Validate task length and read-only research safety policy."""
	normalized = ' '.join(raw_task.split())
	if not normalized:
		raise TaskValidationError('Task description must not be empty.')
	if len(normalized) > settings.max_task_length:
		raise TaskValidationError(
			f'Task description exceeds maximum length of {settings.max_task_length} characters (got {len(normalized)}).'
		)

	for category, pattern in _PROHIBITED_ACTION_RULES:
		if pattern.search(normalized):
			raise SafetyPolicyError(f'Task rejected by read-only safety policy: {category} is not permitted.')

	return normalized


class TaskSubmitter(Protocol):
	"""Background scheduler interface satisfied by ResearchTaskWorker."""

	def submit(self, task_id: str) -> None:
		"""Schedule a queued task for background execution."""
		...


class ResearchTaskService:
	"""Application service for validating, queuing, retrieving, and cancelling research tasks."""

	def __init__(
		self,
		store: TaskStore,
		settings: Settings,
		submitter: TaskSubmitter | None = None,
	) -> None:
		self._store = store
		self._settings = settings
		self._submitter = submitter

	def create_task(self, payload: TaskCreateRequest) -> TaskResponse:
		"""Validate a research task request, store it as queued, and schedule background execution."""
		if self._store.count_active() >= self._settings.max_queued_tasks:
			raise TaskQueueCapacityError(
				f'Task queue capacity ({self._settings.max_queued_tasks} active/queued tasks) reached. Try again later.'
			)

		cleaned_task = validate_task_text(payload.task, self._settings)
		allowed_domains = resolve_allowed_domains(payload.allowed_domains, self._settings)
		max_steps = payload.max_steps if payload.max_steps is not None else self._settings.default_max_steps
		timeout_seconds = (
			payload.timeout_seconds if payload.timeout_seconds is not None else self._settings.default_timeout_seconds
		)

		now = datetime.now(UTC)
		record = TaskRecord(
			task_id=str(uuid.uuid4()),
			task=cleaned_task,
			status=TaskStatus.QUEUED,
			allowed_domains=allowed_domains,
			created_at=now,
			updated_at=now,
			max_steps=max_steps,
			timeout_seconds=timeout_seconds,
			current_step='Queued for execution',
			persistence_mode=self._store.persistence_mode,
		)
		stored_record = self._store.create(record)
		logger.info(
			'Queued read-only research task task_id=%s domain_count=%d task_length=%d',
			stored_record.task_id,
			len(stored_record.allowed_domains),
			len(stored_record.task),
		)

		if self._submitter is not None and self._settings.enable_worker:
			self._submitter.submit(stored_record.task_id)

		return stored_record.to_response()

	def get_task(self, task_id: str) -> TaskResponse:
		"""Retrieve an existing task by ID or raise TaskNotFoundError."""
		cleaned_id = task_id.strip()
		if not cleaned_id:
			raise TaskValidationError('task_id must not be empty.')
		record = self._store.get(cleaned_id)
		if record is None:
			raise TaskNotFoundError(f'Task "{cleaned_id}" was not found.')
		return record.to_response()

	def list_tasks(
		self,
		*,
		status: TaskStatus | None = None,
		limit: int = 20,
		offset: int = 0,
	) -> TaskListResponse:
		"""List tasks newest-first with optional status filter and pagination."""
		records, total = self._store.list_tasks(status=status, limit=limit, offset=offset)
		return TaskListResponse(
			tasks=[record.to_response() for record in records],
			total=total,
			limit=limit,
			offset=offset,
			status_filter=status,
		)

	def export_task_markdown(self, task_id: str) -> str:
		"""Render a task and its verified research results as a clean Markdown report."""
		task = self.get_task(task_id)
		lines: list[str] = [
			f'# WebPilot AI Research Report — `{task.task_id}`',
			'',
			f'- **Task**: {redact_secrets(task.task)}',
			f'- **Status**: `{task.status.value}`',
			f'- **Policy Mode**: `{task.policy_mode}`',
			f'- **Allowed Domains**: {", ".join(f"`{d}`" for d in task.allowed_domains)}',
			f'- **Created At (UTC)**: `{task.created_at.isoformat()}`',
			f'- **Duration (ms)**: `{task.duration_ms if task.duration_ms is not None else "unavailable"}`',
			f'- **Steps Completed**: `{task.steps_completed} / {task.max_steps}`',
			'',
		]

		if task.result is not None:
			lines.extend(['## Summary', '', redact_secrets(task.result.summary), ''])
			if task.result.findings:
				lines.extend(['## Findings', ''])
				for idx, finding in enumerate(task.result.findings, start=1):
					lines.append(
						f'{idx}. **{redact_secrets(finding.title)}** (`{finding.source_status.value}`) — '
						f'{redact_secrets(finding.description)} ([source]({finding.relevant_url}))'
					)
				lines.append('')
			if task.result.sources:
				lines.extend(
					['## Verified & Observed Sources', '', '| Status | Domain | Title | URL |', '| --- | --- | --- | --- |']
				)
				for src in task.result.sources:
					title = redact_secrets(src.title) if src.title else '—'
					lines.append(f'| `{src.status.value}` | `{src.domain}` | {title} | {src.url} |')
				lines.append('')
		elif task.error is not None:
			lines.extend(
				[
					'## Error',
					'',
					f'- **Code**: `{task.error.error_code}`',
					f'- **Message**: {redact_secrets(task.error.message)}',
					'',
				]
			)
		else:
			lines.extend(['## Current State', '', f'Current step: `{task.current_step or task.status.value}`', ''])

		meta = task.execution_metadata
		if meta is not None:
			lines.extend(
				[
					'## Execution Telemetry',
					'',
					f'- **Model**: `{meta.model or "unavailable"}`',
					f'- **Tokens (In / Out / Cache)**: `{meta.input_tokens} / {meta.output_tokens} / {meta.cache_read_tokens}`',
					f'- **Model Requests**: `{meta.model_requests}`',
					f'- **Cost (USD)**: `{meta.cost_usd if meta.cost_usd is not None else "unavailable"}`',
					f'- **Confirmed Navigations**: `{meta.navigations_confirmed}`',
					f'- **Dropped Unverified (Findings / Sources)**: `{meta.unverified_findings_dropped} / {meta.unverified_sources_dropped}`',
					'',
				]
			)

		return '\n'.join(lines)
