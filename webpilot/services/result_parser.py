"""Parse and verify structured research results and source provenance from Browser Use runs."""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

from pydantic import ValidationError

from webpilot.config import redact_secrets
from webpilot.schemas.research import (
	AgentResearchOutput,
	CandidateFinding,
	CandidateSource,
	ExecutionMetadata,
	Finding,
	NavigationEvent,
	ResearchResult,
	Source,
	SourceStatus,
)

_EXPLICIT_NAV_HEADER_RE = re.compile(
	r'^(?:url|navigated(?:\s+to)?|visited|page|tab|extracted\s+from|page\s+title)\b.*?(https?://[^\s"\'<>\]\)]+)',
	re.IGNORECASE,
)
_PAGE_INFO_URL_RE = re.compile(r"""['"]url['"]\s*:\s*['"](https?://[^'"\s<>]+)['"]""", re.IGNORECASE)
_DISALLOWED_HOSTS = frozenset({'localhost', 'localhost.localdomain'})
_DISALLOWED_SUFFIXES = ('.local', '.internal', '.localhost', '.lan', '.home', '.corp', '.arpa')
_BARE_NAV_LINE_RE = re.compile(
	r'^(?:url|navigated(?:\s+to)?|visited|page|tab)\s*[:=-]?\s*https?://\S+\s*$',
	re.IGNORECASE,
)
_BLOCKED_OR_ERROR_LINE_RE = re.compile(
	r'^(?:domain\s+blocked:|error:|traceback\b|.*?\bnet::err_[a-z0-9_]+)',
	re.IGNORECASE,
)


def _is_ip_literal(host: str) -> bool:
	try:
		ipaddress.ip_address(host.strip('[]'))
		return True
	except ValueError:
		return False


def domain_matches_allowlist(
	hostname: str,
	allowed_domains: tuple[str, ...] | list[str],
	*,
	port: int | None = None,
	allow_local_test_hosts: bool = False,
) -> bool:
	"""Check whether a hostname (and optional port for local test harnesses) matches the allowlist."""
	host = hostname.strip().lower().rstrip('.')
	if not host:
		return False
	if not allow_local_test_hosts:
		if host in _DISALLOWED_HOSTS or host.endswith(_DISALLOWED_SUFFIXES) or _is_ip_literal(host):
			return False
	for raw in allowed_domains:
		allowed = raw.strip().lower().rstrip('.')
		if ':' in allowed:
			if not allow_local_test_hosts:
				continue
			allowed_host, _, allowed_port = allowed.rpartition(':')
			if host == allowed_host and port is not None and str(port) == allowed_port:
				return True
			continue
		if host == allowed:
			return True
		# Mirror browser_use/domains.py: 1-dot domains also permit www.<domain>
		if allowed.count('.') == 1 and host == f'www.{allowed}':
			return True
	return False


def normalize_allowed_url(
	raw_url: str | None,
	allowed_domains: tuple[str, ...] | list[str],
	*,
	allow_local_test_hosts: bool = False,
) -> tuple[str, str] | None:
	"""Return (clean_url, domain) if raw_url is a valid HTTP/HTTPS URL in allowed_domains, else None."""
	if not raw_url or not isinstance(raw_url, str):
		return None
	cleaned = raw_url.strip().rstrip('.,;:!?')
	try:
		parts = urlsplit(cleaned)
		port = parts.port
	except ValueError:
		return None
	if parts.scheme.lower() not in ('http', 'https') or not parts.hostname:
		return None
	host = parts.hostname.lower().rstrip('.')
	if not domain_matches_allowlist(
		host,
		allowed_domains,
		port=port,
		allow_local_test_hosts=allow_local_test_hosts,
	):
		return None
	return cleaned, host


def _canonical_path_key(url: str) -> str:
	"""Return scheme://host/path without query or fragment (matching browser_use RunStats.urls)."""
	parts = urlsplit(url)
	path = parts.path or '/'
	return f'{parts.scheme.lower()}://{(parts.hostname or "").lower()}{path}'


def _iter_strings(value: Any) -> Iterable[str]:
	"""Yield nested string values from tool-return payloads."""
	if isinstance(value, str):
		yield value
	elif isinstance(value, dict):
		for item in value.values():
			yield from _iter_strings(item)
	elif isinstance(value, (list, tuple, set)):
		for item in value:
			yield from _iter_strings(item)


def _extract_tool_output_evidence(
	messages: Iterable[Any],
	allowed_domains: tuple[str, ...] | list[str],
	*,
	allow_local_test_hosts: bool = False,
) -> list[NavigationEvent]:
	"""Extract confirmed navigation and content-extraction events strictly from successful ToolReturnParts.

	Model-generated text (TextPart, ThinkingPart) and tool-call arguments (ToolCallPart) are
	intentionally ignored because they reflect model intent rather than confirmed browser execution.
	"""
	events_by_url: dict[str, NavigationEvent] = {}

	for message in messages or ():
		for part in getattr(message, 'parts', ()) or ():
			if getattr(part, 'part_kind', '') != 'tool-return':
				continue
			if getattr(part, 'outcome', None) == 'retried':
				continue

			raw_chunks = list(_iter_strings(getattr(part, 'content', None)))
			if not raw_chunks:
				continue

			safe_lines: list[str] = []
			for chunk in raw_chunks:
				for line in chunk.splitlines():
					stripped = line.strip()
					if not stripped:
						continue
					if _BLOCKED_OR_ERROR_LINE_RE.match(stripped):
						continue
					safe_lines.append(stripped)

			if not safe_lines:
				continue

			joined_safe = '\n'.join(safe_lines)
			non_bare_lines = [line for line in safe_lines if not _BARE_NAV_LINE_RE.match(line)]
			non_bare_text = redact_secrets(' '.join(non_bare_lines)).strip()
			has_extracted_content = len(non_bare_text) >= 24
			excerpt = non_bare_text[:240] if has_extracted_content else None

			for line in safe_lines:
				line_urls = [*_EXPLICIT_NAV_HEADER_RE.findall(line), *_PAGE_INFO_URL_RE.findall(line)]
				for match in line_urls:
					normalized = normalize_allowed_url(
						match,
						allowed_domains,
						allow_local_test_hosts=allow_local_test_hosts,
					)
					if normalized is None:
						continue
					clean_url, domain = normalized
					existing = events_by_url.get(clean_url)
					if existing is None:
						events_by_url[clean_url] = NavigationEvent(
							url=clean_url,
							domain=domain,
							confirmed=True,
							content_extracted=has_extracted_content,
							evidence_excerpt=excerpt,
							source_channel='tool_output',
						)
					elif has_extracted_content and not existing.content_extracted:
						events_by_url[clean_url] = NavigationEvent(
							url=clean_url,
							domain=domain,
							confirmed=True,
							content_extracted=True,
							evidence_excerpt=excerpt or existing.evidence_excerpt,
							source_channel='tool_output',
						)

	return list(events_by_url.values())


def _merge_navigation_evidence(
	confirmed_navigations: Iterable[NavigationEvent] | None,
	tool_events: list[NavigationEvent],
	allowed_domains: tuple[str, ...] | list[str],
	*,
	allow_local_test_hosts: bool = False,
) -> tuple[dict[str, NavigationEvent], dict[str, NavigationEvent]]:
	"""Merge browser runtime navigation events and tool-return evidence into exact & path-keyed maps."""
	exact_map: dict[str, NavigationEvent] = {}
	path_map: dict[str, NavigationEvent] = {}

	def _record(ev: NavigationEvent) -> None:
		if not ev.confirmed:
			return
		normalized = normalize_allowed_url(
			ev.url,
			allowed_domains,
			allow_local_test_hosts=allow_local_test_hosts,
		)
		if normalized is None:
			return
		clean_url, domain = normalized
		candidate = NavigationEvent(
			url=clean_url,
			domain=domain,
			confirmed=True,
			content_extracted=ev.content_extracted,
			evidence_excerpt=redact_secrets(ev.evidence_excerpt)[:240] if ev.evidence_excerpt else None,
			source_channel=ev.source_channel,
		)
		prev = exact_map.get(clean_url)
		if prev is None:
			exact_map[clean_url] = candidate
		else:
			exact_map[clean_url] = NavigationEvent(
				url=clean_url,
				domain=domain,
				confirmed=True,
				content_extracted=prev.content_extracted or candidate.content_extracted,
				evidence_excerpt=prev.evidence_excerpt or candidate.evidence_excerpt,
				source_channel=prev.source_channel,
			)
		if candidate.source_channel == 'browser_stats':
			path_map[_canonical_path_key(clean_url)] = exact_map[clean_url]

	for ev in confirmed_navigations or ():
		_record(ev)
	for ev in tool_events:
		_record(ev)

	return exact_map, path_map


def _lookup_evidence(
	clean_url: str,
	exact_map: dict[str, NavigationEvent],
	path_map: dict[str, NavigationEvent],
) -> NavigationEvent | None:
	"""Match a URL against confirmed navigation evidence (exact match, or path match for browser_stats)."""
	if clean_url in exact_map:
		return exact_map[clean_url]
	path_key = _canonical_path_key(clean_url)
	return path_map.get(path_key)


def _extract_structured_output(history: Any) -> AgentResearchOutput | None:
	"""Safely validate AgentHistoryList.structured_output; return None if absent or malformed."""
	structured = getattr(history, 'structured_output', None)
	if isinstance(structured, AgentResearchOutput):
		return structured
	if isinstance(structured, dict):
		try:
			return AgentResearchOutput.model_validate(structured)
		except ValidationError:
			return None
	return None


def parse_agent_history(
	history: Any,
	*,
	allowed_domains: tuple[str, ...] | list[str],
	model_name: str | None,
	confirmed_navigations: Iterable[NavigationEvent] | None = None,
	navigations_confirmed: int | None = None,
	navigation_errors: dict[str, int] | None = None,
	allow_local_test_hosts: bool = False,
) -> ResearchResult:
	"""Convert a Browser Use AgentHistoryList into a strictly provenance-verified ResearchResult."""
	tool_events = _extract_tool_output_evidence(
		getattr(history, 'messages', ()) or (),
		allowed_domains,
		allow_local_test_hosts=allow_local_test_hosts,
	)
	exact_map, path_map = _merge_navigation_evidence(
		confirmed_navigations,
		tool_events,
		allowed_domains,
		allow_local_test_hosts=allow_local_test_hosts,
	)

	parsed_output = _extract_structured_output(history)
	candidate_findings: list[CandidateFinding] = parsed_output.findings if parsed_output else []
	candidate_sources: list[CandidateSource] = parsed_output.sources if parsed_output else []

	if parsed_output is not None:
		summary = parsed_output.summary.strip()
	else:
		raw_text = history.final_result() if callable(getattr(history, 'final_result', None)) else getattr(history, 'text', '')
		summary = str(raw_text or getattr(history, 'text', '') or '').strip()

	verified_findings: list[Finding] = []
	verified_sources: list[Source] = []
	unverified_findings_dropped = 0
	unverified_sources_dropped = 0

	if not exact_map and not path_map:
		# Fail closed: when no navigation evidence exists, reject all claimed sources and findings.
		unverified_findings_dropped = len(candidate_findings)
		unverified_sources_dropped = len(candidate_sources)
	else:
		cited_urls: set[str] = set()
		evidence_for_url: dict[str, tuple[NavigationEvent, str]] = {}

		# First validate candidate findings against confirmed navigation evidence.
		staged_findings: list[tuple[CandidateFinding, str, NavigationEvent]] = []
		for item in candidate_findings:
			normalized = normalize_allowed_url(
				item.relevant_url,
				allowed_domains,
				allow_local_test_hosts=allow_local_test_hosts,
			)
			if normalized is None:
				unverified_findings_dropped += 1
				continue
			clean_url, _ = normalized
			ev = _lookup_evidence(clean_url, exact_map, path_map)
			if ev is None:
				unverified_findings_dropped += 1
				continue
			cited_urls.add(clean_url)
			evidence_for_url[clean_url] = (ev, clean_url)
			staged_findings.append((item, clean_url, ev))

		# Validate candidate sources against confirmed navigation evidence.
		seen_source_urls: set[str] = set()
		candidate_titles: dict[str, str] = {}
		for src in candidate_sources:
			normalized = normalize_allowed_url(
				src.url,
				allowed_domains,
				allow_local_test_hosts=allow_local_test_hosts,
			)
			if normalized is None:
				unverified_sources_dropped += 1
				continue
			clean_url, host = normalized
			ev = _lookup_evidence(clean_url, exact_map, path_map)
			if ev is None:
				unverified_sources_dropped += 1
				continue
			if isinstance(src.title, str) and src.title.strip():
				candidate_titles[clean_url] = src.title.strip()
			if clean_url in seen_source_urls:
				continue
			seen_source_urls.add(clean_url)

			if ev.content_extracted:
				status = (
					SourceStatus.VERIFIED
					if clean_url in cited_urls or parsed_output is not None
					else SourceStatus.CONTENT_EXTRACTED
				)
			else:
				status = SourceStatus.VISITED

			verified_sources.append(
				Source(
					title=candidate_titles.get(clean_url),
					url=clean_url,
					domain=host,
					status=status,
					evidence_excerpt=ev.evidence_excerpt,
				)
			)

		# Also include any confirmed browser/tool navigations not explicitly listed by the model.
		for clean_url, ev in exact_map.items():
			if clean_url in seen_source_urls:
				continue
			# Avoid duplicating a browser_stats URL if a query-bearing candidate URL already matched it.
			if ev.source_channel == 'browser_stats' and any(_canonical_path_key(u) == clean_url for u in seen_source_urls):
				continue
			seen_source_urls.add(clean_url)
			if ev.content_extracted:
				status = SourceStatus.VERIFIED if clean_url in cited_urls else SourceStatus.CONTENT_EXTRACTED
			else:
				status = SourceStatus.VISITED
			verified_sources.append(
				Source(
					title=candidate_titles.get(clean_url),
					url=clean_url,
					domain=ev.domain,
					status=status,
					evidence_excerpt=ev.evidence_excerpt,
				)
			)

		source_status_by_url = {src.url: src.status for src in verified_sources}
		for item, clean_url, ev in staged_findings:
			title = item.title.strip()
			description = item.description.strip()
			if not (title or description):
				unverified_findings_dropped += 1
				continue
			backing_status = source_status_by_url.get(clean_url) or (
				SourceStatus.CONTENT_EXTRACTED if ev.content_extracted else SourceStatus.VISITED
			)
			excerpt = (
				item.evidence_excerpt.strip()[:240]
				if isinstance(item.evidence_excerpt, str) and item.evidence_excerpt.strip()
				else ev.evidence_excerpt
			)
			verified_findings.append(
				Finding(
					title=title or 'Research Finding',
					description=description,
					relevant_url=clean_url,
					source_status=backing_status,
					evidence_excerpt=redact_secrets(excerpt)[:240] if excerpt else None,
				)
			)

	usage = dict(getattr(history, 'usage', {}) or {})
	duration_s = float(getattr(history, 'duration_s', 0.0) or 0.0)
	steps = int(getattr(history, 'steps', 0) or 0)
	cost_raw = getattr(history, 'cost_usd', None)
	cost_usd = float(cost_raw) if isinstance(cost_raw, (int, float)) else None
	confirmed_count = navigations_confirmed if navigations_confirmed is not None and navigations_confirmed > 0 else len(exact_map)

	metadata = ExecutionMetadata(
		duration_ms=int(round(max(duration_s, 0.0) * 1000)),
		steps_completed=max(steps, 0),
		model=model_name,
		executed_at=datetime.now(UTC),
		input_tokens=int(usage.get('input', 0) or 0),
		output_tokens=int(usage.get('output', 0) or 0),
		cache_read_tokens=int(usage.get('cache_read', 0) or 0),
		model_requests=int(usage.get('requests', 0) or 0),
		cost_usd=cost_usd,
		navigations_confirmed=confirmed_count,
		navigation_errors={str(k): int(v) for k, v in (navigation_errors or {}).items()},
		unverified_findings_dropped=unverified_findings_dropped,
		unverified_sources_dropped=unverified_sources_dropped,
	)
	return ResearchResult(
		summary=redact_secrets(summary) if summary else 'Research completed with no text summary returned.',
		findings=verified_findings,
		sources=verified_sources,
		execution_metadata=metadata,
	)
