"""B2B Enrichment MCP — Hunter.io email intelligence + Apollo.io company data."""

from __future__ import annotations

from typing import Annotated, Literal

from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, Field

from apollo_mcp import apollo_client, hunter_client

mcp = FastMCP(
    name="b2b-enrichment-mcp",
    instructions=(
        "You have access to two B2B data sources: Hunter.io and Apollo.io.\n\n"
        "HUNTER.IO — best for email intelligence (works on free tier):\n"
        "  • hunter_find_email         — find one person's email by name + domain\n"
        "  • hunter_find_emails_by_domain — list all emails at a company\n"
        "  • hunter_verify_email       — check deliverability of any email\n"
        "  • hunter_count_emails       — count indexed emails for a domain (FREE)\n"
        "  • hunter_check_account      — show remaining Hunter credits (FREE)\n\n"
        "APOLLO.IO — best for company firmographics and person enrichment:\n"
        "  • enrich_company            — size, industry, funding, tech stack (free tier)\n"
        "  • enrich_person_by_email    — full person profile from email (1 credit)\n"
        "  • enrich_person             — full profile by name + domain/LinkedIn (1 credit)\n"
        "  • bulk_enrich_people        — enrich up to 10 people at once (1 credit each)\n"
        "  • search_people             — find people by title/location [Basic plan+]\n"
        "  • search_companies          — find companies by keyword/size [Basic plan+]\n\n"
        "Decision guide:\n"
        "  - Need emails for a domain? → hunter_find_emails_by_domain\n"
        "  - Need one person's email?  → hunter_find_email\n"
        "  - Need to verify an email?  → hunter_verify_email\n"
        "  - Need company intel?       → enrich_company (Apollo)\n"
        "  - Need full person profile? → enrich_person_by_email or enrich_person (Apollo)\n"
        "  - Need both email + company context? → combine Hunter + Apollo tools"
    ),
)


# ---------------------------------------------------------------------------
# Pydantic model for bulk Apollo enrichment
# ---------------------------------------------------------------------------


class PersonInput(BaseModel):
    """One person to enrich in a bulk_enrich_people call."""

    first_name: str = Field(description="Person's first name.")
    last_name: str = Field(description="Person's last name.")
    domain: str | None = Field(
        default=None,
        description="Employer domain, e.g. 'stripe.com'. Preferred over organization_name.",
    )
    organization_name: str | None = Field(
        default=None,
        description="Employer company name, e.g. 'Stripe'. Use domain when possible.",
    )
    email: str | None = Field(
        default=None,
        description="Known email address — improves match accuracy.",
    )


# ===========================================================================
# HUNTER.IO TOOLS
# ===========================================================================


@mcp.tool()
async def hunter_find_emails_by_domain(
    domain: Annotated[
        str,
        Field(description="Company domain to search, e.g. 'stripe.com'."),
    ],
    limit: Annotated[
        int,
        Field(default=10, ge=1, le=100, description="Max emails to return (1–100)."),
    ] = 10,
    department: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "Filter by department. Comma-separated values accepted. "
                "Options: executive, it, finance, management, sales, legal, "
                "support, hr, marketing, communication, education, design, "
                "health, operations."
            ),
        ),
    ] = None,
    email_type: Annotated[
        Literal["personal", "generic"] | None,
        Field(
            default=None,
            description=(
                "'personal' returns first.last@ style addresses only. "
                "'generic' returns info@, hello@ etc. Omit for all types."
            ),
        ),
    ] = None,
) -> dict:
    """[Hunter] Find all email addresses associated with a company domain.

    Best for: prospecting a whole company, building outreach lists, discovering
    team structure at a target account.
    Costs 1 Hunter request (monthly quota). Does NOT consume per-email credits.
    Returns emails with confidence scores, names, job titles, and LinkedIn URLs.
    Use hunter_count_emails first to gauge data availability for free.
    """
    return await hunter_client.domain_search(
        domain,
        limit=limit,
        department=department,
        type=email_type,
    )


@mcp.tool()
async def hunter_find_email(
    domain: Annotated[
        str,
        Field(
            description="Company domain where the person works, e.g. 'stripe.com'."
        ),
    ],
    first_name: Annotated[
        str,
        Field(description="Person's first name, e.g. 'Jane'."),
    ],
    last_name: Annotated[
        str,
        Field(description="Person's last name, e.g. 'Smith'."),
    ],
) -> dict:
    """[Hunter] Find the most likely work email address for a specific person.

    Best for: finding a contact email when you know the person's name and employer.
    Costs 1 Hunter finder credit.
    Returns the guessed email with a confidence score (0–100), sources, and
    verification status. A score above 70 is generally reliable for outreach.
    """
    return await hunter_client.email_finder(domain, first_name, last_name)


@mcp.tool()
async def hunter_verify_email(
    email: Annotated[
        str,
        Field(description="Email address to verify, e.g. 'jane@stripe.com'."),
    ],
) -> dict:
    """[Hunter] Verify the deliverability of an email address.

    Best for: cleaning a lead list before sending outreach, validating emails
    found by other tools, reducing bounce rates.
    Costs 1 Hunter verification credit.
    Returns status: 'valid' | 'invalid' | 'accept_all' | 'webmail' | 'unknown',
    plus SMTP and MX record check details. Only send to 'valid' addresses.
    """
    return await hunter_client.email_verifier(email)


@mcp.tool()
async def hunter_count_emails(
    domain: Annotated[
        str,
        Field(
            description="Company domain to count emails for, e.g. 'stripe.com'."
        ),
    ],
) -> dict:
    """[Hunter] Count how many email addresses Hunter has indexed for a domain.

    Best for: quickly checking data availability before spending credits on a
    full domain search. Run this first when exploring a new target company.
    FREE — does not consume any credits or quota.
    Returns total email count broken down by department and seniority.
    """
    return await hunter_client.email_count(domain)


@mcp.tool()
async def hunter_check_account() -> dict:
    """[Hunter] Return Hunter.io account info including remaining credits.

    Best for: checking how many finder and verifier credits remain before
    running a large enrichment batch.
    FREE — does not consume any credits.
    Returns plan name, monthly quota, requests used, and credits remaining.
    """
    return await hunter_client.account_info()


# ===========================================================================
# APOLLO.IO TOOLS — ENRICHMENT (all plans including free)
# ===========================================================================


@mcp.tool()
async def enrich_person_by_email(
    email: Annotated[
        str,
        Field(description="Work or personal email address, e.g. 'jane@stripe.com'."),
    ],
    reveal_personal_emails: Annotated[
        bool,
        Field(
            default=False,
            description=(
                "If True, also attempt to return personal (non-work) email addresses. "
                "Requires a paid Apollo plan."
            ),
        ),
    ] = False,
) -> dict:
    """[Apollo] Enrich a person's full B2B profile using only their email address.

    Best for: the most common lead-gen workflow — you have an email (e.g. from
    Hunter) and want the full profile: job title, seniority, LinkedIn, company,
    and phone. Fastest and most reliable Apollo enrichment path.
    Costs 1 Apollo credit. Works on free Apollo plan.
    """
    return await apollo_client.enrich_person_by_email(
        email=email,
        reveal_personal_emails=reveal_personal_emails,
    )


@mcp.tool()
async def enrich_person(
    first_name: Annotated[
        str,
        Field(description="Person's first name, e.g. 'Jane'."),
    ],
    last_name: Annotated[
        str,
        Field(description="Person's last name, e.g. 'Smith'."),
    ],
    domain: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "Employer domain, e.g. 'stripe.com'. "
                "Strongly recommended — significantly improves match accuracy."
            ),
        ),
    ] = None,
    organization_name: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "Employer company name, e.g. 'Stripe'. "
                "Use domain instead when possible."
            ),
        ),
    ] = None,
    email: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "Known email to assist matching. "
                "If you only have an email, use enrich_person_by_email instead."
            ),
        ),
    ] = None,
    linkedin_url: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "LinkedIn profile URL, e.g. 'https://linkedin.com/in/janesmith'. "
                "Can be used as the sole identifier."
            ),
        ),
    ] = None,
    reveal_personal_emails: Annotated[
        bool,
        Field(
            default=False,
            description=(
                "If True, attempt to return personal (non-work) email addresses. "
                "Requires a paid Apollo plan."
            ),
        ),
    ] = False,
    reveal_phone_number: Annotated[
        bool,
        Field(
            default=False,
            description=(
                "If True, attempt to return a direct phone number. "
                "Costs 8 credits instead of 1. Requires a paid Apollo plan."
            ),
        ),
    ] = False,
) -> dict:
    """[Apollo] Enrich a person's B2B profile by name and at least one identifier.

    Best for: enriching a contact when you have name + employer but no email yet
    (consider using hunter_find_email first — it may be cheaper).
    Costs 1 Apollo credit normally; 8 credits with reveal_phone_number=True.
    Provide at least one of: domain, organization_name, email, or linkedin_url.
    """
    return await apollo_client.enrich_person(
        first_name=first_name,
        last_name=last_name,
        domain=domain,
        organization_name=organization_name,
        email=email,
        linkedin_url=linkedin_url,
        reveal_personal_emails=reveal_personal_emails,
        reveal_phone_number=reveal_phone_number,
    )


@mcp.tool()
async def bulk_enrich_people(
    people: Annotated[
        list[PersonInput],
        Field(
            description=(
                "List of people to enrich — maximum 10 per call. "
                "Each person needs: first_name + last_name + domain "
                "(or organization_name), OR just an email address."
            ),
            max_length=10,
        ),
    ],
    reveal_personal_emails: Annotated[
        bool,
        Field(
            default=False,
            description=(
                "If True, attempt to return personal email addresses for all people. "
                "Requires a paid Apollo plan."
            ),
        ),
    ] = False,
) -> dict:
    """[Apollo] Enrich up to 10 people in a single API call.

    Best for: enriching a batch of contacts at once — faster than looping over
    enrich_person and uses the same total credits (1 per matched person).
    Works on free Apollo plan.
    """
    people_dicts = [p.model_dump(exclude_none=True) for p in people]
    return await apollo_client.bulk_enrich_people(
        people_dicts,
        reveal_personal_emails=reveal_personal_emails,
    )


@mcp.tool()
async def enrich_company(
    domain: Annotated[
        str,
        Field(
            description=(
                "Company website domain, e.g. 'stripe.com' or 'openai.com'. "
                "Do not include 'https://' or 'www.'."
            )
        ),
    ],
) -> dict:
    """[Apollo] Enrich a company's full firmographic profile by domain.

    Best for: company intelligence that Hunter doesn't provide — headcount,
    revenue range, funding stage, investors, tech stack, industry, and social links.
    Use this alongside Hunter email tools for a complete company + contacts picture.
    Costs 1 Apollo credit. Works on free Apollo plan.
    Returns: legal name, employee count, revenue range, industry, founding year,
    funding stage and total raised, tech stack, LinkedIn, Twitter, website.
    Examples: stripe.com, openai.com, notion.so, figma.com
    """
    return await apollo_client.enrich_company(domain=domain)


# ===========================================================================
# APOLLO.IO TOOLS — SEARCH (requires Apollo Basic plan $49/mo or higher)
# ===========================================================================


@mcp.tool()
async def search_people(
    person_titles: Annotated[
        list[str] | None,
        Field(
            default=None,
            description=(
                "Job titles to filter by, e.g. ['CEO', 'Head of Marketing']. "
                "Omit to search all titles."
            ),
        ),
    ] = None,
    person_locations: Annotated[
        list[str] | None,
        Field(
            default=None,
            description=(
                "Locations to filter by, e.g. ['New York, NY', 'United States']. "
                "Omit to search all locations."
            ),
        ),
    ] = None,
    organization_keywords: Annotated[
        list[str] | None,
        Field(
            default=None,
            description=(
                "Keyword tags for the person's organisation, "
                "e.g. ['SaaS', 'fintech']. Omit to search across all companies."
            ),
        ),
    ] = None,
    person_seniorities: Annotated[
        list[str] | None,
        Field(
            default=None,
            description=(
                "Seniority levels to filter by, "
                "e.g. ['senior', 'manager', 'director', 'vp', 'c_suite']. "
                "Omit to include all levels."
            ),
        ),
    ] = None,
    employee_ranges: Annotated[
        list[str] | None,
        Field(
            default=None,
            description=(
                "Filter by the person's company headcount, "
                "e.g. ['1,10', '11,50', '51,200']. "
                "Use '10001,' for 10 001+ employees."
            ),
        ),
    ] = None,
    page: Annotated[
        int,
        Field(default=1, ge=1, description="Result page number (1-based)."),
    ] = 1,
) -> dict:
    """[Apollo] Search Apollo's people database by title, location, or seniority.

    REQUIRES Apollo Basic plan ($49/mo) or higher — returns HTTP 403 on the
    free tier. Does NOT consume credits. Does NOT return email addresses.
    To get emails for results, use hunter_find_email or enrich_person (1 credit each).
    """
    return await apollo_client.search_people(
        person_titles=person_titles,
        person_locations=person_locations,
        organization_keywords=organization_keywords,
        person_seniorities=person_seniorities,
        employee_ranges=employee_ranges,
        page=page,
    )


@mcp.tool()
async def search_companies(
    keywords: Annotated[
        list[str] | None,
        Field(
            default=None,
            description=(
                "Industry / keyword tags to filter by, "
                "e.g. ['SaaS', 'artificial intelligence']."
            ),
        ),
    ] = None,
    locations: Annotated[
        list[str] | None,
        Field(
            default=None,
            description=(
                "HQ locations to filter by, e.g. ['San Francisco, CA', 'Europe']."
            ),
        ),
    ] = None,
    employee_ranges: Annotated[
        list[str] | None,
        Field(
            default=None,
            description=(
                "Employee count ranges, e.g. ['1,10', '11,50', '51,200']. "
                "Use '10001,' for 10 001+ employees."
            ),
        ),
    ] = None,
    page: Annotated[
        int,
        Field(default=1, ge=1, description="Result page number (1-based)."),
    ] = 1,
) -> dict:
    """[Apollo] Search Apollo's company database by keyword, location, or headcount.

    REQUIRES Apollo Basic plan ($49/mo) or higher — returns HTTP 403 on the
    free tier. Does NOT consume credits. Does NOT return email addresses.
    To get contacts from results, use hunter_find_emails_by_domain (Hunter) or
    enrich_company (Apollo) for firmographic details (1 credit each).
    """
    return await apollo_client.search_companies(
        keywords=keywords,
        locations=locations,
        employee_ranges=employee_ranges,
        page=page,
    )


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main() -> None:
    """Run the MCP server over stdio (default transport for Claude / Cursor)."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
