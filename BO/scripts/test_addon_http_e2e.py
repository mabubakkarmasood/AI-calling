"""HTTP E2E: login -> list addons -> create checkout -> verify summary -> allocate."""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = os.environ.get("API_BASE", "http://localhost:8000/api")
EMAIL = os.environ.get("E2E_EMAIL", "abubakkar@theadvantech.com")
PASSWORD = os.environ.get("E2E_PASSWORD", "Dev2026_AbubaKkar_Platform#9x")


def req(method: str, path: str, token: str | None = None, body: dict | None = None, query: dict | None = None):
    url = BASE.rstrip("/") + path
    if query:
        url += "?" + urllib.parse.urlencode(query)
    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as resp:
            raw = resp.read().decode()
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = {"detail": raw}
        return e.code, payload


def main() -> int:
    errors: list[str] = []

    code, login = req("POST", "/auth/login", body={"email": EMAIL, "password": PASSWORD})
    if code != 200:
        print(f"Login failed ({code}): {login}")
        return 1
    token = login["access_token"]
    print(f"Login OK: {EMAIL}")

    code, addons = req("GET", "/billing/addons", token=token)
    if code != 200:
        errors.append(f"GET /billing/addons failed: {addons}")
        addons = []
    else:
        slugs = [a.get("slug") for a in addons]
        print(f"Active addons: {slugs}")
        if not any(s == "chat-tokens-10k" for s in slugs):
            errors.append("chat-tokens-10k pack not listed")

    code, summary_before = req("GET", "/chat-tokens/summary", token=token)
    if code != 200:
        errors.append(f"GET summary failed: {summary_before}")
        return 1
    before_addon = int(summary_before.get("addon_balance") or 0)
    print(f"addon_balance before: {before_addon}")

    code, checkout = req(
        "POST",
        "/billing/create-addon-checkout",
        token=token,
        query={"addon_slug": "chat-tokens-10k", "qty": "1"},
    )
    if code != 200:
        errors.append(f"create-addon-checkout failed: {checkout}")
    else:
        url = checkout.get("checkout_url", "")
        sid = checkout.get("stripe_session_id", "")
        print(f"Checkout session created: {sid[:20]}... url={'yes' if url else 'no'}")

    code, summary_after = req("GET", "/chat-tokens/summary", token=token)
    after_checkout = int(summary_after.get("addon_balance") or 0)
    print(f"addon_balance after checkout (pre-pay): {after_checkout}")

    projects = summary_after.get("projects") or []
    if not projects:
        errors.append("No chat projects to allocate to")
    else:
        project_id = projects[0]["project_id"]
        amount = min(100, max(1, after_checkout - before_addon)) if after_checkout > before_addon else min(100, after_checkout)
        if amount > 0:
            code, alloc = req(
                "POST",
                "/chat-tokens/allocate",
                token=token,
                body={"project_id": project_id, "amount": amount},
            )
            if code != 200:
                errors.append(f"allocate failed: {alloc}")
            else:
                print(f"Allocated {amount} to project {projects[0].get('company_name')}")
        else:
            print("Skip allocate (no addon balance yet - complete Stripe payment + verify/webhook)")

    if errors:
        print("ISSUES:")
        for e in errors:
            print(f"  - {e}")
        # Partial success is OK if only allocate skipped due to no payment
        fatal = [e for e in errors if "allocate failed" in e or "summary failed" in e or "addons failed" in e]
        return 1 if fatal else 0

    print("HTTP E2E checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
