"""Look up a company with Exa and check that it is the right one."""

import time
from urllib.parse import urlparse

import httpx

from router.models import Company

SEARCH_URL = "https://api.exa.ai/search"
TIMEOUT_SECONDS = 30
RETRY_WAITS = [1, 2, 4]  # seconds to wait before each of the 3 retries


class ExaError(Exception):
    """Exa could not answer. This is different from Exa finding nothing."""


def find_company(email_domain: str, api_key: str) -> Company | None:
    """Return the company for this domain, or None if Exa found nothing.

    If no result can be verified, return the top one with verified=False
    so the caller can show what was rejected.
    """
    response = search_exa(email_domain, api_key)
    try:
        companies = [to_company(result, email_domain) for result in response.json()["results"]]
    except (KeyError, TypeError, AttributeError, ValueError) as error:
        # A field is missing, has the wrong type, or the reply isn't JSON at all.
        raise ExaError(
            f"Exa's response was not in the expected format ({type(error).__name__}: {error})."
        ) from error
    for company in companies:
        if company.verified:
            return company
    return companies[0] if companies else None


def search_exa(query: str, api_key: str) -> httpx.Response:
    """Call Exa. Retry problems that may go away; fail right away on the rest."""
    for wait in [*RETRY_WAITS, None]:  # None marks the last attempt
        try:
            response = httpx.post(
                SEARCH_URL,
                headers={"x-api-key": api_key},
                json={"query": query, "category": "company", "numResults": 5},
                timeout=TIMEOUT_SECONDS,
            )
        except httpx.TransportError as error:  # timeouts and connection failures
            problem = type(error).__name__
        else:
            if response.status_code == 200:
                return response
            if response.status_code == 401:
                raise ExaError("Exa rejected the API key. Check EXA_API_KEY in .env.")
            problem = f"status {response.status_code}"
            if response.status_code != 429 and response.status_code < 500:
                raise ExaError(f"Exa refused the request ({problem}): {response.text}")
        if wait is not None:
            time.sleep(wait)
    raise ExaError(f"Exa is unavailable after {len(RETRY_WAITS)} retries ({problem}).")


def is_homepage_of(url: str, email_domain: str) -> bool:
    """True if the URL is the homepage of the email's domain or of its parent domain.

    For jane@acme.com:     acme.com is trusted; jobs.acme.com and acme.com/labs are not.
    For jane@eu.acme.com:  both eu.acme.com and acme.com are trusted.
    """
    parts = urlparse(url)
    site_domain = get_domain(url)
    # The leading dot matters: "notacme.com" ends with "acme.com" but not ".acme.com".
    domain_ok = email_domain == site_domain or email_domain.endswith("." + site_domain)
    return bool(site_domain) and domain_ok and parts.path in ("", "/")


def get_domain(url: str) -> str:
    return (urlparse(url).hostname or "").removeprefix("www.")


def to_company(result: dict, email_domain: str) -> Company:
    """Convert one Exa result.

    Exa sends null for facts it doesn't know, and those stay None. A field that
    is absent means the format changed, so ["name"] is used, not .get("name").
    """
    url = result["url"]
    company = Company(
        domain=get_domain(url),
        verified=is_homepage_of(url, email_domain),
        sources=[url],
    )
    for entity in result.get("entities") or []:
        if entity["type"] == "company":
            facts = entity["properties"]
            company.name = facts["name"]
            company.description = facts["description"]
            if facts["workforce"] is not None:
                company.employee_count = facts["workforce"]["total"]
            break
    # Exa has no industry field. scoring.py works it out from the description.
    return company
