import pytest

from router.models import Company, Lead
from router.scoring import decide, find_industry


def decide_for(company, email_domain="acme.com"):
    lead = Lead(email=f"jane@{email_domain}", domain=email_domain, last_name="Doe", company=company)
    return decide(lead)


def make_company(employees, description="We make software.", domain="acme.com", verified=True):
    return Company(
        domain=domain,
        verified=verified,
        sources=[f"https://{domain}/"],
        name="Acme",
        employee_count=employees,
        description=description,
    )


@pytest.mark.parametrize(
    "employees, score, owner",
    [
        (49, 40, "self_serve"),  # 40 points, but under 50 is always self_serve
        (50, 65, "midmarket_rep"),  # 65 points, but too small for enterprise
        (199, 65, "midmarket_rep"),
        (200, 80, "enterprise_rep"),
    ],
)
def test_size_boundaries_in_target_industry(employees, score, owner):
    decision = decide_for(make_company(employees))
    assert (decision.status, decision.score, decision.owner) == ("routed", score, owner)


@pytest.mark.parametrize(
    "employees, score, owner",
    [
        (49, 0, "self_serve"),
        (50, 25, "self_serve"),
        (199, 25, "self_serve"),
        (200, 40, "midmarket_rep"),
    ],
)
def test_size_boundaries_outside_target_industry(employees, score, owner):
    decision = decide_for(make_company(employees, description="We make sandwiches."))
    assert (decision.status, decision.score, decision.owner) == ("routed", score, owner)


@pytest.mark.parametrize(
    "company, reason",
    [
        (None, "found no company"),
        (make_company(500, domain="other.com", verified=False), "closest was https://other.com/"),
        (make_company(None), "employee count is missing"),
    ],
)
def test_goes_to_review(company, reason):
    decision = decide_for(company)
    assert (decision.status, decision.owner) == ("needs_review", "review_queue")
    assert decision.score is None  # missing data is never turned into a zero
    assert reason in decision.reasons[0]


def test_reasons_explain_the_score():
    assert decide_for(make_company(200)).reasons == [
        "+40 has 200+ employees",
        '+40 target industry: software (description says "software")',
    ]


def test_reasons_explain_why_a_small_company_is_self_serve():
    decision = decide_for(make_company(49))
    assert "+0 has under 50 employees, which always goes to self_serve" in decision.reasons


def test_reasons_say_when_data_came_from_the_parent_domain():
    decision = decide_for(make_company(200), email_domain="eu.acme.com")
    assert "company data is from acme.com, not eu.acme.com" in decision.reasons[-1]


@pytest.mark.parametrize(
    "description, expected",
    [
        ("Businesses use us to Accept Payments.", ("fintech", "accept payments")),
        ("An AI research company.", ("AI", "ai")),
        ("She said the chairs are fair.", None),  # "ai" inside other words
        (None, None),
    ],
)
def test_find_industry(description, expected):
    assert find_industry(description) == expected
