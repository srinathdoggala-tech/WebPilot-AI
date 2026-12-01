"""Durable SQLAlchemy task store supporting PostgreSQL (Neon/Postgres) and SQLite."""

from __future__ import annotations

import logging
import threading
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
	JSON,
	DateTime,
	Float,
	ForeignKey,
	Integer,
	String,
	Text,
	create_engine,
	delete,
	event,
	func,
	select,
	text,
)
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, selectinload
from sqlalchemy.pool import StaticPool

from webpilot.schemas.research import ExecutionMetadata, Finding, ResearchResult, Source, SourceStatus
from webpilot.schemas.tasks import PersistenceMode, TaskError, TaskStatus
from webpilot.services.research import (
	TaskNotFoundError,
	TaskRecord,
	apply_transition_to_record,
)

logger = logging.getLogger('webpilot.services.storage')


class Base(DeclarativeBase):
	"""SQLAlchemy declarative base for WebPilot AI durable tables."""


class TaskRow(Base):
	"""Persisted research task lifecycle, metadata, and outcome row."""

	__tablename__ = 'webpilot_tasks'

	task_id: Mapped[str] = mapped_column(String(64), primary_key=True)
	task: Mapped[str] = mapped_column(Text, nullable=False)
	status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
	allowed_domains: Mapped[list[str]] = mapped_column(JSON, nullable=False)
	created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
	started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
	completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
	updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
	duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
	current_step: Mapped[str | None] = mapped_column(Text, nullable=True)
	steps_completed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
	max_steps: Mapped[int] = mapped_column(Integer, nullable=False)
	timeout_seconds: Mapped[float] = mapped_column(Float, nullable=False)
	summary: Mapped[str | None] = mapped_column(Text, nullable=True)
	error_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
	execution_metadata_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

	findings: Mapped[list[FindingRow]] = relationship(
		back_populates='task_row',
		cascade='all, delete-orphan',
		order_by='FindingRow.position',
	)
	sources: Mapped[list[SourceRow]] = relationship(
		back_populates='task_row',
		cascade='all, delete-orphan',
		order_by='SourceRow.position',
	)


class FindingRow(Base):
	"""Normalized evidence-backed research finding linked to a TaskRow."""

	__tablename__ = 'webpilot_findings'

	id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
	task_id: Mapped[str] = mapped_column(
		String(64),
		ForeignKey('webpilot_tasks.task_id', ondelete='CASCADE'),
		nullable=False,
		index=True,
	)
	position: Mapped[int] = mapped_column(Integer, nullable=False)
	title: Mapped[str] = mapped_column(Text, nullable=False)
	description: Mapped[str] = mapped_column(Text, nullable=False)
	relevant_url: Mapped[str] = mapped_column(Text, nullable=False)
	source_status: Mapped[str] = mapped_column(String(32), nullable=False)
	evidence_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)

	task_row: Mapped[TaskRow] = relationship(back_populates='findings')


class SourceRow(Base):
	"""Normalized verified/observed source URL linked to a TaskRow."""

	__tablename__ = 'webpilot_sources'

	id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
	task_id: Mapped[str] = mapped_column(
		String(64),
		ForeignKey('webpilot_tasks.task_id', ondelete='CASCADE'),
		nullable=False,
		index=True,
	)
	position: Mapped[int] = mapped_column(Integer, nullable=False)
	title: Mapped[str | None] = mapped_column(Text, nullable=True)
	url: Mapped[str] = mapped_column(Text, nullable=False)
	domain: Mapped[str] = mapped_column(String(255), nullable=False)
	status: Mapped[str] = mapped_column(String(32), nullable=False)
	evidence_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)

	task_row: Mapped[TaskRow] = relationship(back_populates='sources')


def normalize_database_url(raw_url: str) -> tuple[str, PersistenceMode]:
	"""Normalize a PostgreSQL or SQLite URL for SQLAlchemy 2.x + psycopg v3."""
	url = raw_url.strip()
	if not url:
		raise ValueError('Database URL must not be empty.')
	if url.startswith('postgres://'):
		return 'postgresql+psycopg://' + url[len('postgres://') :], 'postgres_persistent'
	if url.startswith('postgresql://'):
		return 'postgresql+psycopg://' + url[len('postgresql://') :], 'postgres_persistent'
	if url.startswith('postgresql+psycopg2://'):
		return 'postgresql+psycopg://' + url[len('postgresql+psycopg2://') :], 'postgres_persistent'
	if url.startswith('postgresql+psycopg://'):
		return url, 'postgres_persistent'
	if url.startswith('sqlite://'):
		return url, 'sqlite_persistent'
	raise ValueError(f'Unsupported database URL scheme for WebPilot durable storage: {url.split("://", 1)[0]}')


def _ensure_utc(dt: datetime | None) -> datetime | None:
	if dt is None:
		return None
	if dt.tzinfo is None:
		return dt.replace(tzinfo=UTC)
	return dt.astimezone(UTC)


def _create_configured_engine(normalized_url: str, mode: PersistenceMode) -> Engine:
	if mode == 'sqlite_persistent':
		kwargs: dict[str, Any] = {'connect_args': {'check_same_thread': False}}
		if normalized_url in ('sqlite://', 'sqlite:///:memory:'):
			kwargs['poolclass'] = StaticPool
		engine = create_engine(normalized_url, **kwargs)

		@event.listens_for(engine, 'connect')
		def _set_sqlite_pragmas(dbapi_connection: Any, _connection_record: Any) -> None:
			cursor = dbapi_connection.cursor()
			cursor.execute('PRAGMA foreign_keys=ON')
			cursor.close()

		return engine

	return create_engine(
		normalized_url,
		pool_pre_ping=True,
		pool_recycle=300,
	)


class SqlAlchemyTaskStore:
	"""Durable TaskStore backed by PostgreSQL or SQLite via SQLAlchemy 2.x."""

	def __init__(self, database_url: str) -> None:
		normalized_url, mode = normalize_database_url(database_url)
		self._mode: PersistenceMode = mode
		self._engine: Engine = _create_configured_engine(normalized_url, mode)
		self._lock = threading.Lock()
		Base.metadata.create_all(self._engine)
		logger.info('Initialized SqlAlchemyTaskStore (mode=%s)', self._mode)

	@property
	def persistence_mode(self) -> PersistenceMode:
		return self._mode

	@property
	def engine(self) -> Engine:
		return self._engine

	def check_health(self) -> bool:
		try:
			with self._engine.connect() as conn:
				conn.execute(text('SELECT 1'))
			return True
		except Exception:
			return False

	def dispose(self) -> None:
		"""Close database connection pool cleanly."""
		self._engine.dispose()

	def _row_to_record(self, row: TaskRow) -> TaskRecord:
		metadata = (
			ExecutionMetadata.model_validate(row.execution_metadata_json) if row.execution_metadata_json is not None else None
		)
		error = TaskError.model_validate(row.error_json) if row.error_json is not None else None
		result: ResearchResult | None = None
		if row.summary is not None and metadata is not None:
			findings = [
				Finding(
					title=f.title,
					description=f.description,
					relevant_url=f.relevant_url,
					source_status=SourceStatus(f.source_status),
					evidence_excerpt=f.evidence_excerpt,
				)
				for f in sorted(row.findings, key=lambda item: item.position)
			]
			sources = [
				Source(
					title=s.title,
					url=s.url,
					domain=s.domain,
					status=SourceStatus(s.status),
					evidence_excerpt=s.evidence_excerpt,
				)
				for s in sorted(row.sources, key=lambda item: item.position)
			]
			result = ResearchResult(
				summary=row.summary,
				findings=findings,
				sources=sources,
				execution_metadata=metadata,
			)

		created_at = _ensure_utc(row.created_at)
		updated_at = _ensure_utc(row.updated_at)
		assert created_at is not None and updated_at is not None
		return TaskRecord(
			task_id=row.task_id,
			task=row.task,
			status=TaskStatus(row.status),
			allowed_domains=tuple(str(d) for d in (row.allowed_domains or [])),
			created_at=created_at,
			updated_at=updated_at,
			max_steps=row.max_steps,
			timeout_seconds=row.timeout_seconds,
			started_at=_ensure_utc(row.started_at),
			completed_at=_ensure_utc(row.completed_at),
			duration_ms=row.duration_ms,
			current_step=row.current_step,
			steps_completed=row.steps_completed,
			result=result,
			error=error,
			execution_metadata=metadata,
			persistence_mode=self._mode,
		)

	def _sync_result_children(self, session: Session, row: TaskRow, result: ResearchResult) -> None:
		row.summary = result.summary
		session.execute(delete(FindingRow).where(FindingRow.task_id == row.task_id))
		session.execute(delete(SourceRow).where(SourceRow.task_id == row.task_id))
		for idx, finding in enumerate(result.findings):
			session.add(
				FindingRow(
					task_id=row.task_id,
					position=idx,
					title=finding.title,
					description=finding.description,
					relevant_url=finding.relevant_url,
					source_status=finding.source_status.value,
					evidence_excerpt=finding.evidence_excerpt,
				)
			)
		for idx, src in enumerate(result.sources):
			session.add(
				SourceRow(
					task_id=row.task_id,
					position=idx,
					title=src.title,
					url=src.url,
					domain=src.domain,
					status=src.status.value,
					evidence_excerpt=src.evidence_excerpt,
				)
			)

	def create(self, record: TaskRecord) -> TaskRecord:
		with self._lock, Session(self._engine) as session, session.begin():
			row = TaskRow(
				task_id=record.task_id,
				task=record.task,
				status=record.status.value,
				allowed_domains=list(record.allowed_domains),
				created_at=record.created_at,
				started_at=record.started_at,
				completed_at=record.completed_at,
				updated_at=record.updated_at,
				duration_ms=record.duration_ms,
				current_step=record.current_step,
				steps_completed=record.steps_completed,
				max_steps=record.max_steps,
				timeout_seconds=record.timeout_seconds,
				summary=record.result.summary if record.result is not None else None,
				error_json=record.error.model_dump(mode='json') if record.error is not None else None,
				execution_metadata_json=(
					record.execution_metadata.model_dump(mode='json') if record.execution_metadata is not None else None
				),
			)
			session.add(row)
			session.flush()
			if record.result is not None:
				self._sync_result_children(session, row, record.result)
			session.flush()
			session.refresh(row)
			return self._row_to_record(row)

	def get(self, task_id: str) -> TaskRecord | None:
		with Session(self._engine) as session:
			stmt = (
				select(TaskRow)
				.options(selectinload(TaskRow.findings), selectinload(TaskRow.sources))
				.where(TaskRow.task_id == task_id)
			)
			row = session.scalar(stmt)
			return self._row_to_record(row) if row is not None else None

	def list_tasks(
		self,
		*,
		status: TaskStatus | None = None,
		limit: int = 20,
		offset: int = 0,
	) -> tuple[list[TaskRecord], int]:
		with Session(self._engine) as session:
			count_stmt = select(func.count()).select_from(TaskRow)
			items_stmt = (
				select(TaskRow)
				.options(selectinload(TaskRow.findings), selectinload(TaskRow.sources))
				.order_by(TaskRow.created_at.desc())
				.offset(offset)
				.limit(limit)
			)
			if status is not None:
				count_stmt = count_stmt.where(TaskRow.status == status.value)
				items_stmt = items_stmt.where(TaskRow.status == status.value)
			total = int(session.scalar(count_stmt) or 0)
			rows = session.scalars(items_stmt).all()
			return [self._row_to_record(row) for row in rows], total

	def count_active(self) -> int:
		with Session(self._engine) as session:
			stmt = (
				select(func.count())
				.select_from(TaskRow)
				.where(TaskRow.status.in_((TaskStatus.QUEUED.value, TaskStatus.RUNNING.value)))
			)
			return int(session.scalar(stmt) or 0)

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
		with self._lock, Session(self._engine) as session, session.begin():
			stmt = (
				select(TaskRow)
				.options(selectinload(TaskRow.findings), selectinload(TaskRow.sources))
				.where(TaskRow.task_id == task_id)
			)
			if self._mode == 'postgres_persistent':
				stmt = stmt.with_for_update()
			row = session.scalar(stmt)
			if row is None:
				raise TaskNotFoundError(f'Task "{task_id}" was not found.')

			current_record = self._row_to_record(row)
			updated = apply_transition_to_record(
				current_record,
				new_status,
				current_step=current_step,
				steps_completed=steps_completed,
				duration_ms=duration_ms,
				result=result,
				error=error,
				execution_metadata=execution_metadata,
			)

			row.status = updated.status.value
			row.started_at = updated.started_at
			row.completed_at = updated.completed_at
			row.updated_at = updated.updated_at
			row.duration_ms = updated.duration_ms
			row.current_step = updated.current_step
			row.steps_completed = updated.steps_completed
			row.error_json = updated.error.model_dump(mode='json') if updated.error is not None else None
			row.execution_metadata_json = (
				updated.execution_metadata.model_dump(mode='json') if updated.execution_metadata is not None else None
			)
			if result is not None:
				self._sync_result_children(session, row, result)
			session.flush()
			return updated

	def update_progress(
		self,
		task_id: str,
		*,
		steps_completed: int,
		current_step: str,
	) -> TaskRecord | None:
		with self._lock, Session(self._engine) as session, session.begin():
			stmt = (
				select(TaskRow)
				.options(selectinload(TaskRow.findings), selectinload(TaskRow.sources))
				.where(TaskRow.task_id == task_id)
			)
			row = session.scalar(stmt)
			if row is None or row.status != TaskStatus.RUNNING.value:
				return None
			row.steps_completed = max(row.steps_completed, steps_completed)
			row.current_step = current_step
			row.updated_at = datetime.now(UTC)
			session.flush()
			return self._row_to_record(row)

	def recover_interrupted_tasks(self) -> tuple[int, list[str]]:
		"""Fail orphaned running tasks from a previous process and return pending queued task IDs."""
		interrupted_ids: list[str] = []
		queued_ids: list[str] = []
		with self._lock, Session(self._engine) as session, session.begin():
			running_rows = session.scalars(select(TaskRow).where(TaskRow.status == TaskStatus.RUNNING.value)).all()
			for row in running_rows:
				interrupted_ids.append(row.task_id)
			queued_rows = session.scalars(
				select(TaskRow).where(TaskRow.status == TaskStatus.QUEUED.value).order_by(TaskRow.created_at.asc())
			).all()
			for row in queued_rows:
				queued_ids.append(row.task_id)

		for task_id in interrupted_ids:
			self.transition(
				task_id,
				TaskStatus.FAILED,
				current_step='Interrupted by server restart',
				error=TaskError(
					error_code='worker_interrupted',
					message='Task execution was interrupted by a server restart before completion.',
				),
			)
		return len(interrupted_ids), queued_ids
