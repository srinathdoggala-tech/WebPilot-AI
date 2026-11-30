"""Pydantic request and response schemas for WebPilot AI."""

from webpilot.schemas.research import (
	AgentResearchOutput,
	CandidateFinding,
	CandidateSource,
	ExecutionMetadata,
	Finding,
	NavigationEvent,
	ResearchResult,
	Source,
	SourceStatus,
)
from webpilot.schemas.tasks import (
	ErrorResponse,
	HealthResponse,
	TaskCreateRequest,
	TaskError,
	TaskListResponse,
	TaskResponse,
	TaskStatus,
)

__all__ = [
	'AgentResearchOutput',
	'CandidateFinding',
	'CandidateSource',
	'ErrorResponse',
	'ExecutionMetadata',
	'Finding',
	'HealthResponse',
	'NavigationEvent',
	'ResearchResult',
	'Source',
	'SourceStatus',
	'TaskCreateRequest',
	'TaskError',
	'TaskListResponse',
	'TaskResponse',
	'TaskStatus',
]
