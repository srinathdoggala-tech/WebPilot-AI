"""Application configuration and secret-safe logging for WebPilot AI."""

from __future__ import annotations

import logging
import os
import re
from functools import lru_cache
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel, Field

DEFAULT_SAFE_DOMAINS: tuple[str, ...] = (
	'en.wikipedia.org',
	'arxiv.org',
	'github.com',
	'docs.python.org',
	'pypi.org',
)

BrowserMode = Literal['chromium', 'cloud']
LlmProvider = Literal['auto', 'openai', 'anthropic', 'google', 'browser_use']

_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
	re.compile(r'(?i)(api[_-]?key|token|secret|password|authorization)\s*[:=]\s*[^\s,;]+'),
	re.compile(r'\bsk-[A-Za-z0-9_-]{12,}\b'),
	re.compile(r'\bbu_[A-Za-z0-9_-]{12,}\b'),
	re.compile(r'\bAIza[A-Za-z0-9_-]{16,}\b'),
	re.compile(r'\bBearer\s+[A-Za-z0-9._-]{12,}\b', re.IGNORECASE),
)


def redact_secrets(text: str) -> str:
	"""Mask common secret and API-key patterns in logs and sanitized error strings."""
	redacted = text
	for pattern in _SECRET_PATTERNS:
		redacted = pattern.sub('[REDACTED]', redacted)
	return redacted


class SecretRedactingFilter(logging.Filter):
	"""Defense-in-depth log filter that masks accidental secret patterns."""

	def filter(self, record: logging.LogRecord) -> bool:
		message = record.getMessage()
		redacted = redact_secrets(message)
		if redacted != message:
			record.msg = redacted
			record.args = ()
		return True


class Settings(BaseModel):
	"""Runtime configuration loaded from environment variables."""

	app_name: str = 'WebPilot AI'
	app_version: str = '0.1.0'
	environment: str = 'development'
	log_level: str = 'INFO'
	max_task_length: int = Field(default=1000, ge=50, le=10000)
	max_allowed_domains: int = Field(default=10, ge=1, le=50)
	default_allowed_domains: tuple[str, ...] = DEFAULT_SAFE_DOMAINS

	# Milestone 2 execution & worker limits
	browser_mode: BrowserMode = 'chromium'
	browser_headless: bool = True
	llm_provider: LlmProvider = 'auto'
	llm_model: str = ''
	default_max_steps: int = Field(default=12, ge=1, le=50)
	default_timeout_seconds: float = Field(default=120.0, ge=10.0, le=900.0)
	max_concurrent_tasks: int = Field(default=2, ge=1, le=10)
	max_queued_tasks: int = Field(default=20, ge=1, le=200)
	enable_worker: bool = True

	# Milestone 3 durable storage & API origin configuration
	database_url: str | None = None
	cors_origins: tuple[str, ...] = ()


def has_llm_credentials() -> bool:
	"""Return True if at least one LLM provider API key is present in the environment."""
	return any(
		bool(os.getenv(key, '').strip())
		for key in ('OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'GOOGLE_API_KEY', 'GEMINI_API_KEY', 'BROWSER_USE_API_KEY')
	)


def _parse_int_env(name: str, default: int) -> int:
	raw = os.getenv(name)
	if raw is None or not raw.strip():
		return default
	try:
		return int(raw.strip())
	except ValueError:
		return default


def _parse_float_env(name: str, default: float) -> float:
	raw = os.getenv(name)
	if raw is None or not raw.strip():
		return default
	try:
		return float(raw.strip())
	except ValueError:
		return default


def _parse_bool_env(name: str, default: bool) -> bool:
	raw = os.getenv(name)
	if raw is None or not raw.strip():
		return default
	val = raw.strip().lower()
	if val in ('1', 'true', 'yes', 'on'):
		return True
	if val in ('0', 'false', 'no', 'off'):
		return False
	return default


def _parse_domains_env(name: str, default: tuple[str, ...]) -> tuple[str, ...]:
	raw = os.getenv(name)
	if raw is None or not raw.strip():
		return default
	domains = tuple(item.strip().lower() for item in raw.split(',') if item.strip())
	return domains or default


def _parse_browser_mode_env(name: str, default: BrowserMode) -> BrowserMode:
	raw = os.getenv(name, '').strip().lower()
	if raw in ('chromium', 'cloud'):
		return raw  # type: ignore[return-value]
	return default


def _parse_llm_provider_env(name: str, default: LlmProvider) -> LlmProvider:
	raw = os.getenv(name, '').strip().lower()
	if raw in ('auto', 'openai', 'anthropic', 'google', 'browser_use'):
		return raw  # type: ignore[return-value]
	return default


def _parse_database_url_env() -> str | None:
	for name in ('WEBPILOT_DATABASE_URL', 'DATABASE_URL', 'POSTGRES_URL'):
		raw = os.getenv(name, '').strip()
		if raw:
			return raw
	return None


def _parse_csv_env(name: str) -> tuple[str, ...]:
	raw = os.getenv(name, '').strip()
	if not raw:
		return ()
	return tuple(item.strip() for item in raw.split(',') if item.strip())


@lru_cache(maxsize=1)
def get_settings() -> Settings:
	"""Load and cache application settings from environment variables."""
	load_dotenv(override=False)
	return Settings(
		environment=os.getenv('WEBPILOT_ENV', 'development').strip() or 'development',
		log_level=os.getenv('WEBPILOT_LOG_LEVEL', 'INFO').strip().upper() or 'INFO',
		max_task_length=_parse_int_env('WEBPILOT_MAX_TASK_LENGTH', 1000),
		max_allowed_domains=_parse_int_env('WEBPILOT_MAX_ALLOWED_DOMAINS', 10),
		default_allowed_domains=_parse_domains_env('WEBPILOT_DEFAULT_ALLOWED_DOMAINS', DEFAULT_SAFE_DOMAINS),
		browser_mode=_parse_browser_mode_env('WEBPILOT_BROWSER_MODE', 'chromium'),
		browser_headless=_parse_bool_env('WEBPILOT_BROWSER_HEADLESS', True),
		llm_provider=_parse_llm_provider_env('WEBPILOT_LLM_PROVIDER', 'auto'),
		llm_model=os.getenv('WEBPILOT_LLM_MODEL', '').strip(),
		default_max_steps=_parse_int_env('WEBPILOT_MAX_STEPS', 12),
		default_timeout_seconds=_parse_float_env('WEBPILOT_TASK_TIMEOUT_SECONDS', 120.0),
		max_concurrent_tasks=_parse_int_env('WEBPILOT_MAX_CONCURRENT_TASKS', 2),
		max_queued_tasks=_parse_int_env('WEBPILOT_MAX_QUEUED_TASKS', 20),
		enable_worker=_parse_bool_env('WEBPILOT_ENABLE_WORKER', True),
		database_url=_parse_database_url_env(),
		cors_origins=_parse_csv_env('WEBPILOT_CORS_ORIGINS'),
	)


def configure_logging(level: str = 'INFO') -> logging.Logger:
	"""Configure structured console logging for the webpilot namespace."""
	logger = logging.getLogger('webpilot')
	numeric_level = getattr(logging, level.upper(), logging.INFO)
	logger.setLevel(numeric_level)

	if not logger.handlers:
		handler = logging.StreamHandler()
		formatter = logging.Formatter('%(asctime)s | %(levelname)s | %(name)s | %(message)s')
		handler.setFormatter(formatter)
		handler.addFilter(SecretRedactingFilter())
		logger.addHandler(handler)

	logger.propagate = False
	return logger
