"""
src/float_financial_analytics_client.py — Float Public API v1 HTTP client.

Contract (docs-float-api/float-openapi-v1.json, fetched 2026-09-27 from
GET https://api.floatfinancial.com/v1/openapi):

  Auth    : Authorization: Bearer <API token>
  Lists   : ?page=<1-based>&page_size=<1..1000>&created_at__gte=<ISO>
            &created_at__lte=<ISO>&order_by=created_at|-created_at
            Rows are under `items`. `pages` / `count` are on most list
            responses but NOT on /v1/account-transactions or /v1/payments,
            so paging also stops on a short page.
  Money   : {"value": <int, smallest unit>, "currency": "<ISO 4217>"}

Read-only by design: this client only issues GETs.

The spec lists no rate limit and no 429, but 429/5xx are still retried
(honouring Retry-After) so a limit Float adds later doesn't fail a sync.

No SDK imports — keeps the client testable outside the worker.
"""

from __future__ import annotations

import time
from typing import Any, Iterator

import requests


DEFAULT_BASE_URL = "https://api.floatfinancial.com"
USER_AGENT = "nousviz-plugin-float-financial-analytics/0.1.0"
RETRY_STATUS = {429, 500, 502, 503, 504}
MAX_PAGE_SIZE = 1000


class FloatError(RuntimeError):
    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class FloatClient:
    def __init__(
        self,
        api_token: str | None,
        base_url: str | None = None,
        timeout: int = 60,
        max_retries: int = 4,
    ):
        if not api_token:
            raise FloatError("Float API token is not configured. Save it on the Settings tab.")
        self._token = api_token.strip()
        self._base = (base_url or DEFAULT_BASE_URL).strip().rstrip("/")
        self._timeout = timeout
        self._max_retries = max_retries
        self._session = requests.Session()
        self._session.headers.update({
            "Authorization": f"Bearer {self._token}",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        })

    # ── Internals ────────────────────────────────────────────────────────

    def _scrub(self, text: str) -> str:
        return text.replace(self._token, "***") if self._token else text

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        url = f"{self._base}{path}"
        attempt = 0
        while True:
            attempt += 1
            try:
                r = self._session.get(url, params=params or {}, timeout=self._timeout)
            except requests.RequestException as e:
                if attempt <= self._max_retries:
                    time.sleep(min(2 ** attempt, 30))
                    continue
                raise FloatError(self._scrub(f"Network error calling {path}: {e.__class__.__name__}: {e}"))

            if r.status_code in RETRY_STATUS and attempt <= self._max_retries:
                retry_after = r.headers.get("Retry-After")
                try:
                    wait = float(retry_after) if retry_after else 2 ** attempt
                except ValueError:
                    wait = 2 ** attempt
                time.sleep(min(max(wait, 1.0), 60.0))
                continue

            if r.status_code in (401, 403):
                raise FloatError(
                    f"Float rejected the API token ({r.status_code}) on {path}. "
                    "Check the token is current and has access to this data.",
                    status_code=r.status_code,
                )
            if r.status_code >= 400:
                body = self._scrub((r.text or "")[:300])
                raise FloatError(f"Float API {r.status_code} on {path}: {body}", status_code=r.status_code)
            try:
                return r.json()
            except ValueError:
                raise FloatError(f"Float API returned non-JSON on {path}", status_code=r.status_code)

    # ── Public ───────────────────────────────────────────────────────────

    def iter_list(
        self,
        path: str,
        created_gte: str | None = None,
        created_lte: str | None = None,
        page_size: int = MAX_PAGE_SIZE,
        extra: dict[str, Any] | None = None,
    ) -> Iterator[list[dict[str, Any]]]:
        """Yield one page of `items` at a time, oldest first.

        Ascending order plus a fixed created_at__lte keeps page boundaries
        stable while new records arrive mid-sync.
        """
        page = 1
        while True:
            params: dict[str, Any] = {"page": page, "page_size": page_size, "order_by": "created_at"}
            if created_gte:
                params["created_at__gte"] = created_gte
            if created_lte:
                params["created_at__lte"] = created_lte
            if extra:
                params.update(extra)
            body = self.get(path, params)
            items = (body or {}).get("items") or []
            if items:
                yield items
            pages = (body or {}).get("pages")
            if len(items) < page_size or (isinstance(pages, int) and page >= pages):
                return
            page += 1

    def list_unpaged(self, path: str) -> list[dict[str, Any]]:
        """For the few endpoints that return {"data": [...]} with no paging
        (/v1/funding-sources, /v1/accounting-connections)."""
        body = self.get(path)
        return (body or {}).get("data") or []

    def probe(self) -> dict[str, Any]:
        """Cheapest authenticated call: one account."""
        body = self.get("/v1/accounts", {"page": 1, "page_size": 1})
        return {"accounts_visible": (body or {}).get("count")}
