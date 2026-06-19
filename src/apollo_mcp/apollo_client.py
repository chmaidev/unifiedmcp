"""Async HTTP client for the Apollo.io REST API."""

from __future__ import annotations

import os
from typing import Any

import httpx
from dotenv import load_dotenv

load_dotenv()

BASE_URL = "https://api.apollo.io/api/v1"


def _get_api_key() -> str:
    key = os.getenv("APOLLO_API_KEY")
    if not key:
        raise RuntimeError(
            "APOLLO_API_KEY environment variable is not set. "
            "Copy .env.example to .env and add your key."
        )
    return key


def _build_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=BASE_URL,
        headers={
            "X-Api-Key": _get_api_key(),
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        timeout=30.0,
    )


def _build_bracket_params(
    mapping: dict[str, list[str] | None],
    scalar: dict[str, Any],
) -> list[tuple[str, str]]:
    """Build a flat list of (key, value) pairs suitable for httpx `params=`.

    List values use bracket notation so Apollo receives e.g. person_titles[]=CEO.
    Scalar values (page, per_page) are passed through as strings.
    None values are skipped entirely.
    """
    params: list[tuple[str, str]] = []
    for key, values in mapping.items():
        if values:
            for v in values:
                params.append((f"{key}[]", v))
    for key, value in scalar.items():
        params.append((key, str(value)))
    return params


# ---------------------------------------------------------------------------
# Search (requires Apollo Basic plan or higher — returns 403 on free tier)
# ---------------------------------------------------------------------------


async def search_people(
    *,
    person_titles: list[str] | None = None,
    person_locations: list[str] | None = None,
    organization_keywords: list[str] | None = None,
    person_seniorities: list[str] | None = None,
    employee_ranges: list[str] | None = None,
    page: int = 1,
    per_page: int = 10,
) -> dict[str, Any]:
    """Search Apollo's people database.

    Requires Apollo Basic plan ($49/mo) or higher — returns 403 on free tier.
    Does NOT consume credits. Does NOT return email addresses.

    Apollo endpoint: POST /mixed_people/api_search (bracket query params)
    """
    params = _build_bracket_params(
        {
            "person_titles": person_titles,
            "person_locations": person_locations,
            "q_organization_keyword_tags": organization_keywords,
            "person_seniorities": person_seniorities,
            "organization_num_employees_ranges": employee_ranges,
        },
        {"page": page, "per_page": per_page},
    )
    async with _build_client() as client:
        response = await client.post("/mixed_people/api_search", params=params)
        response.raise_for_status()
        return response.json()


async def search_companies(
    *,
    keywords: list[str] | None = None,
    locations: list[str] | None = None,
    employee_ranges: list[str] | None = None,
    page: int = 1,
    per_page: int = 10,
) -> dict[str, Any]:
    """Search Apollo's company database.

    Requires Apollo Basic plan ($49/mo) or higher — returns 403 on free tier.
    Does NOT consume credits. Does NOT return email addresses.

    Apollo endpoint: POST /mixed_companies/api_search (bracket query params)

    Accepted employee_ranges: "1,10", "11,20", "21,50", "51,100", "101,200",
    "201,500", "501,1000", "1001,2000", "2001,5000", "5001,10000", "10001,".
    """
    params = _build_bracket_params(
        {
            "q_organization_keyword_tags": keywords,
            "organization_locations": locations,
            "organization_num_employees_ranges": employee_ranges,
        },
        {"page": page, "per_page": per_page},
    )
    async with _build_client() as client:
        response = await client.post("/mixed_companies/api_search", params=params)
        response.raise_for_status()
        return response.json()


# ---------------------------------------------------------------------------
# Enrichment (works on ALL Apollo plans including free)
# ---------------------------------------------------------------------------


async def enrich_person(
    *,
    first_name: str | None = None,
    last_name: str | None = None,
    email: str | None = None,
    linkedin_url: str | None = None,
    domain: str | None = None,
    organization_name: str | None = None,
    reveal_personal_emails: bool = False,
    reveal_phone_number: bool = False,
) -> dict[str, Any]:
    """Enrich a single person's contact data.

    Cost: 1 credit normally; 8 credits when reveal_phone_number=True.
    Returns verified work email, phone (optional), title, LinkedIn, seniority, etc.

    Apollo endpoint: POST /people/match
    Minimum viable input: email OR linkedin_url OR (first_name + last_name + domain).
    """
    payload: dict[str, Any] = {
        "reveal_personal_emails": reveal_personal_emails,
        "reveal_phone_number": reveal_phone_number,
    }
    if first_name:
        payload["first_name"] = first_name
    if last_name:
        payload["last_name"] = last_name
    if email:
        payload["email"] = email
    if linkedin_url:
        payload["linkedin_url"] = linkedin_url
    if domain:
        payload["domain"] = domain
    if organization_name:
        payload["organization_name"] = organization_name

    async with _build_client() as client:
        response = await client.post("/people/match", json=payload)
        response.raise_for_status()
        return response.json()


async def enrich_person_by_email(
    *,
    email: str,
    reveal_personal_emails: bool = False,
) -> dict[str, Any]:
    """Enrich a person using only their email address.

    Cost: 1 credit. Returns full profile including verified email, title,
    LinkedIn URL, company, and seniority.

    Apollo endpoint: POST /people/match
    """
    payload: dict[str, Any] = {
        "email": email,
        "reveal_personal_emails": reveal_personal_emails,
    }
    async with _build_client() as client:
        response = await client.post("/people/match", json=payload)
        response.raise_for_status()
        return response.json()


async def bulk_enrich_people(
    people: list[dict[str, str]],
    *,
    reveal_personal_emails: bool = False,
) -> dict[str, Any]:
    """Enrich up to 10 people in a single API call.

    Cost: 1 credit per successfully matched person.
    Each person dict should have at minimum:
      - first_name + last_name + domain  (or organization_name)
      OR
      - email

    Apollo endpoint: POST /people/bulk_match
    """
    if len(people) > 10:
        raise ValueError("Apollo bulk_match accepts at most 10 people per call.")

    payload: dict[str, Any] = {
        "details": people,
        "reveal_personal_emails": reveal_personal_emails,
    }
    async with _build_client() as client:
        response = await client.post("/people/bulk_match", json=payload)
        response.raise_for_status()
        return response.json()


async def enrich_company(*, domain: str) -> dict[str, Any]:
    """Enrich a company's full profile given its domain.

    Cost: 1 credit.
    Returns: employee count, industry, funding stage & amounts, revenue range,
    tech stack, LinkedIn, Twitter, Facebook, and more.

    Examples:
        enrich_company(domain="stripe.com")
        enrich_company(domain="openai.com")
        enrich_company(domain="notion.so")

    Apollo endpoint: GET /organizations/enrich?domain=<domain>
    """
    async with _build_client() as client:
        response = await client.get(
            "/organizations/enrich", params={"domain": domain}
        )
        response.raise_for_status()
        return response.json()
