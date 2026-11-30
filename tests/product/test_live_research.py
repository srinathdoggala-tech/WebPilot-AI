"""Optional local live benchmark test (skipped unless WEBPILOT_RUN_LIVE_TEST=1 and an LLM key is set)."""

from __future__ import annotations

import os

import pytest

from evaluation.benchmark import has_live_credentials, run_live_benchmark
from evaluation.report import write_reports


@pytest.mark.skipif(
	os.environ.get('WEBPILOT_RUN_LIVE_TEST') != '1' or not has_live_credentials(),
	reason='Optional live benchmark: set WEBPILOT_RUN_LIVE_TEST=1 and an LLM API key in .env to run.',
)
async def test_live_research_benchmark_end_to_end() -> None:
	report = await run_live_benchmark()
	write_reports(report)
	assert report.execution_mode == 'live_browser'
	assert len(report.scenarios) >= 3
	assert all(sc.status == 'passed' for sc in report.scenarios), [
		(sc.scenario_id, sc.status, sc.notes) for sc in report.scenarios
	]
