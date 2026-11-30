"""Mocked unit tests for BrowserUseExecutor, LLM/Browser configuration, and result/source parsing."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import pytest
from pydantic_ai.messages import ModelMessage, ModelRequest, ModelResponse, TextPart, ToolCallPart, ToolReturnPart

from browser_use.agent.views import AgentHistoryList
from browser_use.exceptions import BrowserConfigError, MissingAPIKeyError
from webpilot.config import Settings
from webpilot.schemas.research import AgentResearchOutput, Finding, Source
from webpilot.services.agent_executor import (
	AgentExecutionConfigError,
	BrowserUseExecutor,
	build_browser,
	build_llm,
)
from webpilot.services.result_parser import parse_agent_history


def _clear_provider_keys(monkeypatch: pytest.MonkeyPatch) -> None:
	for key in (
		'OPENAI_API_KEY',
		'ANTHROPIC_API_KEY',
		'GOOGLE_API_KEY',
		'GEMINI_API_KEY',
		'BROWSER_USE_API_KEY',
	):
		monkeypatch.delenv(key, raising=False)


def test_build_llm_requires_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
	_clear_provider_keys(monkeypatch)
	settings = Settings(llm_provider='auto', llm_model='')
	with pytest.raises(AgentExecutionConfigError, match='No LLM provider API key'):
		build_llm(settings)


def test_build_llm_auto_selects_openai_without_leaking_key(monkeypatch: pytest.MonkeyPatch) -> None:
	_clear_provider_keys(monkeypatch)
	secret_key = 'sk-test-secret-do-not-expose'
	monkeypatch.setenv('OPENAI_API_KEY', secret_key)
	llm, label = build_llm(Settings(llm_provider='auto', llm_model='gpt-4o-mini'))
	assert label == 'openai:gpt-4o-mini'
	assert secret_key not in label
	assert getattr(llm, 'model', None) == 'gpt-4o-mini'


def test_build_browser_passes_domain_allowlist_and_blocks_ips() -> None:
	settings = Settings(browser_mode='chromium', browser_headless=True)
	browser = build_browser(settings, ('github.com', 'docs.python.org'))
	assert browser.kind == 'chromium'
	assert browser.headless is True
	assert browser.domains.allowed == ('github.com', 'docs.python.org')
	assert browser.domains.block_ips is True


def test_build_browser_fails_closed_on_empty_allowlist() -> None:
	with pytest.raises(AgentExecutionConfigError, match='allowed_domains'):
		build_browser(Settings(), ())


def test_parse_agent_history_verifies_sources_and_filters_unvisited_or_disallowed() -> None:
	messages: list[ModelMessage] = [
		ModelResponse(
			parts=[
				ToolCallPart('python', {'code': "new_tab('https://docs.python.org/3/library/asyncio.html')"}),
			]
		),
		ModelRequest(
			parts=[
				ToolReturnPart('python', content='URL: https://docs.python.org/3/library/asyncio.html'),
			]
		),
		ModelResponse(
			parts=[
				TextPart('Visited asyncio docs and checked disallowed https://evil.example.org/steal'),
			]
		),
	]
	structured = AgentResearchOutput(
		summary='Asyncio provides async/await primitives in Python.',
		findings=[
			Finding(
				title='Asyncio documentation',
				description='Covers event loops and tasks.',
				relevant_url='https://docs.python.org/3/library/asyncio.html',
			),
			Finding(
				title='Unverified claim',
				description='Should drop fabricated URL.',
				relevant_url='https://github.com/non-visited-invented',
			),
			Finding(
				title='Disallowed domain',
				description='Should drop disallowed domain URL.',
				relevant_url='https://evil.example.org/steal',
			),
		],
		sources=[
			Source(title='Python Asyncio Docs', url='https://docs.python.org/3/library/asyncio.html', domain='docs.python.org'),
			Source(title='Fabricated Source', url='https://github.com/not-visited', domain='github.com'),
			Source(title='Disallowed Source', url='https://evil.example.org/steal', domain='evil.example.org'),
		],
	)
	history = AgentHistoryList(
		status='completed',
		text='done',
		output=structured,
		steps=2,
		duration_s=1.25,
		usage={'input': 100, 'output': 50, 'cache_read': 0, 'cache_write': 0, 'requests': 2},
		cost_usd=0.001,
		partial=None,
		error=None,
		messages=messages,
		success=True,
		output_schema=AgentResearchOutput,
	)

	parsed = parse_agent_history(
		history,
		allowed_domains=('docs.python.org', 'github.com'),
		model_name='openai:gpt-4o-mini',
	)
	assert parsed.summary == 'Asyncio provides async/await primitives in Python.'
	assert [s.url for s in parsed.sources] == ['https://docs.python.org/3/library/asyncio.html']
	assert parsed.sources[0].title == 'Python Asyncio Docs'
	assert parsed.sources[0].domain == 'docs.python.org'
	assert parsed.findings[0].relevant_url == 'https://docs.python.org/3/library/asyncio.html'
	assert parsed.findings[1].relevant_url is None
	assert parsed.findings[2].relevant_url is None
	assert parsed.execution_metadata.duration_ms == 1250
	assert parsed.execution_metadata.steps_completed == 2
	assert parsed.execution_metadata.model == 'openai:gpt-4o-mini'


def test_parse_agent_history_plain_text_fallback_extracts_visited_sources() -> None:
	messages: list[ModelMessage] = [
		ModelRequest(
			parts=[
				ToolReturnPart('python', content='Visited https://github.com/browser-use/browser-use successfully.'),
			]
		)
	]
	history = AgentHistoryList(
		status='completed',
		text='Browser Use is an open-source browser agent.',
		output='Browser Use is an open-source browser agent.',
		steps=1,
		duration_s=0.5,
		usage={'input': 10, 'output': 10, 'cache_read': 0, 'cache_write': 0, 'requests': 1},
		cost_usd=0.0,
		partial=None,
		error=None,
		messages=messages,
		success=True,
		output_schema=str,
	)
	parsed = parse_agent_history(history, allowed_domains=('github.com',), model_name='openai:gpt-4o-mini')
	assert parsed.summary == 'Browser Use is an open-source browser agent.'
	assert parsed.findings == []
	assert [s.url for s in parsed.sources] == ['https://github.com/browser-use/browser-use']


async def test_browser_use_executor_runs_agent_tracks_steps_and_closes_resources(
	monkeypatch: pytest.MonkeyPatch,
) -> None:
	_clear_provider_keys(monkeypatch)
	monkeypatch.setenv('OPENAI_API_KEY', 'sk-test-key-1234567890')

	captured: dict[str, Any] = {}
	progress_updates: list[tuple[int, str]] = []

	class FakeAgent:
		def __init__(self) -> None:
			self.closed = False

		async def run(self, max_steps: int = 100, timeout: float = 1700) -> AgentHistoryList:
			captured['max_steps'] = max_steps
			captured['timeout'] = timeout
			logging.getLogger('browser_use.agent.loop').info('step 1: new_tab("https://github.com/trending")')
			output = AgentResearchOutput(
				summary='Trending repositories inspected.',
				findings=[
					Finding(title='Trending', description='Reviewed trending repos.', relevant_url='https://github.com/trending')
				],
				sources=[Source(title='GitHub Trending', url='https://github.com/trending', domain='github.com')],
			)
			return AgentHistoryList(
				status='completed',
				text='ok',
				output=output,
				steps=1,
				duration_s=0.8,
				usage={'input': 20, 'output': 20, 'cache_read': 0, 'cache_write': 0, 'requests': 1},
				cost_usd=0.0005,
				partial=None,
				error=None,
				messages=[
					ModelRequest(parts=[ToolReturnPart('python', content='URL: https://github.com/trending')]),
				],
				success=True,
				output_schema=AgentResearchOutput,
			)

		async def close(self) -> None:
			self.closed = True

	fake_agent = FakeAgent()

	def fake_create_agent(*, task: str, llm: Any, browser: Any, allowed_domains: tuple[str, ...]) -> Any:
		captured['task'] = task
		captured['browser'] = browser
		captured['allowed_domains'] = allowed_domains
		return fake_agent

	executor = BrowserUseExecutor(Settings(browser_mode='chromium', browser_headless=True, llm_model='gpt-4o-mini'))
	monkeypatch.setattr(executor, 'create_agent', fake_create_agent)

	outcome = await executor.execute(
		task_id='task-1',
		task='Summarize trending Python repos.',
		allowed_domains=('github.com',),
		max_steps=5,
		timeout_seconds=30.0,
		on_progress=lambda step, msg: progress_updates.append((step, msg)),
	)

	assert outcome.status == 'completed'
	assert outcome.result is not None
	assert outcome.result.summary == 'Trending repositories inspected.'
	assert [s.url for s in outcome.result.sources] == ['https://github.com/trending']
	assert captured['max_steps'] == 5
	assert captured['timeout'] == 30.0
	assert captured['browser'].domains.allowed == ('github.com',)
	assert fake_agent.closed is True
	assert any(step == 1 and 'Step 1:' in msg for step, msg in progress_updates)


@pytest.mark.parametrize(
	('exc', 'expected_code'),
	[
		(TimeoutError(), 'execution_timeout'),
		(MissingAPIKeyError('Missing OPENAI_API_KEY=sk-secret1234567890'), 'configuration_error'),
		(BrowserConfigError('Chrome executable not found'), 'browser_config_error'),
		(RuntimeError('Internal CDP crash'), 'execution_error'),
	],
)
async def test_browser_use_executor_sanitizes_errors_and_always_closes(
	monkeypatch: pytest.MonkeyPatch,
	exc: Exception,
	expected_code: str,
) -> None:
	_clear_provider_keys(monkeypatch)
	monkeypatch.setenv('OPENAI_API_KEY', 'sk-test-key-1234567890')

	class FailingAgent:
		def __init__(self) -> None:
			self.closed = False

		async def run(self, max_steps: int = 100, timeout: float = 1700) -> AgentHistoryList:
			raise exc

		async def close(self) -> None:
			self.closed = True

	failing_agent = FailingAgent()
	executor = BrowserUseExecutor(Settings(browser_mode='chromium'))
	monkeypatch.setattr(executor, 'create_agent', lambda **kwargs: failing_agent)

	outcome = await executor.execute(
		task_id='task-err',
		task='Research something.',
		allowed_domains=('github.com',),
		max_steps=3,
		timeout_seconds=15.0,
	)

	assert outcome.status == 'failed'
	assert outcome.error_code == expected_code
	assert outcome.error_message is not None
	assert 'sk-secret1234567890' not in outcome.error_message
	assert 'Traceback' not in outcome.error_message
	assert failing_agent.closed is True


async def test_browser_use_executor_closes_on_cancellation(monkeypatch: pytest.MonkeyPatch) -> None:
	_clear_provider_keys(monkeypatch)
	monkeypatch.setenv('OPENAI_API_KEY', 'sk-test-key-1234567890')

	started = asyncio.Event()

	class SlowAgent:
		def __init__(self) -> None:
			self.closed = False

		async def run(self, max_steps: int = 100, timeout: float = 1700) -> AgentHistoryList:
			started.set()
			await asyncio.sleep(30)
			raise AssertionError('Should have been cancelled')

		async def close(self) -> None:
			self.closed = True

	slow_agent = SlowAgent()
	executor = BrowserUseExecutor(Settings(browser_mode='chromium'))
	monkeypatch.setattr(executor, 'create_agent', lambda **kwargs: slow_agent)

	run_task = asyncio.create_task(
		executor.execute(
			task_id='task-cancel',
			task='Research something.',
			allowed_domains=('github.com',),
			max_steps=3,
			timeout_seconds=30.0,
		)
	)
	await started.wait()
	run_task.cancel()
	with pytest.raises(asyncio.CancelledError):
		await run_task
	assert slow_agent.closed is True
