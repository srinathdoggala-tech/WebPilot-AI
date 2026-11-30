"""Lightweight asynchronous background worker for queued WebPilot research tasks."""

from __future__ import annotations

import asyncio
import contextlib
import logging

from webpilot.config import Settings
from webpilot.schemas.tasks import TaskError, TaskResponse, TaskStatus
from webpilot.services.agent_executor import AgentExecutor
from webpilot.services.research import (
	TERMINAL_STATUSES,
	InvalidTaskTransitionError,
	TaskNotFoundError,
	TaskStore,
)

logger = logging.getLogger('webpilot.services.worker')


class ResearchTaskWorker:
	"""Runs queued research tasks asynchronously with bounded concurrency and safe cancellation."""

	def __init__(
		self,
		*,
		store: TaskStore,
		executor: AgentExecutor,
		settings: Settings,
	) -> None:
		self._store = store
		self._executor = executor
		self._settings = settings
		self._semaphore = asyncio.Semaphore(settings.max_concurrent_tasks)
		self._tasks: dict[str, asyncio.Task[None]] = {}

	@property
	def active_task_count(self) -> int:
		"""Number of background task coroutines currently tracked by the worker."""
		return len(self._tasks)

	def submit(self, task_id: str) -> None:
		"""Schedule a queued task on the active event loop without blocking the caller."""
		if task_id in self._tasks:
			return
		bg_task = asyncio.create_task(self._run_task(task_id), name=f'webpilot-worker-{task_id}')
		self._tasks[task_id] = bg_task

	async def _run_task(self, task_id: str) -> None:
		try:
			async with self._semaphore:
				record = self._store.get(task_id)
				if record is None or record.status != TaskStatus.QUEUED:
					return

				try:
					self._store.transition(
						task_id,
						TaskStatus.RUNNING,
						current_step='Initializing research execution',
					)
				except InvalidTaskTransitionError:
					return

				def on_progress(steps_completed: int, current_step: str) -> None:
					self._store.update_progress(
						task_id,
						steps_completed=steps_completed,
						current_step=current_step,
					)

				outcome = await self._executor.execute(
					task_id=record.task_id,
					task=record.task,
					allowed_domains=record.allowed_domains,
					max_steps=record.max_steps,
					timeout_seconds=record.timeout_seconds,
					on_progress=on_progress,
				)

				latest = self._store.get(task_id)
				if latest is None or latest.status in TERMINAL_STATUSES:
					return

				if outcome.status == 'completed' and outcome.result is not None:
					self._store.transition(
						task_id,
						TaskStatus.COMPLETED,
						current_step='Research completed',
						steps_completed=outcome.steps_completed,
						duration_ms=outcome.duration_ms,
						result=outcome.result,
						execution_metadata=outcome.execution_metadata or outcome.result.execution_metadata,
					)
					logger.info(
						'Completed research task task_id=%s steps=%d duration_ms=%s',
						task_id,
						outcome.steps_completed,
						outcome.duration_ms,
					)
				else:
					err = TaskError(
						error_code=outcome.error_code or 'execution_failed',
						message=outcome.error_message or 'Research task failed.',
					)
					self._store.transition(
						task_id,
						TaskStatus.FAILED,
						current_step='Execution failed',
						steps_completed=outcome.steps_completed,
						duration_ms=outcome.duration_ms,
						error=err,
						execution_metadata=outcome.execution_metadata,
					)
					logger.warning(
						'Failed research task task_id=%s error_code=%s',
						task_id,
						err.error_code,
					)
		except asyncio.CancelledError:
			current = self._store.get(task_id)
			if current is not None and current.status not in TERMINAL_STATUSES:
				with contextlib.suppress(InvalidTaskTransitionError):
					self._store.transition(
						task_id,
						TaskStatus.CANCELLED,
						current_step='Cancelled',
						error=TaskError(error_code='task_cancelled', message='Task was cancelled.'),
					)
			logger.info('Cancelled research task task_id=%s', task_id)
		except Exception as exc:
			logger.exception('Worker exception for task_id=%s error_type=%s', task_id, type(exc).__name__)
			current = self._store.get(task_id)
			if current is not None and current.status not in TERMINAL_STATUSES:
				with contextlib.suppress(InvalidTaskTransitionError):
					self._store.transition(
						task_id,
						TaskStatus.FAILED,
						current_step='Execution failed',
						error=TaskError(
							error_code='worker_error',
							message=f'Background worker failed unexpectedly ({type(exc).__name__}).',
						),
					)
		finally:
			self._tasks.pop(task_id, None)

	async def cancel(self, task_id: str) -> TaskResponse:
		"""Cancel a queued or running task and wait briefly for cleanup if running."""
		cleaned_id = task_id.strip()
		record = self._store.get(cleaned_id)
		if record is None:
			raise TaskNotFoundError(f'Task "{cleaned_id}" was not found.')

		if record.status in TERMINAL_STATUSES:
			raise InvalidTaskTransitionError(f'Cannot cancel task "{cleaned_id}" because it is already {record.status.value}.')

		bg_task = self._tasks.get(cleaned_id)
		if record.status == TaskStatus.QUEUED:
			updated = self._store.transition(
				cleaned_id,
				TaskStatus.CANCELLED,
				current_step='Cancelled before execution',
				error=TaskError(error_code='task_cancelled', message='Task was cancelled while queued.'),
			)
			if bg_task is not None and not bg_task.done():
				bg_task.cancel()
				with contextlib.suppress(asyncio.CancelledError, Exception):
					await asyncio.wait_for(bg_task, timeout=2.0)
			return updated.to_response()

		if bg_task is not None and not bg_task.done():
			bg_task.cancel()
			with contextlib.suppress(asyncio.CancelledError, TimeoutError, Exception):
				await asyncio.wait_for(bg_task, timeout=5.0)

		latest = self._store.get(cleaned_id)
		if latest is not None and latest.status not in TERMINAL_STATUSES:
			latest = self._store.transition(
				cleaned_id,
				TaskStatus.CANCELLED,
				current_step='Cancelled',
				error=TaskError(error_code='task_cancelled', message='Task was cancelled.'),
			)
		assert latest is not None
		return latest.to_response()

	async def wait_for_task(self, task_id: str, timeout: float = 10.0) -> TaskResponse | None:
		"""Await completion of a tracked background task (primarily for tests and graceful shutdown)."""
		bg_task = self._tasks.get(task_id)
		if bg_task is not None:
			await asyncio.wait_for(asyncio.shield(bg_task), timeout=timeout)
		record = self._store.get(task_id)
		return record.to_response() if record is not None else None

	async def shutdown(self) -> None:
		"""Cancel and await all active background tasks on application shutdown."""
		pending = list(self._tasks.values())
		for task in pending:
			if not task.done():
				task.cancel()
		if pending:
			await asyncio.gather(*pending, return_exceptions=True)
