"""Command line only: read arguments, call the other modules, print."""

import argparse
import os
import re
import sqlite3
import sys

from dotenv import load_dotenv

from router import config
from router.enrich import ExaError, find_company
from router.models import Lead
from router.scoring import decide, find_industry, is_free_email
from router.store import SQLiteStore

EMAIL_PATTERN = re.compile(r"[^@\s]+@([a-z0-9-]+(?:\.[a-z0-9-]+)+)")


def parse_lead(email: str, first: str | None, last: str) -> Lead:
    """Normalize the email and pull out its domain."""
    email = email.strip().lower()
    match = EMAIL_PATTERN.fullmatch(email)
    if not match:
        raise ValueError(f"not a valid email address: {email}")
    return Lead(email=email, domain=match.group(1), first_name=first, last_name=last)


def get_api_key() -> str:
    load_dotenv()
    api_key = os.environ.get("EXA_API_KEY")
    if not api_key:
        raise ValueError("EXA_API_KEY is not set. Copy .env.example to .env and add your key.")
    return api_key


def print_result(lead: Lead, saved: str) -> None:
    company = lead.verified_company
    decision = lead.decision
    if company:
        employees = "unknown" if company.employee_count is None else company.employee_count
        industry = find_industry(company.description)
        print(
            f"Company:  {company.name or 'unknown'} ({company.domain}), "
            f"{employees} employees, {industry[0] if industry else 'no target industry'}"
        )
    else:
        print(f"Company:  unknown ({lead.domain})")
    print(f"Score:    {'not scored' if decision.score is None else decision.score}")
    print(f"Status:   {decision.status}")
    print(f"Owner:    {decision.owner}")
    print(f"Why:      {'; '.join(decision.reasons)}")
    if lead.company:
        print(f"Sources:  {', '.join(lead.company.sources)}")
    print(f"Saved:    {saved}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="router")
    commands = parser.add_subparsers(dest="command", required=True)
    route = commands.add_parser("route", help="research and route one lead")
    route.add_argument("email")
    route.add_argument("--first")
    route.add_argument("--last", required=True, help="Salesforce requires a last name")
    route.add_argument("--dry-run", action="store_true", help="print only, save nothing")
    args = parser.parse_args()

    try:
        lead = parse_lead(args.email, args.first, args.last)
        # Free email domains say nothing about the company, so don't look them up.
        if not is_free_email(lead.domain):
            lead.company = find_company(lead.domain, get_api_key())
        lead.decision = decide(lead)
        # Saving is the last step, so any error above means nothing was saved.
        if args.dry_run:
            saved = "no (dry run)"
        else:
            saved = SQLiteStore(config.DATABASE_PATH).upsert(lead)
            if saved == "kept":
                saved = "no change (this lead was already routed, so the earlier result was kept)"
    except (ValueError, ExaError, sqlite3.Error) as error:
        sys.exit(f"Error: {error}\nNothing was saved. It is safe to run this lead again.")
    print_result(lead, saved)


if __name__ == "__main__":
    main()
