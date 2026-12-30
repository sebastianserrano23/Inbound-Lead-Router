"""Save leads. Every store has one method: upsert(lead).

It returns "created", "updated" or "kept". "kept" means nothing was written,
because a needs_review result must not replace a lead that was already routed.
"""

import hashlib
import sqlite3

from router.models import Lead
from router.scoring import find_industry

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS leads (
    key            TEXT PRIMARY KEY,
    email          TEXT NOT NULL,
    first_name     TEXT,
    last_name      TEXT NOT NULL,
    company        TEXT,
    domain         TEXT NOT NULL,
    employee_count INTEGER,
    industry       TEXT,
    score          INTEGER,
    status         TEXT NOT NULL,
    owner          TEXT NOT NULL,
    reasons        TEXT NOT NULL,
    sources        TEXT,
    created_at     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
)
"""

# "excluded" is SQLite's name for the new row that hit an existing key.
UPSERT = """
INSERT INTO leads (key, email, first_name, last_name, company, domain,
                   employee_count, industry, score, status, owner, reasons, sources)
VALUES (:key, :email, :first_name, :last_name, :company, :domain,
        :employee_count, :industry, :score, :status, :owner, :reasons, :sources)
ON CONFLICT (key) DO UPDATE SET
    first_name     = COALESCE(excluded.first_name, first_name),  -- keep the old one if not given
    last_name      = excluded.last_name,
    company        = excluded.company,
    employee_count = excluded.employee_count,
    industry       = excluded.industry,
    score          = excluded.score,
    status         = excluded.status,
    owner          = excluded.owner,
    reasons        = excluded.reasons,
    sources        = excluded.sources,
    updated_at     = CURRENT_TIMESTAMP
"""


def lead_key(email: str) -> str:
    """The unique key for a lead: the SHA-256 hash of its normalized email."""
    return hashlib.sha256(email.encode()).hexdigest()


class SQLiteStore:
    def __init__(self, path: str):
        self.path = path

    def upsert(self, lead: Lead) -> str:
        company = lead.verified_company
        industry = find_industry(company.description) if company else None
        row = {
            "key": lead_key(lead.email),
            "email": lead.email,
            "first_name": lead.first_name,
            "last_name": lead.last_name,
            "company": company.name if company else None,
            "domain": lead.domain,
            "employee_count": company.employee_count if company else None,
            "industry": industry[0] if industry else None,
            "score": lead.decision.score,
            "status": lead.decision.status,
            "owner": lead.decision.owner,
            "reasons": "; ".join(lead.decision.reasons),
            "sources": ", ".join(lead.company.sources) if lead.company else None,
        }
        connection = sqlite3.connect(self.path)
        try:
            with connection:  # commits on success, rolls back on error
                connection.execute(CREATE_TABLE)
                existing = connection.execute(
                    "SELECT status FROM leads WHERE key = ?", (row["key"],)
                ).fetchone()
                if existing == ("routed",) and row["status"] == "needs_review":
                    return "kept"
                connection.execute(UPSERT, row)
        finally:
            connection.close()
        return "updated" if existing else "created"
