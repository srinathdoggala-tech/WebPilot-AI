"""Pydantic request and response schemas for WebPilot AI."""

from webpilot.schemas.research import (
	AgentResearchOutput,
	ExecutionMetadata,
	Finding,
	ResearchResult,
	Source,
)
from webpilot.schemas.tasks import (
	ErrorResponse,
	HealthResponse,
	TaskCreateRequest,
	TaskError,
	TaskResponse,
	TaskStatus,
)

__all__ = [
	'AgentResearchOutput',
	'ErrorResponse',
	'ExecutionMetadata',
	'Finding',
	'HealthResponse',
	'ResearchResult',
	'Source',
	'TaskCreateRequest',
	'TaskError',
	'TaskResponse',
	'TaskStatus',
]
