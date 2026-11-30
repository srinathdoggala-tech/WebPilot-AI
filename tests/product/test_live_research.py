"""Optional local live research test (skipped unless WEBPILOT_RUN_LIVE_TEST=1 and an LLM key is set)."""

from __future__ import annotations

import os

import pytest

from webpilot.config import Settings
from webpilot.schemas.tasks import TaskCreateRequest
from webpilot.services.agent_executor import BrowserUseExecutor
from webpilot.services.research import InMemoryTaskStore, ResearchTaskService
from webpilot.services.worker import ResearchTaskWorker


def _has_any_llm_key() -> bool:
	return any(
		bool(os.environ.get(name, '').strip())
		for name in ('OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'GOOGLE_API_KEY', 'GEMINI_API_KEY', 'BROWSER_USE_API_KEY')
	)


@pytest.mark.skipif(
	os.environ.get('WEBPILOT_RUN_LIVE_TEST') != '1' or not _has_any_llm_key(),
	reason='Optional live test: set WEBPILOT_RUN_LIVE_TEST=1 and an LLM API key to run.',
)
async def test_live_research_task_end_to_end() -> None:
	settings = Settings(
		environment='live_test',
		browser_mode='chromium',
		browser_headless=True,
		default_max_steps=10,
		default_timeout_seconds=120.0,
		enable_worker=True,
	)
	store = InMemoryTaskStore()
	executor = BrowserUseExecutor(settings)
	worker = ResearchTaskWorker(store=store, executor=executor, settings=settings)
	service = ResearchTaskService(store=store, settings=settings, submitter=worker)

	submitted = service.create_task(
		TaskCreateRequest(
			task=(
				'Research the latest developments in open-source AI agent frameworks. '
				'Identify five relevant frameworks, explain their primary use cases, '
				'and provide links to the official sources.'
			),
			allowed_domains=['github.com', 'ai.pydantic.dev', 'docs.python.org', 'pypi.org'],
			max_steps=10,
			timeout_seconds=120.0,
		)
	)

	final = await worker.wait_for_task(submitted.task_id, timeout=150.0)
	assert final is not None
	assert final.status == 'completed', f'Expected completed, got {final.status}: {final.error}'
	assert final.result is not None
	assert final.result.summary
	assert len(final.result.sources) >= 1
