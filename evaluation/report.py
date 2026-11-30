"""JSON and Markdown evaluation report generation for WebPilot AI."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from webpilot.config import redact_secrets


class ScenarioEvaluation(BaseModel):
	"""Measured outcome and provenance metrics for a single benchmark scenario."""

	scenario_id: str
	title: str
	mode: Literal['deterministic_mocked', 'live_browser']
	status: Literal['passed', 'failed', 'skipped']
	task_status: str | None = None
	allowed_domains: list[str] = Field(default_factory=list)
	duration_ms: int | None = None
	steps_completed: int | None = None
	navigations_confirmed: int | None = None
	navigation_errors: dict[str, int] = Field(default_factory=dict)
	input_tokens: int | None = None
	output_tokens: int | None = None
	cache_read_tokens: int | None = None
	model_requests: int | None = None
	cost_usd: float | None = None
	verified_findings: int | None = None
	unverified_findings_dropped: int | None = None
	sources_by_status: dict[str, int] = Field(default_factory=dict)
	unverified_sources_dropped: int | None = None
	notes: str = ''


class LifecycleCheckResult(BaseModel):
	"""Result of a single lifecycle or reliability verification check."""

	check_name: str
	status: Literal['passed', 'failed', 'skipped']
	detail: str


class EvaluationReport(BaseModel):
	"""Complete evaluation report separating measured results from unavailable metrics."""

	generated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
	execution_mode: Literal['deterministic_mocked', 'live_browser', 'live_skipped_missing_credentials']
	model: str | None = None
	browser_mode: str | None = None
	scenarios: list[ScenarioEvaluation] = Field(default_factory=list)
	lifecycle_checks: list[LifecycleCheckResult] = Field(default_factory=list)
	limitations: list[str] = Field(default_factory=list)


def _fmt_metric(value: object) -> str:
	if value is None:
		return 'unavailable'
	return str(value)


def render_markdown_report(report: EvaluationReport) -> str:
	"""Render an EvaluationReport as a clear Markdown report distinguishing measured vs unavailable metrics."""
	lines: list[str] = [
		'# WebPilot AI — Evaluation & Benchmark Report',
		'',
		f'- **Generated At (UTC)**: `{report.generated_at.isoformat()}`',
		f'- **Execution Mode**: `{report.execution_mode}`',
		f'- **Model**: `{report.model or "unavailable"}`',
		f'- **Browser Mode**: `{report.browser_mode or "unavailable"}`',
		'',
		'## Benchmark Scenarios',
		'',
		'| Scenario | Mode | Status | Duration (ms) | Navigations | Tokens (In/Out/Cache) | Cost (USD) | Verified Findings (Dropped) | Sources by Status |',
		'| --- | --- | --- | --- | --- | --- | --- | --- | --- |',
	]

	for sc in report.scenarios:
		tokens = (
			f'{sc.input_tokens}/{sc.output_tokens}/{sc.cache_read_tokens}'
			if sc.input_tokens is not None and sc.output_tokens is not None
			else 'unavailable'
		)
		findings_col = (
			f'{sc.verified_findings} ({sc.unverified_findings_dropped or 0} dropped)'
			if sc.verified_findings is not None
			else 'unavailable'
		)
		sources_col = ', '.join(f'{k}: {v}' for k, v in sorted(sc.sources_by_status.items())) or 'none'
		lines.append(
			f'| `{sc.scenario_id}` | `{sc.mode}` | **{sc.status}** | {_fmt_metric(sc.duration_ms)} | '
			f'{_fmt_metric(sc.navigations_confirmed)} | {tokens} | {_fmt_metric(sc.cost_usd)} | '
			f'{findings_col} | {sources_col} |'
		)

	lines.extend(['', '### Scenario Notes', ''])
	for sc in report.scenarios:
		lines.append(f'- **{sc.title}** (`{sc.scenario_id}`): {redact_secrets(sc.notes)}')

	if report.lifecycle_checks:
		lines.extend(['', '## Lifecycle & Reliability Checks', '', '| Check | Status | Detail |', '| --- | --- | --- |'])
		for chk in report.lifecycle_checks:
			lines.append(f'| `{chk.check_name}` | **{chk.status}** | {redact_secrets(chk.detail)} |')

	if report.limitations:
		lines.extend(['', '## Known Limitations & Unverified Boundaries', ''])
		for item in report.limitations:
			lines.append(f'- {redact_secrets(item)}')

	lines.append('')
	return '\n'.join(lines)


def write_reports(
	report: EvaluationReport,
	output_dir: Path | None = None,
) -> tuple[Path, Path]:
	"""Write JSON and Markdown evaluation reports with secret redaction."""
	target_dir = output_dir or (Path(__file__).resolve().parent / 'reports')
	target_dir.mkdir(parents=True, exist_ok=True)

	json_path = target_dir / 'latest_benchmark.json'
	md_path = target_dir / 'latest_benchmark.md'

	json_payload = redact_secrets(json.dumps(report.model_dump(mode='json'), indent=2))
	md_payload = render_markdown_report(report)

	json_path.write_text(json_payload + '\n', encoding='utf-8')
	md_path.write_text(md_payload, encoding='utf-8')
	return json_path, md_path
