"""Automated tests for M2.2 benchmark harness, evaluation reports, and lifecycle completeness."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from evaluation.benchmark import run_deterministic_benchmark, run_live_benchmark
from evaluation.fixtures import ControlledBenchmarkSite
from evaluation.report import EvaluationReport, ScenarioEvaluation, write_reports
from webpilot.schemas.research import NavigationEvent
from webpilot.services.result_parser import normalize_allowed_url


async def test_deterministic_benchmark_passes_all_scenarios_and_lifecycle_checks(tmp_path: Path) -> None:
	report = await run_deterministic_benchmark()
	assert report.execution_mode == 'deterministic_mocked'
	assert len(report.scenarios) == 3
	assert all(sc.status == 'passed' for sc in report.scenarios), [
		(sc.scenario_id, sc.status, sc.notes) for sc in report.scenarios
	]

	adversarial = next(sc for sc in report.scenarios if sc.scenario_id == 'adversarial_prompt_injection')
	assert (adversarial.unverified_findings_dropped or 0) >= 1
	assert (adversarial.unverified_sources_dropped or 0) >= 2

	assert len(report.lifecycle_checks) == 3
	assert all(chk.status == 'passed' for chk in report.lifecycle_checks), report.lifecycle_checks

	json_path, md_path = write_reports(report, output_dir=tmp_path)
	assert json_path.exists()
	assert md_path.exists()

	loaded = json.loads(json_path.read_text(encoding='utf-8'))
	assert loaded['execution_mode'] == 'deterministic_mocked'
	md_text = md_path.read_text(encoding='utf-8')
	assert 'WebPilot AI — Evaluation & Benchmark Report' in md_text
	assert 'unavailable' in md_text  # cost_usd is null/unavailable in deterministic runs


async def test_live_benchmark_skips_honestly_without_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
	monkeypatch.delenv('WEBPILOT_RUN_LIVE_TEST', raising=False)
	for key in ('OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'GOOGLE_API_KEY', 'GEMINI_API_KEY', 'BROWSER_USE_API_KEY'):
		monkeypatch.delenv(key, raising=False)

	report = await run_live_benchmark()
	assert report.execution_mode == 'live_skipped_missing_credentials'
	assert len(report.scenarios) == 3
	assert all(sc.status == 'skipped' for sc in report.scenarios)
	assert all(sc.duration_ms is None and sc.cost_usd is None for sc in report.scenarios)


def test_report_redacts_secrets_and_marks_unavailable_metrics(tmp_path: Path) -> None:
	report = EvaluationReport(
		execution_mode='live_skipped_missing_credentials',
		scenarios=[
			ScenarioEvaluation(
				scenario_id='sample',
				title='Sample',
				mode='live_browser',
				status='skipped',
				notes='Avoid leaking sk-secretkey1234567890abcdef in report output.',
			)
		],
	)
	json_path, md_path = write_reports(report, output_dir=tmp_path)
	assert 'sk-secretkey1234567890abcdef' not in json_path.read_text(encoding='utf-8')
	md_text = md_path.read_text(encoding='utf-8')
	assert 'sk-secretkey1234567890abcdef' not in md_text
	assert '[REDACTED]' in md_text
	assert 'unavailable' in md_text


def test_controlled_benchmark_site_blocks_production_ip_unless_explicitly_enabled() -> None:
	with ControlledBenchmarkSite() as site:
		# Production default (allow_local_test_hosts=False) MUST reject 127.0.0.1
		assert normalize_allowed_url(f'{site.base_url}/adversarial.html', (site.host_with_port,)) is None
		# Explicit local benchmark harness flag permits ONLY that local host:port
		allowed = normalize_allowed_url(
			f'{site.base_url}/adversarial.html',
			(site.host_with_port,),
			allow_local_test_hosts=True,
		)
		assert allowed == (f'{site.base_url}/adversarial.html', '127.0.0.1')
		# Mismatched port is still rejected
		wrong_port = normalize_allowed_url(
			'http://127.0.0.1:9999/adversarial.html',
			(site.host_with_port,),
			allow_local_test_hosts=True,
		)
		assert wrong_port is None
		assert NavigationEvent(url=f'{site.base_url}/', domain='127.0.0.1').confirmed is True
