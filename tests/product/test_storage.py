"""Automated tests for Milestone 3 durable SQLAlchemy TaskStore, recovery, and system status."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from tests.product.test_worker import ControllableExecutor
from webpilot.config import Settings
from webpilot.main import create_app
from webpilot.schemas.research import ExecutionMetadata, Finding, ResearchResult, Source, SourceStatus
from webpilot.schemas.tasks import TaskStatus
from webpilot.services.research import InvalidTaskTransitionError, TaskRecord
from webpilot.services.storage import SqlAlchemyTaskStore, normalize_database_url


def test_normalize_database_url_maps_postgres_and_sqlite() -> None:
	assert normalize_database_url('postgres://user:pass@host/db?sslmode=require') == (
		'postgresql+psycopg://user:pass@host/db?sslmode=require',
		'postgres_persistent',
	)
	assert normalize_database_url('postgresql://user:pass@host/db') == (
		'postgresql+psycopg://user:pass@host/db',
		'postgres_persistent',
	)
	assert normalize_database_url('postgresql+psycopg2://user:pass@host/db') == (
		'postgresql+psycopg://user:pass@host/db',
		'postgres_persistent',
	)
	assert normalize_database_url('sqlite:///./webpilot.db') == (
		'sqlite:///./webpilot.db',
		'sqlite_persistent',
	)
	with pytest.raises(ValueError, match='Unsupported database URL scheme'):
		normalize_database_url('mysql://user:pass@host/db')


def test_sqlalchemy_store_persists_across_restarts_and_enforces_transitions(tmp_path: Path) -> None:
	db_path = tmp_path / 'webpilot_test.db'
	db_url = f'sqlite:///{db_path.as_posix()}'

	store1 = SqlAlchemyTaskStore(db_url)
	assert store1.persistence_mode == 'sqlite_persistent'
	assert store1.check_health() is True

	now = datetime.now(UTC)
	record = TaskRecord(
		task_id='task-persist-1',
		task='Research SQLAlchemy 2.0 async and sync patterns.',
		status=TaskStatus.QUEUED,
		allowed_domains=('docs.python.org', 'github.com'),
		created_at=now,
		updated_at=now,
		max_steps=6,
		timeout_seconds=60.0,
		current_step='Queued for execution',
	)
	created = store1.create(record)
	assert created.persistence_mode == 'sqlite_persistent'

	with pytest.raises(InvalidTaskTransitionError):
		store1.transition('task-persist-1', TaskStatus.COMPLETED)

	running = store1.transition('task-persist-1', TaskStatus.RUNNING, current_step='Step 1: Navigating')
	assert running.status == TaskStatus.RUNNING
	assert running.started_at is not None

	progressed = store1.update_progress('task-persist-1', steps_completed=2, current_step='Step 2: Extracting')
	assert progressed is not None
	assert progressed.steps_completed == 2

	result = ResearchResult(
		summary='SQLAlchemy 2.0 provides Mapped annotations and typed sessions.',
		findings=[
			Finding(
				title='Typed ORM',
				description='DeclarativeBase and Mapped columns support static type checking.',
				relevant_url='https://docs.python.org/3/',
				source_status=SourceStatus.VERIFIED,
				evidence_excerpt='Typed declarative models.',
			)
		],
		sources=[
			Source(
				title='Python Docs',
				url='https://docs.python.org/3/',
				domain='docs.python.org',
				status=SourceStatus.VERIFIED,
				evidence_excerpt='Typed declarative models.',
			)
		],
		execution_metadata=ExecutionMetadata(
			duration_ms=1250,
			steps_completed=2,
			model='openai:gpt-4o-mini',
			executed_at=now,
			input_tokens=150,
			output_tokens=60,
			model_requests=2,
			navigations_confirmed=1,
		),
	)
	completed = store1.transition(
		'task-persist-1',
		TaskStatus.COMPLETED,
		current_step='Research completed',
		steps_completed=2,
		duration_ms=1250,
		result=result,
	)
	assert completed.status == TaskStatus.COMPLETED
	assert store1.update_progress('task-persist-1', steps_completed=9, current_step='Ignored') is None
	store1.dispose()

	# Simulate process restart with a brand new SqlAlchemyTaskStore pointing at the same SQLite file
	store2 = SqlAlchemyTaskStore(db_url)
	loaded = store2.get('task-persist-1')
	assert loaded is not None
	assert loaded.status == TaskStatus.COMPLETED
	assert loaded.persistence_mode == 'sqlite_persistent'
	assert loaded.result is not None
	assert loaded.result.summary == result.summary
	assert len(loaded.result.findings) == 1
	assert loaded.result.findings[0].relevant_url == 'https://docs.python.org/3/'
	assert len(loaded.result.sources) == 1
	assert loaded.result.sources[0].status == SourceStatus.VERIFIED

	items, total = store2.list_tasks(status=TaskStatus.COMPLETED, limit=10, offset=0)
	assert total == 1
	assert items[0].task_id == 'task-persist-1'
	assert store2.count_active() == 0
	store2.dispose()


async def test_lifespan_recovers_interrupted_and_queued_tasks(tmp_path: Path) -> None:
	db_path = tmp_path / 'recovery.db'
	db_url = f'sqlite:///{db_path.as_posix()}'

	seed_store = SqlAlchemyTaskStore(db_url)
	now = datetime.now(UTC)
	seed_store.create(
		TaskRecord(
			task_id='orphan-running',
			task='Orphaned running task',
			status=TaskStatus.RUNNING,
			allowed_domains=('github.com',),
			created_at=now,
			updated_at=now,
			started_at=now,
			max_steps=5,
			timeout_seconds=30.0,
		)
	)
	seed_store.create(
		TaskRecord(
			task_id='pending-queued',
			task='Pending queued task',
			status=TaskStatus.QUEUED,
			allowed_domains=('github.com',),
			created_at=now,
			updated_at=now,
			max_steps=5,
			timeout_seconds=30.0,
		)
	)
	seed_store.dispose()

	executor = ControllableExecutor()
	app = create_app(
		settings=Settings(
			environment='test',
			log_level='WARNING',
			database_url=db_url,
			enable_worker=True,
		),
		executor=executor,
	)

	async with app.router.lifespan_context(app):
		await app.state.worker.wait_for_task('pending-queued', timeout=5.0)
		async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://testserver') as client:
			orphan = (await client.get('/api/tasks/orphan-running')).json()
			assert orphan['status'] == 'failed'
			assert orphan['error']['error_code'] == 'worker_interrupted'
			assert orphan['persistence_mode'] == 'sqlite_persistent'

			queued = (await client.get('/api/tasks/pending-queued')).json()
			assert queued['status'] == 'completed'
			assert queued['persistence_mode'] == 'sqlite_persistent'

			sys_status = await client.get('/api/system/status')
			assert sys_status.status_code == 200
			status_body = sys_status.json()
			assert status_body['persistence_mode'] == 'sqlite_persistent'
			assert status_body['database_connected'] is True
			assert status_body['total_tasks'] == 2
			assert status_body['active_tasks'] == 0


def test_api_creates_durable_tasks_and_serves_evaluation_report(tmp_path: Path) -> None:
	db_path = tmp_path / 'api_durable.db'
	db_url = f'sqlite:///{db_path.as_posix()}'
	app = create_app(
		settings=Settings(
			environment='test',
			log_level='WARNING',
			database_url=db_url,
			enable_worker=False,
		)
	)
	with TestClient(app) as client:
		created = client.post('/api/tasks', json={'task': 'Compare FastAPI and Pydantic AI releases.'})
		assert created.status_code == 201
		body = created.json()
		assert body['persistence_mode'] == 'sqlite_persistent'

		eval_resp = client.get('/api/evaluation')
		assert eval_resp.status_code == 200
		eval_body = eval_resp.json()
		assert eval_body['execution_mode'] == 'deterministic_mocked'
		assert len(eval_body['scenarios']) >= 3

		status_resp = client.get('/api/system/status')
		assert status_resp.status_code == 200
		assert status_resp.json()['persistence_mode'] == 'sqlite_persistent'
		assert status_resp.json()['total_tasks'] == 1
