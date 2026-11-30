"""FastAPI routes for health checks and read-only research task lifecycle."""

from __future__ import annotations

import re
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import PlainTextResponse

from webpilot.config import Settings
from webpilot.schemas.tasks import (
	ErrorResponse,
	HealthResponse,
	TaskCreateRequest,
	TaskListResponse,
	TaskResponse,
	TaskStatus,
)
from webpilot.services.research import ResearchTaskService
from webpilot.services.worker import ResearchTaskWorker

router = APIRouter()

_SAFE_FILENAME_RE = re.compile(r'[^A-Za-z0-9_-]')


def get_app_settings(request: Request) -> Settings:
	"""Retrieve application settings from FastAPI app state."""
	return request.app.state.settings


def get_research_service(request: Request) -> ResearchTaskService:
	"""Retrieve the research task service from FastAPI app state."""
	return request.app.state.research_service


def get_research_worker(request: Request) -> ResearchTaskWorker:
	"""Retrieve the background research worker from FastAPI app state."""
	return request.app.state.worker


@router.get(
	'/health',
	response_model=HealthResponse,
	tags=['system'],
	summary='Check WebPilot AI service health',
)
def health_check(settings: Annotated[Settings, Depends(get_app_settings)]) -> HealthResponse:
	"""Return service health metadata without exposing secrets or environment credentials."""
	return HealthResponse(
		status='ok',
		service=settings.app_name,
		version=settings.app_version,
		environment=settings.environment,
		execution_mode='read_only_background' if settings.enable_worker else 'read_only_queued',
		worker_enabled=settings.enable_worker,
		max_concurrent_tasks=settings.max_concurrent_tasks,
	)


@router.post(
	'/api/tasks',
	response_model=TaskResponse,
	status_code=status.HTTP_201_CREATED,
	tags=['tasks'],
	summary='Submit a read-only research task',
	responses={
		400: {'model': ErrorResponse, 'description': 'Rejected by read-only safety policy'},
		422: {'model': ErrorResponse, 'description': 'Validation error'},
		429: {'model': ErrorResponse, 'description': 'Queue capacity exceeded'},
	},
)
async def create_task(
	payload: TaskCreateRequest,
	service: Annotated[ResearchTaskService, Depends(get_research_service)],
) -> TaskResponse:
	"""Validate a research prompt and domain allowlist, queue the task, and start background execution."""
	return service.create_task(payload)


@router.get(
	'/api/tasks',
	response_model=TaskListResponse,
	tags=['tasks'],
	summary='List research tasks with optional status filtering',
)
async def list_tasks(
	service: Annotated[ResearchTaskService, Depends(get_research_service)],
	status_filter: Annotated[TaskStatus | None, Query(alias='status')] = None,
	limit: Annotated[int, Query(ge=1, le=100)] = 20,
	offset: Annotated[int, Query(ge=0)] = 0,
) -> TaskListResponse:
	"""List research tasks sorted newest-first."""
	return service.list_tasks(status=status_filter, limit=limit, offset=offset)


@router.get(
	'/api/tasks/{task_id}',
	response_model=TaskResponse,
	tags=['tasks'],
	summary='Retrieve a research task by ID',
	responses={
		404: {'model': ErrorResponse, 'description': 'Task not found'},
	},
)
async def get_task(
	task_id: str,
	service: Annotated[ResearchTaskService, Depends(get_research_service)],
) -> TaskResponse:
	"""Look up live execution status, progress, results, or sanitized errors for a task."""
	return service.get_task(task_id)


@router.get(
	'/api/tasks/{task_id}/export',
	tags=['tasks'],
	summary='Export a research task report as Markdown',
	responses={
		404: {'model': ErrorResponse, 'description': 'Task not found'},
	},
)
async def export_task_markdown(
	task_id: str,
	service: Annotated[ResearchTaskService, Depends(get_research_service)],
) -> PlainTextResponse:
	"""Render a task and its verified research results as a downloadable Markdown document."""
	markdown = service.export_task_markdown(task_id)
	safe_id = _SAFE_FILENAME_RE.sub('', task_id)[:64] or 'task'
	return PlainTextResponse(
		content=markdown,
		media_type='text/markdown; charset=utf-8',
		headers={'Content-Disposition': f'attachment; filename="webpilot-{safe_id}.md"'},
	)


@router.post(
	'/api/tasks/{task_id}/cancel',
	response_model=TaskResponse,
	tags=['tasks'],
	summary='Cancel a queued or running research task',
	responses={
		404: {'model': ErrorResponse, 'description': 'Task not found'},
		409: {'model': ErrorResponse, 'description': 'Task is already in a terminal state'},
	},
)
async def cancel_task(
	task_id: str,
	worker: Annotated[ResearchTaskWorker, Depends(get_research_worker)],
) -> TaskResponse:
	"""Safely cancel a queued or running research task."""
	return await worker.cancel(task_id)
