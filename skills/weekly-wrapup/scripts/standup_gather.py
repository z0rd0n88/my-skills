#!/usr/bin/env python3
"""Gather git and GitHub activity since a timestamp for every project in projects.json.

    python3 standup_gather.py --since 2026-11-22T18:21:27-08:00

Prints one JSON object per project, one per line. Pull requests are split into
"mine" (the authenticated gh user) and "others", so another agent's or a
teammate's queue is never counted as the user's own work.

Runs `git fetch --prune` in each repo so numbers come from origin's default
branch, not a stale local one. Everything else is read-only. A project that
fails records an "error" field and the run continues.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import subprocess
import sys

DEFAULT_PROJECTS = "/home/alex/Projects/WeeklyWrapup/projects.json"


def run(args: list[str], cwd: str | None = None) -> str:
    p = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=300)
    if p.returncode != 0:
        raise RuntimeError(f"{' '.join(args[:4])}: {p.stderr.strip()[:200]}")
    return p.stdout.strip()


def gh_rows(path: str, jq: str, **params: str) -> list[dict]:
    """Every row of a paginated GET, with no item cap."""
    args = ["gh", "api", "-X", "GET", path, "--paginate", "--jq", f".[] | {jq}"]
    for key, value in params.items():
        args += ["-f", f"{key}={value}"]
    return [json.loads(line) for line in run(args).splitlines() if line]


def parse_time(text: str | None) -> datetime.datetime | None:
    return datetime.datetime.fromisoformat(text.replace("Z", "+00:00")) if text else None


def by_author(rows: list[dict], me: str) -> dict:
    """Split PR rows into the user's own and everyone else's."""
    return {
        "mine": [r for r in rows if r["author"] == me],
        "others": [r for r in rows if r["author"] != me],
    }


def gather(project: dict, since: datetime.datetime, me: str, aliases: dict) -> dict:
    path, repo = project["path"], project["remote"]
    out: dict = {"name": project["name"], "repo": repo}
    since_utc = since.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    run(["git", "fetch", "--prune", "--quiet", "origin"], path)
    default_branch, open_count = run(
        ["gh", "api", f"repos/{repo}", "--jq", "[.default_branch, .open_issues_count] | @tsv"]
    ).split("\t")
    ref = f"origin/{default_branch}"
    window = f"--since={since.isoformat()}"

    out["commits"] = int(run(["git", "rev-list", "--count", "--no-merges", window, ref], path))
    def author(sha: str) -> str:
        name = run(["git", "show", "-s", "--format=%an", sha], path)
        return aliases.get(name, name)

    out["no_pr_commits"] = [
        {
            "sha": sha[:8],
            "author": author(sha),
            "date": run(["git", "show", "-s", "--format=%cI", sha], path),
            "subject": run(["git", "show", "-s", "--format=%s", sha], path),
        }
        for sha in run(["git", "rev-list", "--first-parent", window, ref], path).split()
        if run(["gh", "api", f"repos/{repo}/commits/{sha}/pulls", "--jq", "length"]) == "0"
    ]
    # Set in projects.json when the owner has accepted direct pushes to the default branch.
    out["direct_pushes_accepted"] = bool(project.get("direct_pushes_accepted"))
    out["worktrees"] = run(["git", "worktree", "list", "--porcelain"], path).count("\nworktree ")

    # The issues endpoint returns pull requests too, and `since` matches on update
    # time, so one call covers everything opened, closed or merged in the window.
    touched = gh_rows(
        f"repos/{repo}/issues",
        "{number, title, author: .user.login, created: .created_at, closed: .closed_at,"
        " is_pr: (.pull_request != null), merged: .pull_request.merged_at}",
        state="all",
        since=since_utc,
        per_page="100",
    )

    def in_window(row: dict, field: str) -> bool:
        when = parse_time(row[field])
        return when is not None and when >= since

    def brief(row: dict) -> dict:
        return {k: row[k] for k in ("number", "title", "author")}

    prs = [r for r in touched if r["is_pr"]]
    issues = [r for r in touched if not r["is_pr"]]
    open_prs = gh_rows(
        f"repos/{repo}/pulls",
        "{number, title, author: .user.login, draft, created: .created_at}",
        state="open",
        per_page="100",
    )

    out["prs_merged"] = by_author([brief(r) for r in prs if in_window(r, "merged")], me)
    out["prs_opened"] = by_author([brief(r) for r in prs if in_window(r, "created")], me)
    out["prs_open_now"] = by_author(open_prs, me)
    out["issues_opened"] = sum(in_window(r, "created") for r in issues)
    out["issues_closed"] = sum(in_window(r, "closed") for r in issues)
    out["issues_open_now"] = int(open_count) - len(open_prs)  # the count includes open PRs
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--since", required=True, help="window start, ISO 8601 with a UTC offset")
    ap.add_argument(
        "--projects", default=os.environ.get("WEEKLY_WRAPUP_PROJECTS", DEFAULT_PROJECTS)
    )
    args = ap.parse_args()

    since = parse_time(args.since)
    if since.tzinfo is None:
        ap.error("--since needs a UTC offset, e.g. 2026-11-22T18:21:27-08:00")
    config = json.load(open(args.projects))
    projects = config["projects"]
    # Git author names that belong to someone else, e.g. a teammate committing
    # from a tool signed in to the user's account: {"git author name": "real person"}.
    aliases = config.get("author_aliases", {})
    me = run(["gh", "api", "user", "--jq", ".login"])

    for project in projects:
        try:
            row = gather(project, since, me, aliases)
        except Exception as exc:  # one bad repo must not hide the other fifteen
            row = {"name": project.get("name"), "error": f"{type(exc).__name__}: {exc}"}
        print(json.dumps(row), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
