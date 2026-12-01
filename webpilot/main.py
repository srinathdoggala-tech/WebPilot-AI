"""FastAPI application entrypoint for WebPilot AI."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from webpilot.api.routes import router
from webpilot.config import Settings, configure_logging, get_settings
from webpilot.schemas.tasks import ErrorResponse
from webpilot.services.agent_executor import AgentExecutor, BrowserUseExecutor
from webpilot.services.research import (
	InMemoryTaskStore,
	InvalidTaskTransitionError,
	ResearchTaskService,
	SafetyPolicyError,
	TaskNotFoundError,
	TaskQueueCapacityError,
	TaskStore,
	TaskValidationError,
)
from webpilot.services.storage import SqlAlchemyTaskStore
from webpilot.services.worker import ResearchTaskWorker


def create_app(
	settings: Settings | None = None,
	task_store: TaskStore | None = None,
	executor: AgentExecutor | None = None,
) -> FastAPI:
	"""Create and configure a WebPilot AI FastAPI application instance."""
	resolved_settings = settings or get_settings()
	logger = configure_logging(resolved_settings.log_level)
	if task_store is not None:
		resolved_store: TaskStore = task_store
	elif resolved_settings.database_url:
		resolved_store = SqlAlchemyTaskStore(resolved_settings.database_url)
	else:
		resolved_store = InMemoryTaskStore()
	resolved_executor = executor or BrowserUseExecutor(resolved_settings)
	worker = ResearchTaskWorker(
		store=resolved_store,
		executor=resolved_executor,
		settings=resolved_settings,
	)
	research_service = ResearchTaskService(
		store=resolved_store,
		settings=resolved_settings,
		submitter=worker,
	)

	@asynccontextmanager
	async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
		if isinstance(resolved_store, SqlAlchemyTaskStore):
			interrupted_count, queued_ids = resolved_store.recover_interrupted_tasks()
			if interrupted_count:
				logger.warning('Marked %d interrupted running task(s) as failed on startup', interrupted_count)
			if resolved_settings.enable_worker:
				for queued_id in queued_ids:
					worker.submit(queued_id)
		try:
			yield
		finally:
			await worker.shutdown()
			if isinstance(resolved_store, SqlAlchemyTaskStore):
				resolved_store.dispose()

	app = FastAPI(
		title=resolved_settings.app_name,
		version=resolved_settings.app_version,
		description='Autonomous browser research and workflow automation control plane (Milestone 3).',
		lifespan=lifespan,
	)
	if resolved_settings.cors_origins:
		app.add_middleware(
			CORSMiddleware,
			allow_origins=list(resolved_settings.cors_origins),
			allow_credentials=True,
			allow_methods=['*'],
			allow_headers=['*'],
		)
	app.state.settings = resolved_settings
	app.state.task_store = resolved_store
	app.state.executor = resolved_executor
	app.state.worker = worker
	app.state.research_service = research_service

	@app.exception_handler(TaskValidationError)
	async def handle_validation_error(_request: Request, exc: TaskValidationError) -> JSONResponse:
		payload = ErrorResponse(detail=str(exc), error_code='validation_error')
		return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, content=payload.model_dump())

	@app.exception_handler(SafetyPolicyError)
	async def handle_safety_policy_error(_request: Request, exc: SafetyPolicyError) -> JSONResponse:
		logger.warning('Task rejected by safety policy: %s', exc)
		payload = ErrorResponse(detail=str(exc), error_code='safety_policy_violation')
		return JSONResponse(status_code=status.HTTP_400_BAD_REQUEST, content=payload.model_dump())

	@app.exception_handler(TaskNotFoundError)
	async def handle_not_found_error(_request: Request, exc: TaskNotFoundError) -> JSONResponse:
		payload = ErrorResponse(detail=str(exc), error_code='task_not_found')
		return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content=payload.model_dump())

	@app.exception_handler(InvalidTaskTransitionError)
	async def handle_invalid_transition_error(_request: Request, exc: InvalidTaskTransitionError) -> JSONResponse:
		payload = ErrorResponse(detail=str(exc), error_code='invalid_task_transition')
		return JSONResponse(status_code=status.HTTP_409_CONFLICT, content=payload.model_dump())

	@app.exception_handler(TaskQueueCapacityError)
	async def handle_queue_capacity_error(_request: Request, exc: TaskQueueCapacityError) -> JSONResponse:
		payload = ErrorResponse(detail=str(exc), error_code='queue_capacity_exceeded')
		return JSONResponse(status_code=status.HTTP_429_TOO_MANY_REQUESTS, content=payload.model_dump())

	@app.exception_handler(Exception)
	async def handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
		logger.error('Unhandled error in WebPilot API: %s', type(exc).__name__)
		payload = ErrorResponse(detail='Internal server error.', error_code='internal_error')
		return JSONResponse(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, content=payload.model_dump())

	app.include_router(router)
	logger.info(
		'Initialized %s v%s (env=%s worker=%s browser_mode=%s)',
		resolved_settings.app_name,
		resolved_settings.app_version,
		resolved_settings.environment,
		resolved_settings.enable_worker,
		resolved_settings.browser_mode,
	)
	return app


app = create_app()
