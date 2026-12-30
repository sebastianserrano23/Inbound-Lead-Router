"""Decide who gets a lead. Pure functions: no network, no files."""

import re

from router import config
from router.models import Company, Decision, Lead


def is_free_email(domain: str) -> bool:
    return domain in config.FREE_EMAIL_DOMAINS


def find_industry(description: str | None) -> tuple[str, str] | None:
    """Return (industry, keyword that matched), or None if nothing matched."""
    for industry, keywords in config.TARGET_INDUSTRIES.items():
        for keyword in keywords:
            # \b is a word boundary, so "ai" does not match inside "said".
            if re.search(rf"\b{re.escape(keyword)}\b", description or "", re.IGNORECASE):
                return industry, keyword
    return None


def review_reason(lead: Lead) -> str | None:
    """Return why a person must look at this lead, or None if it can be scored."""
    if is_free_email(lead.domain):
        return f"{lead.domain} is a free email provider, so the company is unknown"
    company = lead.company
    if company is None:
        return f"Exa found no company for {lead.domain}"
    if not company.verified:
        return f"no result was the homepage of {lead.domain}; closest was {company.sources[0]}"
    if company.employee_count is None:
        return "employee count is missing"
    return None


def score_company(company: Company) -> tuple[int, list[str]]:
    """Return the score and a reason for each part of it."""
    score = 0
    reasons = []

    if company.employee_count >= config.LARGE_COMPANY_EMPLOYEES:
        score += config.LARGE_COMPANY_POINTS
        reasons.append(
            f"+{config.LARGE_COMPANY_POINTS} has {config.LARGE_COMPANY_EMPLOYEES}+ employees"
        )
    elif company.employee_count >= config.MEDIUM_COMPANY_EMPLOYEES:
        score += config.MEDIUM_COMPANY_POINTS
        reasons.append(
            f"+{config.MEDIUM_COMPANY_POINTS} has {config.MEDIUM_COMPANY_EMPLOYEES}-"
            f"{config.LARGE_COMPANY_EMPLOYEES - 1} employees"
        )
    else:
        reasons.append(
            f"+0 has under {config.MEDIUM_COMPANY_EMPLOYEES} employees, "
            "which always goes to self_serve"
        )

    match = find_industry(company.description)
    if match:
        industry, keyword = match
        score += config.TARGET_INDUSTRY_POINTS
        reasons.append(
            f'+{config.TARGET_INDUSTRY_POINTS} target industry: {industry} '
            f'(description says "{keyword}")'
        )
    elif company.description:
        reasons.append("+0 no target industry keyword in description")
    else:
        reasons.append("+0 industry unknown: no description")

    return score, reasons


def choose_owner(score: int, employee_count: int) -> str:
    if employee_count < config.MEDIUM_COMPANY_EMPLOYEES:
        return "self_serve"  # too small for a rep, whatever the score
    if score >= config.ENTERPRISE_MIN_SCORE and employee_count >= config.LARGE_COMPANY_EMPLOYEES:
        return "enterprise_rep"
    if score >= config.MIDMARKET_MIN_SCORE:
        return "midmarket_rep"
    return "self_serve"


def decide(lead: Lead) -> Decision:
    problem = review_reason(lead)
    if problem:
        return Decision(status="needs_review", owner="review_queue", reasons=[problem])

    company = lead.company
    score, reasons = score_company(company)
    if company.domain != lead.domain:
        reasons.append(f"note: company data is from {company.domain}, not {lead.domain}")
    owner = choose_owner(score, company.employee_count)
    return Decision(status="routed", owner=owner, score=score, reasons=reasons)
