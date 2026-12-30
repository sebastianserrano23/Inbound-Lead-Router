"""The data passed between steps. None always means "we don't know"."""

from dataclasses import dataclass, field


@dataclass
class Company:
    domain: str  # the domain Exa found, not the one from the email
    verified: bool  # is this the homepage of the email's domain?
    name: str | None = None
    employee_count: int | None = None
    description: str | None = None
    sources: list[str] = field(default_factory=list)


@dataclass
class Decision:
    status: str  # "routed" or "needs_review"
    owner: str
    reasons: list[str]
    score: int | None = None  # None when the lead went to review without a score


@dataclass
class Lead:
    email: str  # normalized: trimmed and lowercased
    domain: str
    last_name: str
    first_name: str | None = None
    company: Company | None = None  # filled in by enrich.py
    decision: Decision | None = None  # filled in by scoring.py

    @property
    def verified_company(self) -> Company | None:
        """The company, but only if we trust it. Use this to show or save company facts."""
        return self.company if self.company and self.company.verified else None
