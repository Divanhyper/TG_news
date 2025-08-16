import os
import re
import time
from typing import Any, Dict, List, Optional

import requests
import hashlib

from . import title_db


NYT_TOP_STORIES_URL = "https://api.nytimes.com/svc/topstories/v2/{section}.json"
ENV_API_KEY = "NYT_API_KEY"


def _validate_section(section: str) -> str:
	section = section.strip().lower()
	if not re.fullmatch(r"[a-z\-]+", section):
		raise ValueError("Invalid section. Use lowercase letters and hyphens only, e.g. 'home', 'world'.")
	return section


def fetch_top_stories(section: str, api_key: str, timeout: int = 15, retries: int = 3) -> Dict[str, Any]:
	"""Call NYT Top Stories API and return parsed JSON.

	Raises requests.RequestException or other exceptions on failure.
	"""
	url = NYT_TOP_STORIES_URL.format(section=section)
	params = {"api-key": api_key}
	last_err: Optional[Exception] = None
	for attempt in range(1, retries + 1):
		try:
			resp = requests.get(url, params=params, timeout=timeout)
			if resp.status_code == 200:
				return resp.json()
			if 500 <= resp.status_code < 600:
				last_err = RuntimeError(f"NYT API error {resp.status_code}: {resp.text[:200]}")
			else:
				resp.raise_for_status()
		except requests.RequestException as e:
			last_err = e

		if attempt < retries:
			time.sleep(1.5 * attempt)

	assert last_err is not None
	raise last_err


def simplify_items(results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
	"""Convert raw NYT results into simplified dicts used by the app."""
	simple: List[Dict[str, Any]] = []
	for item in results:
		media_url = None
		try:
			multimedia = item.get("multimedia") or []
			if isinstance(multimedia, list) and multimedia:
				media_url = multimedia[-1].get("url")
		except Exception:
			media_url = None

		simple.append(
			{
				"title": item.get("title"),
				"abstract": item.get("abstract"),
				"byline": item.get("byline"),
				"url": item.get("url"),
				"published_date": item.get("published_date"),
				"section": item.get("section"),
				"subsection": item.get("subsection"),
				"item_type": item.get("item_type"),
				"image": media_url,
			}
		)
	return simple


def _hash_title(title: Optional[str]) -> str:
	if not title:
		title = ""
	return hashlib.sha256(title.strip().lower().encode("utf-8")).hexdigest()


def process_top_stories(
	api_key: str,
	section: str = "politics",
	limit: int = 10,
	db_path: Optional[str] = None,
	only_new: bool = False,
	mark_seen: bool = False,
	mark_seen_on_fetch: bool = False,
	timeout: int = 15,
	retries: int = 3,
) -> List[Dict[str, Any]]:
	"""High-level function to fetch simplified top stories and optionally filter/mark via DB.

	Returns a list of simplified article dicts. If db_path is provided and only_new is True,
	items already present in the DB will be excluded. If mark_seen is True and db_path is
	provided, articles in the returned list will be added to the DB.
	"""
	section = _validate_section(section)

	data = fetch_top_stories(section=section, api_key=api_key, timeout=timeout, retries=retries)
	results = data.get("results", []) if isinstance(data, dict) else []
	if not isinstance(results, list):
		results = []

	items = simplify_items(results)
	if isinstance(items, list) and limit and limit > 0:
		items = items[:limit]

	# Optionally mark all fetched titles as seen immediately after the API request.
	# Note: if you set mark_seen_on_fetch=True and also pass only_new=True, marking happens
	# before filtering, so every fetched item becomes "seen" and only_new will exclude them.
	if db_path and mark_seen_on_fetch:
		title_db.init_db(db_path)
		for item in items:
			try:
				h = _hash_title(item.get("title"))
				u = item.get("url")
				title_db.add(db_path, h, u)
			except Exception:
				pass

	if db_path:
		title_db.init_db(db_path)
		filtered: List[Dict[str, Any]] = []
		for item in items:
			h = _hash_title(item.get("title"))
			seen = title_db.exists(db_path, h)
			item["_title_hash"] = h
			item["_seen_in_db"] = seen
			if only_new and seen:
				continue
			filtered.append(item)
		items = filtered

		if mark_seen:
			for item in items:
				try:
					title_db.add(db_path, item.get("_title_hash"), item.get("url"))
				except Exception:
					# ignore DB insert errors
					pass

		return items

	# Always return items when db_path is not provided
	return items


def ingest_top_stories(
    api_key: str,
    *,
    section: str = "politics",
    limit: int = 10,
    db_path: str,
    timeout: int = 15,
    retries: int = 3,
) -> None:
    """Fetch top stories and store (hash, url) into DB. No return value."""
    if not db_path:
        raise ValueError("db_path is required for ingestion")

    section = _validate_section(section)

    data = fetch_top_stories(section=section, api_key=api_key, timeout=timeout, retries=retries)
    results = data.get("results", []) if isinstance(data, dict) else []
    if not isinstance(results, list):
        results = []

    items = simplify_items(results)
    if isinstance(items, list) and limit and limit > 0:
        items = items[:limit]

    title_db.init_db(db_path)
    for item in items:
        try:
            h = _hash_title(item.get("title"))
            u = item.get("url")
            title_db.add(db_path, h, u)
        except Exception:
            # ignore single row failures
            pass

