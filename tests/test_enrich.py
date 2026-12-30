from unittest.mock import patch

import httpx
import pytest

from router.enrich import ExaError, find_company, is_homepage_of


@pytest.mark.parametrize(
    "url, email_domain, expected",
    [
        ("https://acme.com", "acme.com", True),
        ("https://www.acme.com/", "acme.com", True),
        ("https://acme.com/", "eu.acme.com", True),  # email from a subdomain
        ("https://jobs.acme.com/", "acme.com", False),  # part of the company
        ("https://acme.com/labs", "acme.com", False),  # part of the company
        ("https://notacme.com/", "acme.com", False),
        ("https://acme.io/", "acme.com", False),
    ],
)
def test_is_homepage_of(url, email_domain, expected):
    assert is_homepage_of(url, email_domain) is expected


def ok(*results):
    return httpx.Response(200, json={"results": list(results)})


def run(*replies):
    """Run find_company("acme.com") with Exa giving these replies, one per call.

    Returns the company, the fake httpx.post and the list of waits.
    """
    with (
        patch("router.enrich.httpx.post", side_effect=replies) as post,
        patch("router.enrich.time.sleep") as sleep,
    ):
        company = find_company("acme.com", "fake-key")
    return company, post, [call.args[0] for call in sleep.call_args_list]


def test_reads_company_facts_from_the_homepage_result():
    facts = {"name": "Acme", "description": "Software.", "workforce": {"total": 420}}
    homepage = {
        "url": "https://acme.com/",
        "entities": [{"type": "company", "properties": facts}],
    }
    company, _, _ = run(ok({"url": "https://jobs.acme.com/"}, homepage))
    assert company.verified
    assert (company.name, company.description, company.employee_count) == ("Acme", "Software.", 420)


def test_missing_company_data_stays_none():
    company, _, _ = run(ok({"url": "https://acme.com/"}))
    assert (company.name, company.employee_count, company.description) == (None, None, None)


def test_null_facts_stay_none():
    facts = {"name": "Acme", "description": None, "workforce": None}
    entities = [{"type": "company", "properties": facts}]
    company, _, _ = run(ok({"url": "https://acme.com/", "entities": entities}))
    assert (company.name, company.description, company.employee_count) == ("Acme", None, None)


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, text="<html>not JSON</html>"),
        httpx.Response(200, json={}),  # no "results"
        ok({"title": "no url"}),
        ok({"url": "https://acme.com/", "entities": [{"type": "company"}]}),  # no "properties"
        ok({"url": "https://acme.com/", "entities": [
            {"type": "company", "properties": {"name": "Acme", "description": "Software."}}
        ]}),  # no "workforce"
    ],
)
def test_unexpected_response_format_raises_exa_error(response):
    with pytest.raises(ExaError, match="expected format"):
        run(response)


def test_no_homepage_is_not_verified():
    company, _, _ = run(ok({"url": "https://acme.com/labs"}))
    assert company.verified is False


def test_no_results():
    company, _, _ = run(ok())
    assert company is None


@pytest.mark.parametrize(
    "failure", [httpx.ReadTimeout("slow"), httpx.Response(429), httpx.Response(503)]
)
def test_retries_then_succeeds(failure):
    company, post, waits = run(failure, failure, ok({"url": "https://acme.com/"}))
    assert company.verified
    assert post.call_count == 3
    assert waits == [1, 2]


@pytest.mark.parametrize("status, message", [(401, "API key"), (400, "refused")])
def test_does_not_retry_permanent_errors(status, message):
    # Only one reply is available, so a retry would fail with a different error.
    with pytest.raises(ExaError, match=message):
        run(httpx.Response(status))
