# Inbound Lead Router

Give it a work email. It researches the company with Exa, scores the lead,
picks an owner and saves the result to SQLite without creating duplicates.

## Setup

```
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env    # then add your key from https://dashboard.exa.ai/api-keys
```

## Usage

```
python -m router route jane@stripe.com --first Jane --last Doe
python -m router route jane@stripe.com --last Doe --dry-run   # print only, save nothing
```

Leads are saved in `leads.db`. To see them:

```
sqlite3 -header -column leads.db "SELECT email, company, score, status, owner FROM leads"
```

Points, keywords, thresholds and free email providers are in `router/config.py`.

## Tests

```
python -m pytest
```

Exa is mocked, so tests make no network calls.

## Design choices

- **Only a homepage is trusted.** Exa can return a jobs site or a division with
  a much smaller employee count. For `jane@acme.com`, only the `acme.com`
  homepage counts; anything else goes to a person.
- **Plain rules, no LLM.** Every point has a reason you can read.
- **Industry comes from keywords in the description**, because Exa's company
  data has no industry field.
- **Missing data stays missing.** No employee count means review, not zero.
- **Under 50 employees always goes to `self_serve`**, even in a target industry.
  The score is still shown, and the reasons say why.
- **A review result never replaces a routed one.** Exa's results vary between runs,
  so a rerun that comes back `needs_review` leaves the routed lead untouched, and
  the output says so. A routed result does replace an earlier review.
- **"Found nothing" and "Exa is down" are different.** Finding nothing is saved
  for review. If Exa is down, it retries 3 times (after 1, 2 and 4 seconds), then
  exits and saves nothing. A bad API key fails right away.
- **A changed response format is an error, not missing data.** Exa sends `null` for
  facts it doesn't know, and those stay missing. If an expected field is absent, the
  tool exits with an error and saves nothing.
- **`httpx` instead of `exa-py`.** The SDK raises the same error type for a bad key
  and a rate limit. With `httpx` the code can check the status code.
- **The key is a hash of the normalized email**, so the same person is never
  saved twice, and Salesforce URLs won't contain an email address.

## Known gaps

- Keywords can miss a company, or match one that only mentions "AI".
- Exa's employee counts are estimates and can be wrong even for the right company.
- Real companies go to review when Exa doesn't return their homepage.
- For an email on a shared domain (`joe.example-host.com`), the host's homepage
  would be trusted.
- A routed lead stays routed even if a later run finds a real reason to review it.
- One badly formatted Exa result fails the whole lookup, even if the others are fine.
- `category: "company"` is marked legacy in Exa's docs, though it still works.
- The free email list is short.

## Next

Web page, Slack alerts, LLM scoring, hosting, bulk import, real Salesforce
owner assignment.
