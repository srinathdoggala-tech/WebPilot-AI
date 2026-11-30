"""Parse and verify structured research results and source URLs from Browser Use runs."""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

from webpilot.schemas.research import (
	AgentResearchOutput,
	ExecutionMetadata,
	Finding,
	ResearchResult,
	Source,
)

_URL_RE = re.compile(r"https?://[^\s\"'<>\]\)]+", re.IGNORECASE)
_DISALLOWED_HOSTS = frozenset({'localhost', 'localhost.localdomain'})
_DISALLOWED_SUFFIXES = ('.local', '.internal', '.localhost', '.lan', '.home', '.corp', '.arpa')


def _is_ip_literal(host: str) -> bool:
	try:
		ipaddress.ip_address(host.strip('[]'))
		return True
	except ValueError:
		return False


def domain_matches_allowlist(hostname: str, allowed_domains: tuple[str, ...] | list[str]) -> bool:
	"""Check whether a hostname matches the configured bare-domain allowlist."""
	host = hostname.strip().lower().rstrip('.')
	if not host or host in _DISALLOWED_HOSTS or host.endswith(_DISALLOWED_SUFFIXES) or _is_ip_literal(host):
		return False
	for raw in allowed_domains:
		allowed = raw.strip().lower().rstrip('.')
		if host == allowed:
			return True
		# Mirror browser_use/domains.py: 1-dot domains also permit www.<domain>
		if allowed.count('.') == 1 and host == f'www.{allowed}':
			return True
	return False


def normalize_allowed_url(raw_url: str | None, allowed_domains: tuple[str, ...] | list[str]) -> tuple[str, str] | None:
	"""Return (clean_url, domain) if raw_url is a valid HTTP/HTTPS URL in allowed_domains, else None."""
	if not raw_url or not isinstance(raw_url, str):
		return None
	cleaned = raw_url.strip().rstrip('.,;:!?')
	try:
		parts = urlsplit(cleaned)
	except ValueError:
		return None
	if parts.scheme.lower() not in ('http', 'https') or not parts.hostname:
		return None
	host = parts.hostname.lower().rstrip('.')
	if not domain_matches_allowlist(host, allowed_domains):
		return None
	return cleaned, host


def _iter_strings(value: Any) -> Iterable[str]:
	"""Yield nested string values from Pydantic AI message parts or tool payloads."""
	if isinstance(value, str):
		yield value
	elif isinstance(value, dict):
		for item in value.values():
			yield from _iter_strings(item)
	elif isinstance(value, (list, tuple, set)):
		for item in value:
			yield from _iter_strings(item)


def extract_visited_urls(messages: Iterable[Any], allowed_domains: tuple[str, ...] | list[str]) -> list[str]:
	"""Extract deduplicated HTTP/HTTPS URLs observed in Browser Use message parts."""
	seen: set[str] = set()
	urls: list[str] = []
	for message in messages or ():
		for part in getattr(message, 'parts', ()) or ():
			part_kind = getattr(part, 'part_kind', '')
			# Inspect tool calls and tool returns (where navigations and page_info() outputs live),
			# as well as model text parts, while skipping system/user prompt parts.
			if part_kind in ('system-prompt', 'user-prompt'):
				continue
			candidates = (getattr(part, 'content', None), getattr(part, 'args', None))
			for candidate in candidates:
				for text in _iter_strings(candidate):
					for match in _URL_RE.findall(text):
						normalized = normalize_allowed_url(match, allowed_domains)
						if normalized is None:
							continue
						clean_url, _ = normalized
						if clean_url not in seen:
							seen.add(clean_url)
							urls.append(clean_url)
	return urls


def _verify_sources(
	candidate_sources: list[Source],
	visited_urls: list[str],
	allowed_domains: tuple[str, ...] | list[str],
) -> list[Source]:
	"""Filter candidate sources against allowed domains and observed visited URLs."""
	visited_set = set(visited_urls)
	verified: list[Source] = []
	seen_urls: set[str] = set()

	for src in candidate_sources:
		normalized = normalize_allowed_url(src.url, allowed_domains)
		if normalized is None:
			continue
		clean_url, host = normalized
		if visited_set and clean_url not in visited_set:
			continue
		if clean_url not in seen_urls:
			seen_urls.add(clean_url)
			verified.append(
				Source(
					title=src.title.strip() if isinstance(src.title, str) and src.title.strip() else None,
					url=clean_url,
					domain=host,
				)
			)

	for visited_url in visited_urls:
		if visited_url not in seen_urls:
			normalized = normalize_allowed_url(visited_url, allowed_domains)
			if normalized is not None:
				clean_url, host = normalized
				seen_urls.add(clean_url)
				verified.append(Source(title=None, url=clean_url, domain=host))

	return verified


def _verify_findings(
	candidate_findings: list[Finding],
	visited_urls: list[str],
	allowed_domains: tuple[str, ...] | list[str],
) -> list[Finding]:
	"""Sanitize findings and strip any relevant_url that is disallowed or unverified."""
	visited_set = set(visited_urls)
	cleaned: list[Finding] = []
	for item in candidate_findings:
		relevant_url: str | None = None
		if item.relevant_url:
			normalized = normalize_allowed_url(item.relevant_url, allowed_domains)
			if normalized is not None:
				clean_url, _ = normalized
				if not visited_set or clean_url in visited_set:
					relevant_url = clean_url
		title = item.title.strip()
		description = item.description.strip()
		if title or description:
			cleaned.append(
				Finding(
					title=title or 'Research Finding',
					description=description,
					relevant_url=relevant_url,
				)
			)
	return cleaned


def parse_agent_history(
	history: Any,
	*,
	allowed_domains: tuple[str, ...] | list[str],
	model_name: str | None,
) -> ResearchResult:
	"""Convert a Browser Use AgentHistoryList into a verified ResearchResult."""
	visited_urls = extract_visited_urls(getattr(history, 'messages', ()) or (), allowed_domains)

	structured = getattr(history, 'structured_output', None)
	parsed_output: AgentResearchOutput | None = None
	if isinstance(structured, AgentResearchOutput):
		parsed_output = structured
	elif isinstance(structured, dict):
		parsed_output = AgentResearchOutput.model_validate(structured)

	if parsed_output is not None:
		summary = parsed_output.summary.strip()
		findings = _verify_findings(parsed_output.findings, visited_urls, allowed_domains)
		sources = _verify_sources(parsed_output.sources, visited_urls, allowed_domains)
	else:
		raw_text = history.final_result() if callable(getattr(history, 'final_result', None)) else getattr(history, 'text', '')
		summary = str(raw_text or getattr(history, 'text', '') or '').strip()
		findings = []
		sources = _verify_sources([], visited_urls, allowed_domains)

	duration_s = float(getattr(history, 'duration_s', 0.0) or 0.0)
	steps = int(getattr(history, 'steps', 0) or 0)
	metadata = ExecutionMetadata(
		duration_ms=int(round(max(duration_s, 0.0) * 1000)),
		steps_completed=max(steps, 0),
		model=model_name,
		executed_at=datetime.now(UTC),
	)
	return ResearchResult(
		summary=summary or 'Research completed with no text summary returned.',
		findings=findings,
		sources=sources,
		execution_metadata=metadata,
	)
