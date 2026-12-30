"""The whole flow, with Exa mocked and a temporary database."""

import sqlite3
import sys
from unittest.mock import patch

import httpx
import pytest

from router import config
from router.__main__ import main

ACME = {
    "url": "https://acme.com/",
    "entities": [
        {
            "type": "company",
            "properties": {
                "name": "Acme",
                "description": "We make software.",
                "workforce": {"total": 420},
            },
        }
    ],
}


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "test.db"
    monkeypatch.setattr(config, "DATABASE_PATH", str(path))
    monkeypatch.setenv("EXA_API_KEY", "fake-key")
    return path


def route(monkeypatch, *args, exa):
    """Run the command. exa is what the fake httpx.post returns or raises."""
    monkeypatch.setattr(sys, "argv", ["router", "route", *args])
    with (
        patch("router.enrich.httpx.post", side_effect=exa) as post,
        patch("router.enrich.time.sleep"),
    ):
        try:
            main()
        finally:
            route.calls = post.call_count


def found_acme(*args, **kwargs):
    return httpx.Response(200, json={"results": [ACME]})


def rows(db):
    connection = sqlite3.connect(db)
    connection.row_factory = sqlite3.Row
    result = connection.execute("SELECT * FROM leads").fetchall()
    connection.close()
    return result


def test_same_email_with_different_capitals_gives_one_record(db, monkeypatch, capsys):
    route(monkeypatch, "jane@acme.com", "--first", "Jane", "--last", "Doe", exa=found_acme)
    assert "Saved:    created" in capsys.readouterr().out
    route(monkeypatch, " Jane@ACME.com ", "--last", "Smith", exa=found_acme)
    assert "Saved:    updated" in capsys.readouterr().out

    [row] = rows(db)
    assert row["email"] == "jane@acme.com"
    assert (row["first_name"], row["last_name"]) == ("Jane", "Smith")
    assert (row["company"], row["score"], row["owner"]) == ("Acme", 80, "enterprise_rep")


def test_free_email_goes_to_review_and_never_calls_exa(db, monkeypatch):
    route(monkeypatch, "Jane@Gmail.com", "--last", "Doe", exa=found_acme)
    assert route.calls == 0
    [row] = rows(db)
    assert (row["status"], row["owner"]) == ("needs_review", "review_queue")
    assert row["score"] is None


def found_nothing(*args, **kwargs):
    return httpx.Response(200, json={"results": []})


def test_needs_review_does_not_overwrite_a_routed_lead(db, monkeypatch, capsys):
    route(monkeypatch, "jane@acme.com", "--last", "Doe", exa=found_acme)
    before = tuple(rows(db)[0])
    capsys.readouterr()

    route(monkeypatch, "jane@acme.com", "--last", "Doe", exa=found_nothing)
    assert "Saved:    no change (this lead was already routed" in capsys.readouterr().out
    assert [tuple(row) for row in rows(db)] == [before]


def test_routed_replaces_needs_review(db, monkeypatch, capsys):
    route(monkeypatch, "jane@acme.com", "--last", "Doe", exa=found_nothing)
    route(monkeypatch, "jane@acme.com", "--last", "Doe", exa=found_acme)
    assert "Saved:    updated" in capsys.readouterr().out
    assert rows(db)[0]["status"] == "routed"


def test_nothing_found_is_saved_for_review(db, monkeypatch):
    route(monkeypatch, "jane@acme.com", "--last", "Doe", exa=found_nothing)
    [row] = rows(db)
    assert row["status"] == "needs_review"


def test_unverified_company_facts_are_not_saved(db, monkeypatch):
    route(monkeypatch, "jane@other.com", "--last", "Doe", exa=found_acme)
    [row] = rows(db)
    assert row["status"] == "needs_review"
    assert (row["company"], row["employee_count"]) == (None, None)


def test_exa_timeout_saves_nothing(db, monkeypatch):
    with pytest.raises(SystemExit, match="Nothing was saved"):
        route(monkeypatch, "jane@acme.com", "--last", "Doe", exa=httpx.ReadTimeout("slow"))
    assert route.calls == 4  # the first try and 3 retries
    assert not db.exists()


def test_dry_run_saves_nothing(db, monkeypatch, capsys):
    route(monkeypatch, "jane@acme.com", "--last", "Doe", "--dry-run", exa=found_acme)
    assert "Owner:    enterprise_rep" in capsys.readouterr().out
    assert not db.exists()
