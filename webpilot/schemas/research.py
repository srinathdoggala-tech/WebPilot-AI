"""Structured research output schemas for WebPilot AI."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class Finding(BaseModel):
	"""A single structured research finding extracted from visited pages."""

	title: str = Field(..., description='Short title of the finding.')
	description: str = Field(..., description='Concise factual summary of the finding.')
	relevant_url: str | None = Field(
		default=None,
		description='Optional source URL supporting this finding, if visited and verified.',
	)


class Source(BaseModel):
	"""A verified web source visited during research execution."""

	title: str | None = Field(default=None, description='Page or document title, when available.')
	url: str = Field(..., description='Canonical HTTP/HTTPS URL visited during the run.')
	domain: str = Field(..., description='Normalized hostname of the source URL.')


class ExecutionMetadata(BaseModel):
	"""Execution telemetry captured from the Browser Use run."""

	duration_ms: int | None = None
	steps_completed: int = 0
	model: str | None = None
	executed_at: datetime | None = None


class ResearchResult(BaseModel):
	"""Final structured research payload returned for completed tasks."""

	summary: str
	findings: list[Finding] = Field(default_factory=list)
	sources: list[Source] = Field(default_factory=list)
	execution_metadata: ExecutionMetadata


class AgentResearchOutput(BaseModel):
	"""Schema passed to browser_use.Agent(output_model_schema=...) for structured delivery."""

	summary: str = Field(..., description='Concise synthesis answering the user research task.')
	findings: list[Finding] = Field(
		default_factory=list,
		description='Key structured findings observed on visited pages.',
	)
	sources: list[Source] = Field(
		default_factory=list,
		description='Only URLs actually visited and observed during this browser session.',
	)
