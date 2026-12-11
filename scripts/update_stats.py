#!/usr/bin/env python3
"""Refresh GitHub stats in the page: every element with data-stat="<key>".

Usage:
    GH_TOKEN=$(gh auth token) python3 scripts/update_stats.py [index.html]

Env: GH_TOKEN (or GITHUB_TOKEN), USER_NAME (default: agustux). Stdlib only.
"""
import datetime
import json
import os
import re
import sys
import urllib.request

API = "https://api.github.com/graphql"
TOKEN = os.environ.get("GH_TOKEN") or os.environ["GITHUB_TOKEN"]
USER = os.environ.get("USER_NAME", "agustux")
FMT = "%Y-%m-%dT%H:%M:%SZ"


def gql(query, **variables):
    req = urllib.request.Request(
        API,
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.load(r)
    if "errors" in body:
        raise RuntimeError(body["errors"])
    return body["data"]


def get_stats():
    d = gql(
        """query($login: String!, $q: String!) {
             user(login: $login) {
               createdAt
               contributionsCollection { contributionCalendar { totalContributions } }
             }
             search(query: $q, type: ISSUE) { issueCount }
           }""",
        login=USER,
        q=f"author:{USER} is:pr is:merged",
    )

    # All-time commits; contributionsCollection spans at most one year per alias.
    now = datetime.datetime.now(datetime.timezone.utc)
    a = datetime.datetime.fromisoformat(d["user"]["createdAt"])
    fields = []
    while a < now:
        b = min(a + datetime.timedelta(days=365), now)
        fields.append(
            f'y{len(fields)}: contributionsCollection(from: "{a.strftime(FMT)}", '
            f'to: "{b.strftime(FMT)}") {{ totalCommitContributions }}'
        )
        a = b
    years = gql(
        "query($login: String!) { user(login: $login) { " + " ".join(fields) + " } }",
        login=USER,
    )["user"]

    return {
        "merged_prs": d["search"]["issueCount"],
        "commits": sum(y["totalCommitContributions"] for y in years.values()),
        "contributions": d["user"]["contributionsCollection"]["contributionCalendar"][
            "totalContributions"
        ],
    }


def update(path, stats):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    for key, value in stats.items():
        text, n = re.subn(rf'(data-stat="{key}"[^>]*>)[^<]*', rf"\g<1>{value:,}", text)
        if not n:
            sys.exit(f'{path}: no element with data-stat="{key}"')
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "index.html"
    stats = get_stats()
    update(path, stats)
    print(" | ".join(f"{k}: {v:,}" for k, v in stats.items()))
