"""Automated tests for WebPilot AI Milestone 1 API and safety policy."""

from __future__ import annotations

import logging

import pytest
from fastapi.testclient import TestClient

from webpilot.config import DEFAULT_SAFE_DOMAINS, SecretRedactingFilter, Settings
from webpilot.main import create_app


@pytest.fixture
def client() -> TestClient:
	"""Create an isolated FastAPI TestClient per test with fresh in-memory task storage."""
	app = create_app(
		settings=Settings(
			environment='test',
			log_level='WARNING',
			max_task_length=200,
			max_allowed_domains=5,
			enable_worker=False,
		)
	)
	return TestClient(app)


def test_health_endpoint(client: TestClient) -> None:
	response = client.get('/health')
	assert response.status_code == 200
	body = response.json()
	assert body == {
		'status': 'ok',
		'service': 'WebPilot AI',
		'version': '0.1.0',
		'environment': 'test',
		'execution_mode': 'read_only_queued',
		'worker_enabled': False,
		'max_concurrent_tasks': 2,
	}


def test_create_task_uses_default_safe_domains(client: TestClient) -> None:
	response = client.post(
		'/api/tasks',
		json={'task': '  Find the latest AI Engineer internships in India.  '},
	)
	assert response.status_code == 201
	body = response.json()
	assert body['task_id']
	assert body['task'] == 'Find the latest AI Engineer internships in India.'
	assert body['status'] == 'queued'
	assert body['allowed_domains'] == list(DEFAULT_SAFE_DOMAINS)
	assert body['policy_mode'] == 'read_only'
	assert body['persistence_mode'] == 'in_memory_temporary'
	assert body['created_at']


def test_create_task_normalizes_and_deduplicates_custom_domains(client: TestClient) -> None:
	response = client.post(
		'/api/tasks',
		json={
			'task': 'Summarize recent FastAPI release notes.',
			'allowed_domains': ['GitHub.COM', 'docs.python.org', 'github.com'],
		},
	)
	assert response.status_code == 201
	assert response.json()['allowed_domains'] == ['github.com', 'docs.python.org']


@pytest.mark.parametrize('bad_task', ['', '   ', '\n\t  '])
def test_empty_task_rejected(client: TestClient, bad_task: str) -> None:
	response = client.post('/api/tasks', json={'task': bad_task})
	assert response.status_code == 422
	assert response.json()['error_code'] == 'validation_error'


def test_oversized_task_rejected(client: TestClient) -> None:
	oversized = 'a' * 201
	response = client.post('/api/tasks', json={'task': oversized})
	assert response.status_code == 422
	body = response.json()
	assert body['error_code'] == 'validation_error'
	assert 'maximum length' in body['detail']


@pytest.mark.parametrize(
	'bad_domains',
	[
		[],
		[''],
		['https://github.com'],
		['github.com/browser-use'],
		['github.com:443'],
		['*.github.com'],
		['localhost'],
		['127.0.0.1'],
		['metadata.google.internal'],
		['intranet.local'],
		['singlelabel'],
		['bad domain.com'],
		['a.com', 'b.com', 'c.com', 'd.com', 'e.com', 'f.com'],
	],
)
def test_invalid_domains_rejected(client: TestClient, bad_domains: list[str]) -> None:
	response = client.post(
		'/api/tasks',
		json={'task': 'Compare open source AI frameworks.', 'allowed_domains': bad_domains},
	)
	assert response.status_code == 422
	assert response.json()['error_code'] == 'validation_error'


def test_get_task_returns_created_task(client: TestClient) -> None:
	created = client.post(
		'/api/tasks',
		json={'task': 'Find open-source browser automation benchmarks.'},
	)
	assert created.status_code == 201
	task_id = created.json()['task_id']

	fetched = client.get(f'/api/tasks/{task_id}')
	assert fetched.status_code == 200
	assert fetched.json() == created.json()


def test_unknown_task_id_returns_404(client: TestClient) -> None:
	response = client.get('/api/tasks/non-existent-task-id')
	assert response.status_code == 404
	assert response.json()['error_code'] == 'task_not_found'


@pytest.mark.parametrize(
	'unsafe_task',
	[
		'Buy a mechanical keyboard on amazon.com',
		'Place an order for a monitor and checkout',
		'Send an email to recruiter@example.com with my resume',
		'Post a comment on the GitHub issue',
		'Sign up for an account on example.com',
		'Change my password on github.com',
		'Submit the job application form on example.com',
		'Apply for the AI Engineer internship on example.com',
		'Book a flight from Bengaluru to Delhi',
	],
)
def test_safety_policy_rejects_consequential_actions(client: TestClient, unsafe_task: str) -> None:
	response = client.post('/api/tasks', json={'task': unsafe_task})
	assert response.status_code == 400
	body = response.json()
	assert body['error_code'] == 'safety_policy_violation'
	assert 'read-only safety policy' in body['detail']


def test_secret_redacting_filter_masks_keys() -> None:
	record = logging.LogRecord(
		name='webpilot.test',
		level=logging.INFO,
		pathname=__file__,
		lineno=1,
		msg='Calling provider with api_key=super-secret-value and sk-1234567890abcdef',
		args=(),
		exc_info=None,
	)
	log_filter = SecretRedactingFilter()
	assert log_filter.filter(record) is True
	rendered = record.getMessage()
	assert 'super-secret-value' not in rendered
	assert 'sk-1234567890abcdef' not in rendered
	assert '[REDACTED]' in rendered


def test_list_tasks_supports_pagination_and_status_filter(client: TestClient) -> None:
	r1 = client.post('/api/tasks', json={'task': 'First research task.'}).json()
	r2 = client.post('/api/tasks', json={'task': 'Second research task.'}).json()

	listed = client.get('/api/tasks?limit=1&offset=0')
	assert listed.status_code == 200
	body = listed.json()
	assert body['total'] == 2
	assert body['limit'] == 1
	assert body['offset'] == 0
	assert len(body['tasks']) == 1
	assert body['tasks'][0]['task_id'] == r2['task_id']

	filtered = client.get('/api/tasks?status=queued')
	assert filtered.status_code == 200
	assert {t['task_id'] for t in filtered.json()['tasks']} == {r1['task_id'], r2['task_id']}

	empty_filtered = client.get('/api/tasks?status=completed')
	assert empty_filtered.status_code == 200
	assert empty_filtered.json()['total'] == 0
	assert empty_filtered.json()['tasks'] == []


def test_export_unknown_task_returns_404(client: TestClient) -> None:
	response = client.get('/api/tasks/missing-id/export')
	assert response.status_code == 404
	assert response.json()['error_code'] == 'task_not_found'
