"""Async HTTP client for the Hunter.io v2 API."""

from __future__ import annotations

import os
from typing import Any, Literal

import httpx
from dotenv import load_dotenv

load_dotenv()

BASE_URL = "https://api.hunter.io/v2"


def _get_api_key() -> str:
    key = os.getenv("HUNTER_API_KEY")
    if not key:
        raise RuntimeError(
            "HUNTER_API_KEY environment variable is not set. "
            "Copy .env.example to .env and add your Hunter.io API key."
        )
    return key


def _build_client() -> httpx.AsyncClient:
    """Return a pre-configured async client. API key is injected as a query param."""
    return httpx.AsyncClient(
        base_url=BASE_URL,
        headers={"Accept": "application/json"},
        timeout=30.0,
    )


def _base_params() -> dict[str, str]:
    """Return the api_key param shared by every Hunter endpoint."""
    return {"api_key": _get_api_key()}


# ---------------------------------------------------------------------------
# Domain search
# ---------------------------------------------------------------------------


async def domain_search(
    domain: str,
    *,
    limit: int = 10,
    offset: int = 0,
    type: Literal["personal", "generic"] | None = None,
    seniority: str | None = None,
    department: str | None = None,
) -> dict[str, Any]:
    """Return all email addresses found for a given domain.

    Hunter endpoint: GET /domain-search
    Costs 1 request (uses monthly quota, not per-email credits).

    Args:
        domain: Company domain, e.g. "stripe.com".
        limit: Max emails to return (1–100). Default 10.
        offset: Pagination offset.
        type: Filter by email type — "personal" (first.last@) or "generic" (info@).
        seniority: Comma-separated seniority levels, e.g. "senior,executive".
        department: Comma-separated departments, e.g. "engineering,finance".
    """
    params: dict[str, Any] = {
        **_base_params(),
        "domain": domain,
        "limit": limit,
        "offset": offset,
    }
    if type:
        params["type"] = type
    if seniority:
        params["seniority"] = seniority
    if department:
        params["department"] = department

    async with _build_client() as client:
        response = await client.get("/domain-search", params=params)
        response.raise_for_status()
        return response.json()


# ---------------------------------------------------------------------------
# Email finder
# ---------------------------------------------------------------------------


async def email_finder(
    domain: str,
    first_name: str,
    last_name: str,
) -> dict[str, Any]:
    """Find the most likely email address for a person at a company.

    Hunter endpoint: GET /email-finder
    Costs 1 finder credit. Returns the email with a confidence score.

    Args:
        domain: Company domain, e.g. "stripe.com".
        first_name: Person's first name.
        last_name: Person's last name.
    """
    params: dict[str, Any] = {
        **_base_params(),
        "domain": domain,
        "first_name": first_name,
        "last_name": last_name,
    }
    async with _build_client() as client:
        response = await client.get("/email-finder", params=params)
        response.raise_for_status()
        return response.json()


# ---------------------------------------------------------------------------
# Email verifier
# ---------------------------------------------------------------------------


async def email_verifier(email: str) -> dict[str, Any]:
    """Verify the deliverability of any email address.

    Hunter endpoint: GET /email-verifier
    Costs 1 verification credit. Returns status: "valid", "invalid",
    "accept_all", "webmail", or "unknown", plus SMTP and MX check results.

    Args:
        email: Email address to verify, e.g. "jane@stripe.com".
    """
    params: dict[str, Any] = {**_base_params(), "email": email}
    async with _build_client() as client:
        response = await client.get("/email-verifier", params=params)
        response.raise_for_status()
        return response.json()


# ---------------------------------------------------------------------------
# Email count (free, no credits)
# ---------------------------------------------------------------------------


async def email_count(domain: str) -> dict[str, Any]:
    """Return the total number of emails Hunter has indexed for a domain.

    Hunter endpoint: GET /email-count
    FREE — does not consume any credits. Useful for gauging data availability
    before running a paid domain search.

    Args:
        domain: Company domain, e.g. "stripe.com".
    """
    params: dict[str, Any] = {**_base_params(), "domain": domain}
    async with _build_client() as client:
        response = await client.get("/email-count", params=params)
        response.raise_for_status()
        return response.json()


# ---------------------------------------------------------------------------
# Account info
# ---------------------------------------------------------------------------


async def account_info() -> dict[str, Any]:
    """Return Hunter account details including remaining credits.

    Hunter endpoint: GET /account
    FREE — does not consume credits. Useful for checking quota before
    running bulk operations.
    """
    async with _build_client() as client:
        response = await client.get("/account", params=_base_params())
        response.raise_for_status()
        return response.json()
