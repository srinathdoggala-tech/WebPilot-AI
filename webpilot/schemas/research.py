"""Structured research output and source-provenance schemas for WebPilot AI."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class SourceStatus(StrEnum):
	"""Verification stage of a research source URL."""

	VISITED = 'visited'
	CONTENT_EXTRACTED = 'content_extracted'
	VERIFIED = 'verified'


class NavigationEvent(BaseModel):
	"""Confirmed browser navigation observed from Browser Use runtime/tool execution."""

	url: str
	domain: str
	confirmed: bool = True
	content_extracted: bool = False
	evidence_excerpt: str | None = None
	source_channel: Literal['browser_stats', 'tool_output'] = 'browser_stats'


class CandidateFinding(BaseModel):
	"""Raw finding emitted by the LLM before server-side provenance verification."""

	title: str = Field(..., description='Short title of the finding.')
	description: str = Field(..., description='Concise factual summary of the finding.')
	relevant_url: str | None = Field(
		default=None,
		description='Visited source URL supporting this finding.',
	)
	evidence_excerpt: str | None = Field(
		default=None,
		description='Optional short excerpt observed on the visited page.',
	)


class CandidateSource(BaseModel):
	"""Raw source emitted by the LLM before server-side navigation verification."""

	title: str | None = Field(default=None, description='Page or document title, when available.')
	url: str = Field(..., description='HTTP/HTTPS URL allegedly visited during the run.')
	domain: str = Field(default='', description='Hostname of the source URL.')


class Finding(BaseModel):
	"""Evidence-backed research finding tied to a confirmed visited source URL."""

	title: str = Field(..., description='Short title of the finding.')
	description: str = Field(..., description='Concise factual summary of the finding.')
	relevant_url: str = Field(..., description='Verified source URL supporting this finding.')
	source_status: SourceStatus = Field(..., description='Provenance status of the backing source.')
	evidence_excerpt: str | None = Field(
		default=None,
		description='Short excerpt from tool output or finding evidence, when available.',
	)


class Source(BaseModel):
	"""Web source backed by confirmed browser navigation evidence."""

	title: str | None = Field(default=None, description='Page or document title, when available.')
	url: str = Field(..., description='Canonical HTTP/HTTPS URL confirmed as visited.')
	domain: str = Field(..., description='Normalized hostname of the source URL.')
	status: SourceStatus = Field(..., description='Provenance stage: visited, content_extracted, or verified.')
	evidence_excerpt: str | None = Field(
		default=None,
		description='Short excerpt observed from extracted page content, when available.',
	)


class ExecutionMetadata(BaseModel):
	"""Execution telemetry, token usage, cost, and provenance metrics."""

	duration_ms: int | None = None
	steps_completed: int = 0
	model: str | None = None
	executed_at: datetime | None = None
	input_tokens: int = 0
	output_tokens: int = 0
	cache_read_tokens: int = 0
	model_requests: int = 0
	cost_usd: float | None = None
	navigations_confirmed: int = 0
	navigation_errors: dict[str, int] = Field(default_factory=dict)
	unverified_findings_dropped: int = 0
	unverified_sources_dropped: int = 0


class ResearchResult(BaseModel):
	"""Final structured research payload returned for completed tasks."""

	summary: str
	findings: list[Finding] = Field(default_factory=list)
	sources: list[Source] = Field(default_factory=list)
	execution_metadata: ExecutionMetadata


class AgentResearchOutput(BaseModel):
	"""Schema passed to browser_use.Agent(output_model_schema=...) for structured delivery."""

	summary: str = Field(..., description='Concise synthesis answering the user research task.')
	findings: list[CandidateFinding] = Field(
		default_factory=list,
		description='Key structured findings observed on visited pages. Each must cite a visited relevant_url.',
	)
	sources: list[CandidateSource] = Field(
		default_factory=list,
		description='Only URLs actually visited and observed during this browser session.',
	)
