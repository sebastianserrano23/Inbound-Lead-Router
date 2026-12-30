"""Business rules. Change values here; no other file needs to change."""

# Company size
LARGE_COMPANY_EMPLOYEES = 200
LARGE_COMPANY_POINTS = 40
MEDIUM_COMPANY_EMPLOYEES = 50  # smaller companies always go to self_serve
MEDIUM_COMPANY_POINTS = 25

# Target industries. A company is in an industry if its description contains
# one of these words or phrases. Capitalization is ignored and only whole words
# count, so "ai" does not match "said". The first industry that matches wins.
TARGET_INDUSTRY_POINTS = 40
TARGET_INDUSTRIES = {
    "fintech": ["fintech", "accept payments", "payment processing", "expense management"],
    "sales tools": ["sales software", "sales platform", "crm", "go-to-market", "prospecting"],
    "AI": ["ai", "artificial intelligence", "machine learning"],
    "software": ["software", "saas"],
}

# Lowest score for each owner
ENTERPRISE_MIN_SCORE = 65  # also needs LARGE_COMPANY_EMPLOYEES
MIDMARKET_MIN_SCORE = 40

# Personal email providers. These leads go to review without a company lookup.
FREE_EMAIL_DOMAINS = {
    "gmail.com", "googlemail.com",
    "outlook.com", "hotmail.com", "live.com", "msn.com",
    "yahoo.com", "ymail.com",
    "icloud.com", "me.com", "mac.com",
    "aol.com", "proton.me", "protonmail.com", "gmx.com", "mail.com", "zoho.com",
}

# Where leads are saved
DATABASE_PATH = "leads.db"
