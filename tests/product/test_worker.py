"""Mocked end-to-end tests for background worker lifecycle, concurrency, cancellation, and API integration."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import httpx
import pytest

from webpilot.config import Settings
from webpilot.main import create_app
from webpilot.schemas.research import ExecutionMetadata, Finding, ResearchResult, Source, SourceStatus
from webpilot.schemas.tasks import TaskStatus
from webpilot.services.agent_executor import ExecutionOutcome, ProgressCallback
from webpilot.services.research import InMemoryTaskStore, InvalidTaskTransitionError, TaskRecord


class ControllableExecutor:
	"""Mock AgentExecutor allowing deterministic inspection of queued, running, and terminal states."""

	def __init__(self) -> None:
		self.calls: list[dict[str, object]] = []
		self.started_events: dict[str, asyncio.Event] = {}
		self.release_events: dict[str, asyncio.Event] = {}
		self.outcomes: dict[str, ExecutionOutcome] = {}
		self.raise_on_task: dict[str, Exception] = {}
		self.default_outcome: ExecutionOutcome | None = None
		self.hold_execution = False
		self.active_count = 0
		self.max_observed_concurrent = 0

	async def execute(
		self,
		*,
		task_id: str,
		task: str,
		allowed_domains: tuple[str, ...],
		max_steps: int,
		timeout_seconds: float,
		on_progress: ProgressCallback | None = None,
	) -> ExecutionOutcome:
		self.calls.append(
			{
				'task_id': task_id,
				'task': task,
				'allowed_domains': allowed_domains,
				'max_steps': max_steps,
				'timeout_seconds': timeout_seconds,
			}
		)
		self.active_count += 1
		self.max_observed_concurrent = max(self.max_observed_concurrent, self.active_count)
		try:
			started = self.started_events.setdefault(task_id, asyncio.Event())
			started.set()

			if on_progress is not None:
				on_progress(1, f'Step 1: Searching permitted domains for {task[:30]}')

			if self.hold_execution:
				release = self.release_events.setdefault(task_id, asyncio.Event())
				await release.wait()

			if task_id in self.raise_on_task:
				raise self.raise_on_task[task_id]

			if on_progress is not None:
				on_progress(2, 'Step 2: Extracting research findings and verified sources')

			if task_id in self.outcomes:
				return self.outcomes[task_id]
			if self.default_outcome is not None:
				return self.default_outcome

			return ExecutionOutcome(
				status='completed',
				steps_completed=2,
				duration_ms=42,
				result=ResearchResult(
					summary=f'Completed research for: {task}',
					findings=[
						Finding(
							title='Primary finding',
							description=f'Verified public information on {allowed_domains[0]}.',
							relevant_url=f'https://{allowed_domains[0]}/research',
							source_status=SourceStatus.VERIFIED,
						)
					],
					sources=[
						Source(
							title='Verified Source',
							url=f'https://{allowed_domains[0]}/research',
							domain=allowed_domains[0],
							status=SourceStatus.VERIFIED,
						)
					],
					execution_metadata=ExecutionMetadata(
						duration_ms=42,
						steps_completed=2,
						model='mock:model',
						executed_at=datetime.now(UTC),
						navigations_confirmed=1,
					),
				),
			)
		finally:
			self.active_count -= 1


def _make_settings(**overrides: object) -> Settings:
	defaults: dict[str, object] = {
		'environment': 'test',
		'log_level': 'WARNING',
		'max_task_length': 500,
		'max_allowed_domains': 5,
		'max_concurrent_tasks': 2,
		'max_queued_tasks': 10,
		'default_max_steps': 8,
		'default_timeout_seconds': 45.0,
		'enable_worker': True,
	}
	defaults.update(overrides)
	return Settings(**defaults)  # type: ignore[arg-type]


async def test_task_lifecycle_queued_to_running_to_completed() -> None:
	executor = ControllableExecutor()
	executor.hold_execution = True
	app = create_app(settings=_make_settings(), executor=executor)

	async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://testserver') as client:
		health = await client.get('/health')
		assert health.status_code == 200
		assert health.json()['execution_mode'] == 'read_only_background'
		assert health.json()['worker_enabled'] is True

		created = await client.post(
			'/api/tasks',
			json={
				'task': 'Find the latest AI Engineer internships in India.',
				'allowed_domains': ['github.com', 'docs.python.org'],
			},
		)
		assert created.status_code == 201
		created_body = created.json()
		task_id = created_body['task_id']
		assert created_body['status'] == 'queued'
		assert created_body['allowed_domains'] == ['github.com', 'docs.python.org']
		assert created_body['result'] is None

		# Wait until worker enters running state
		for _ in range(50):
			if task_id in executor.started_events:
				break
			await asyncio.sleep(0.01)
		await executor.started_events[task_id].wait()
		await asyncio.sleep(0)

		running_resp = await client.get(f'/api/tasks/{task_id}')
		assert running_resp.status_code == 200
		running_body = running_resp.json()
		assert running_body['status'] == 'running'
		assert running_body['started_at'] is not None
		assert running_body['steps_completed'] == 1
		assert 'Step 1:' in (running_body['current_step'] or '')

		# Release worker to complete
		executor.release_events[task_id].set()
		final_state = await app.state.worker.wait_for_task(task_id, timeout=5.0)
		assert final_state is not None

		completed_resp = await client.get(f'/api/tasks/{task_id}')
		assert completed_resp.status_code == 200
		body = completed_resp.json()
		assert body['status'] == 'completed'
		assert body['completed_at'] is not None
		assert body['duration_ms'] == 42
		assert body['steps_completed'] == 2
		assert body['error'] is None
		assert body['result']['summary'] == 'Completed research for: Find the latest AI Engineer internships in India.'
		assert body['result']['sources'][0]['url'] == 'https://github.com/research'
		assert body['result']['sources'][0]['domain'] == 'github.com'
		assert executor.calls[0]['allowed_domains'] == ('github.com', 'docs.python.org')

		listed = await client.get('/api/tasks?status=completed')
		assert listed.status_code == 200
		assert listed.json()['total'] == 1
		assert listed.json()['tasks'][0]['task_id'] == task_id

		exported = await client.get(f'/api/tasks/{task_id}/export')
		assert exported.status_code == 200
		assert 'text/markdown' in exported.headers['content-type']
		assert 'WebPilot AI Research Report' in exported.text
		assert 'https://github.com/research' in exported.text
		assert '## Execution Telemetry' in exported.text


async def test_worker_transitions_to_failed_on_executor_failure_and_exception() -> None:
	executor = ControllableExecutor()
	app = create_app(settings=_make_settings(), executor=executor)

	async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://testserver') as client:
		# Case 1: Executor returns a failure outcome (e.g. timeout)
		executor.default_outcome = ExecutionOutcome(
			status='failed',
			error_code='execution_timeout',
			error_message='Research agent exceeded timeout of 45s before completing.',
			steps_completed=3,
			duration_ms=45000,
		)
		r1 = await client.post('/api/tasks', json={'task': 'Research AI frameworks.'})
		assert r1.status_code == 201
		t1 = r1.json()['task_id']
		await app.state.worker.wait_for_task(t1, timeout=5.0)

		res1 = (await client.get(f'/api/tasks/{t1}')).json()
		assert res1['status'] == 'failed'
		assert res1['completed_at'] is not None
		assert res1['result'] is None
		assert res1['error'] == {
			'error_code': 'execution_timeout',
			'message': 'Research agent exceeded timeout of 45s before completing.',
		}

		# Case 2: Executor raises an unhandled exception; task must never stay running
		executor.default_outcome = None
		r2 = await client.post('/api/tasks', json={'task': 'Research Python 3.13 features.'})
		t2 = r2.json()['task_id']
		executor.raise_on_task[t2] = RuntimeError('Boom with secret api_key=should-not-leak')
		await app.state.worker.wait_for_task(t2, timeout=5.0)

		res2 = (await client.get(f'/api/tasks/{t2}')).json()
		assert res2['status'] == 'failed'
		assert res2['error']['error_code'] == 'worker_error'
		assert 'should-not-leak' not in res2['error']['message']
		assert 'Traceback' not in res2['error']['message']


async def test_task_cancellation_transitions_safely_and_rejects_terminal_cancel() -> None:
	executor = ControllableExecutor()
	executor.hold_execution = True
	app = create_app(settings=_make_settings(), executor=executor)

	async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://testserver') as client:
		created = await client.post('/api/tasks', json={'task': 'Research open source browser agents.'})
		task_id = created.json()['task_id']

		for _ in range(50):
			if task_id in executor.started_events:
				break
			await asyncio.sleep(0.01)
		await executor.started_events[task_id].wait()

		cancelled = await client.post(f'/api/tasks/{task_id}/cancel')
		assert cancelled.status_code == 200
		assert cancelled.json()['status'] == 'cancelled'
		assert cancelled.json()['completed_at'] is not None

		# Cancelling an already-terminal task returns 409 Conflict
		second_cancel = await client.post(f'/api/tasks/{task_id}/cancel')
		assert second_cancel.status_code == 409
		assert second_cancel.json()['error_code'] == 'invalid_task_transition'


async def test_concurrent_tasks_respect_concurrency_limit_and_preserve_state() -> None:
	executor = ControllableExecutor()
	app = create_app(settings=_make_settings(max_concurrent_tasks=2), executor=executor)

	async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://testserver') as client:
		submissions = []
		for i in range(5):
			resp = await client.post(
				'/api/tasks',
				json={
					'task': f'Research open-source AI project number {i}.',
					'allowed_domains': ['github.com'] if i % 2 == 0 else ['pypi.org'],
				},
			)
			assert resp.status_code == 201
			submissions.append(resp.json()['task_id'])

		for tid in submissions:
			await app.state.worker.wait_for_task(tid, timeout=5.0)

		assert executor.max_observed_concurrent <= 2

		for i, tid in enumerate(submissions):
			body = (await client.get(f'/api/tasks/{tid}')).json()
			assert body['status'] == 'completed'
			assert body['task'] == f'Research open-source AI project number {i}.'
			expected_domain = 'github.com' if i % 2 == 0 else 'pypi.org'
			assert body['allowed_domains'] == [expected_domain]
			assert body['result']['sources'][0]['domain'] == expected_domain


async def test_queue_capacity_limit_rejects_excess_tasks() -> None:
	executor = ControllableExecutor()
	executor.hold_execution = True
	app = create_app(settings=_make_settings(max_queued_tasks=2, max_concurrent_tasks=1), executor=executor)

	async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://testserver') as client:
		r1 = await client.post('/api/tasks', json={'task': 'Task one research.'})
		r2 = await client.post('/api/tasks', json={'task': 'Task two research.'})
		r3 = await client.post('/api/tasks', json={'task': 'Task three research.'})

		assert r1.status_code == 201
		assert r2.status_code == 201
		assert r3.status_code == 429
		assert r3.json()['error_code'] == 'queue_capacity_exceeded'

		for tid in (r1.json()['task_id'], r2.json()['task_id']):
			executor.release_events.setdefault(tid, asyncio.Event()).set()


def test_task_store_enforces_valid_lifecycle_transitions() -> None:
	store = InMemoryTaskStore()
	now = datetime.now(UTC)
	record = TaskRecord(
		task_id='t-1',
		task='Research FastAPI',
		status=TaskStatus.QUEUED,
		allowed_domains=('github.com',),
		created_at=now,
		updated_at=now,
		max_steps=5,
		timeout_seconds=30.0,
	)
	store.create(record)

	# Cannot jump directly from queued to completed
	with pytest.raises(InvalidTaskTransitionError):
		store.transition('t-1', TaskStatus.COMPLETED)

	running = store.transition('t-1', TaskStatus.RUNNING, current_step='Step 1')
	assert running.status == TaskStatus.RUNNING
	assert running.started_at is not None

	completed = store.transition('t-1', TaskStatus.COMPLETED, current_step='Done')
	assert completed.status == TaskStatus.COMPLETED
	assert completed.completed_at is not None

	# Terminal state cannot transition again
	with pytest.raises(InvalidTaskTransitionError):
		store.transition('t-1', TaskStatus.FAILED)
	with pytest.raises(InvalidTaskTransitionError):
		store.transition('t-1', TaskStatus.CANCELLED)

	# Progress updates after terminal transition are ignored
	assert store.update_progress('t-1', steps_completed=99, current_step='Late') is None
