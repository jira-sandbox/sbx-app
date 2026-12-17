#!/usr/bin/env python3
"""Helper for the "Jira review check" GitHub Actions workflow.

Three subcommands:

  find-pr       Pick the open pull request that belongs to a Jira work item key.
                Prints GitHub Actions outputs (pr_number=..., head_sha=..., found=...).

  code-changed  Print code_changed=false when a PR only touches documentation
                or assets, so the workflow can skip Level 2 (build and test).

  report        Combine the Level 1 PR basics and the Level 2 build-and-test
                outcomes into report.md (for the PR comment and job summary)
                and jira_payload.json (for the Jira automation incoming webhook).

Standard library only, so it runs on any GitHub-hosted runner.
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

SCRIPT_VERSION = "2026-12-17b"
KEY_FORMAT = re.compile(r"^[A-Z][A-Z0-9]+-\d+$")
MARKER = "<!-- jira-review-check -->"

PASS, WARN, FAIL, INFO = "pass", "warn", "fail", "info"
ICON = {PASS: "✅", WARN: "⚠️", FAIL: "❌", INFO: "ℹ️"}

L1 = "Level 1 · PR basics"
L2 = "Level 2 · Build and test"

DOC_FILE = re.compile(r"\.(md|mdx|txt|rst|png|jpe?g|svg|gif)$|(^|/)docs?/", re.IGNORECASE)

# Level 2 commands: (name, outcome env var, "is configured" env var, warn when not configured)
COMMANDS = [
    ("Install", "OUT_INSTALL", "HAS_INSTALL", False),
    ("Lint", "OUT_LINT", "HAS_LINT", True),
    ("Type check", "OUT_TYPECHECK", "HAS_TYPECHECK", True),
    ("Unit tests", "OUT_TEST", "HAS_TEST", True),
    ("Build", "OUT_BUILD", "HAS_BUILD", True),
]
SETTING = {"Install": "INSTALL_CMD", "Lint": "LINT_CMD", "Type check": "TYPECHECK_CMD",
           "Unit tests": "TEST_CMD", "Build": "BUILD_CMD"}


def key_pattern(key):
    return re.compile(rf"(?<![A-Z0-9]){re.escape(key)}(?!\d)")


def find_pr(args):
    key = args.key.strip().upper()
    if not KEY_FORMAT.match(key):
        print(f"::error::'{args.key}' is not a valid Jira key", file=sys.stderr)
        print("found=false")
        return
    pattern = key_pattern(key)
    prs = json.loads(Path(args.prs).read_text() or "[]")
    matches = [
        pr for pr in prs
        if pattern.search((pr.get("title") or "").upper())
        or pattern.search((pr.get("headRefName") or "").upper())
    ]
    if not matches:
        print("found=false")
        return
    # Prefer ready PRs over drafts, then the most recently updated one.
    matches.sort(key=lambda pr: (not pr.get("isDraft", False), pr.get("updatedAt", "")))
    best = matches[-1]
    print(f"issue_key={key}")
    print(f"pr_number={best['number']}")
    print(f"head_sha={best.get('headRefOid', '')}")
    print("found=true")


def code_changed(args):
    """Print code_changed=true unless every changed file is documentation or an asset."""
    text = Path(args.files).read_text().strip()
    data = json.loads(text) if text else {}
    files = data.get("files", []) if isinstance(data, dict) else data
    changed = any(not DOC_FILE.search(f.get("path", "")) for f in files) if files else True
    print(f"code_changed={'true' if changed else 'false'}")


def level1_checks(pr, key, bases):
    """PR basics: linked to the right task, open, no conflicts, allowed target, ready for review."""
    checks = []
    title, branch = (pr.get("title") or ""), (pr.get("headRefName") or "")
    pattern = key_pattern(key)
    if key and pattern.search(title.upper()):
        checks.append(("Linked to the Jira task", PASS, f"PR title mentions {key}"))
    elif key and pattern.search(branch.upper()):
        checks.append(("Linked to the Jira task", PASS, f"branch `{branch}` mentions {key}"))
    else:
        checks.append(("Linked to the Jira task", FAIL, f"{key} is not in the PR title or branch"))

    state = (pr.get("state") or "OPEN").upper()
    if state == "OPEN":
        checks.append(("PR status", PASS, "open"))
    else:
        checks.append(("PR status", FAIL, f"{state.lower()}, open a new PR for this task"))

    mergeable = (pr.get("mergeable") or "UNKNOWN").upper()
    if mergeable == "CONFLICTING":
        checks.append(("Merge conflicts", FAIL, f"conflicts with `{pr.get('baseRefName', 'base')}`"))
    elif mergeable == "MERGEABLE":
        checks.append(("Merge conflicts", PASS, "none"))
    else:
        checks.append(("Merge conflicts", WARN, "not computed yet by GitHub; re-run the check"))

    base = pr.get("baseRefName", "")
    if base in bases:
        checks.append(("Target branch", PASS, f"`{base}`"))
    else:
        checks.append(("Target branch", FAIL, f"`{base}` is not one of {', '.join(bases)}"))

    if pr.get("isDraft"):
        checks.append(("Ready for review", FAIL, "still a draft, mark it ready for review"))
    else:
        checks.append(("Ready for review", PASS, "not a draft"))
    return checks


def level2_checks(env):
    """Build and test: outcomes of the commands run against the PR's code."""
    if env.get("DOCS_ONLY") == "true":
        return [("Skipped (docs only)", INFO, "the PR only changes documentation or assets")]
    checks = []
    ran_any = False
    for name, out_var, has_var, warn_if_missing in COMMANDS:
        configured = env.get(has_var, "true") == "true"
        outcome = (env.get(out_var) or "").strip().lower()
        if not configured:
            if warn_if_missing:
                checks.append((name, WARN, f"not set up for this repo (set {SETTING[name]})"))
            continue
        if outcome == "success":
            ran_any = True
            checks.append((name, PASS, "passed"))
        elif outcome in ("failure", "cancelled"):
            ran_any = True
            checks.append((name, FAIL, "failed, see the run logs"))
        else:
            checks.append((name, FAIL, "did not run, see the run logs"))
    job_result = env.get("CHECKS_RESULT", "")
    if not ran_any and job_result in ("failure", "cancelled"):
        checks.append(("Checks job", FAIL, f"did not complete ({job_result})"))
    return checks


# Slack text: no per-check emojis. The Jira rule adds one verdict emoji in front.
SHORT = {L1: "PR basics", L2: "Build and test", "Match": "Pull request"}
BULLET = "\u2003• "  # em spaces keep the indent in Slack
SUB_BULLET = "\u2003\u2003◦ "
HEADLINE = {
    "Passed": "Checks passed",
    "Passed with warnings": "Checks passed with warnings",
    "Failed": "Checks failed",
    "No PR found": "No pull request found",
}
AUTHOR_NOTE = {
    "Passed": "your PR is now with the reviewer.",
    "Passed with warnings": "your PR is now with the reviewer. Please look at the warnings.",
    "Failed": "please fix the failed items, then push or request review again.",
    "No PR found": "open a PR from your dev branch into develop with {key} in the title, then request review again.",
}
REVIEWER_NOTE = {
    "Passed": "ready for your review.",
    "Passed with warnings": "ready for your review. Note the warnings.",
    "Failed": "the author needs to fix these first. You can request changes to send it back.",
    "No PR found": "there is no PR to review yet. You can request changes to send it back.",
}


def slack_bullets(groups, links):
    """Italic section titles with bullets, like Slack's own list style.

    _Results_: one bullet per level, with failed and warning checks under it.
    _Links_: the PR and the full report.
    """
    lines = ["_Results_"]
    for heading, checks in groups:
        name = SHORT[heading]
        if heading == "Match":
            lines.append(f"{BULLET}{name}: {checks[0][2]}")
            continue
        if len(checks) == 1 and checks[0][1] == INFO:
            lines.append(f"{BULLET}{name}: skipped, {checks[0][2]}")
            continue
        crashed = [c for c in checks if c[0] == "Checks job"]
        if crashed:
            lines.append(f"{BULLET}{name}: did not run")
            lines.append(f"{SUB_BULLET}The checks job {crashed[0][2]}, see the run logs")
            continue
        n = {lvl: sum(1 for _, level, _ in checks if level == lvl) for lvl in (PASS, WARN, FAIL)}
        if not checks:
            lines.append(f"{BULLET}{name}: nothing ran")
        elif n[FAIL] == 0 and n[WARN] == 0:
            lines.append(f"{BULLET}{name}: all {len(checks)} passed")
        else:
            parts = [f"{n[PASS]} passed"]
            if n[FAIL]:
                parts.append(f"{n[FAIL]} failed")
            if n[WARN]:
                parts.append(f"{n[WARN]} warning" + ("s" if n[WARN] > 1 else ""))
            lines.append(f"{BULLET}{name}: " + ", ".join(parts))
            lines += [f"{SUB_BULLET}{check}: {detail}" for check, level, detail in checks if level in (FAIL, WARN)]
    if links:
        lines += ["_Links_", BULLET + " · ".join(links)]
    return "\n".join(lines)


def build_report(args):
    env = os.environ
    key = env.get("ISSUE_KEY", "").strip().upper()
    found = env.get("FOUND", "false") == "true"
    run_url = env.get("RUN_URL", "")
    event = env.get("EVENT", "")
    bases = [b.strip() for b in (env.get("BASE_BRANCHES") or "main,master,develop").split(",") if b.strip()]

    pr = {}
    if args.pr and Path(args.pr).exists():
        text = Path(args.pr).read_text().strip()
        pr = json.loads(text) if text else {}

    if found and pr:
        groups = [(L1, level1_checks(pr, key, bases)), (L2, level2_checks(env))]
    else:
        groups = [("Match", [("Pull request", FAIL, f"no open PR mentions {key} in its title or branch")])]

    levels = [level for _, checks in groups for _, level, _ in checks]
    if not found or not pr:
        overall = "No PR found"
    elif FAIL in levels:
        overall = "Failed"
    elif WARN in levels:
        overall = "Passed with warnings"
    else:
        overall = "Passed"
    overall_icon = {"Passed": "✅", "Passed with warnings": "⚠️", "Failed": "❌", "No PR found": "❌"}[overall]

    counts = {lvl: levels.count(lvl) for lvl in (PASS, WARN, FAIL)}
    summary = f"{counts[PASS]} passed · {counts[WARN]} warning{'' if counts[WARN] == 1 else 's'} · {counts[FAIL]} failed"

    # Markdown for the PR comment and the job summary.
    md = [MARKER, f"### {overall_icon} Jira review check: {overall} ({key})", ""]
    if pr:
        md += [f"[{pr.get('title', '')}]({pr.get('url', '')}) · {summary}", ""]
    for heading, checks in groups:
        md += [f"**{heading}**", "", "| Check | Result | Detail |", "| --- | --- | --- |"]
        md += [f"| {name} | {ICON[level]} | {detail} |" for name, level, detail in checks]
        md.append("")
    if run_url:
        md.append(f"[Full run and logs]({run_url}) · script version {SCRIPT_VERSION}")
    Path(args.out_md).write_text("\n".join(md).rstrip() + "\n")

    # Plain-text pieces the Jira automation rule drops into a comment and Slack messages.
    checks_text = "\n".join(
        f"{heading}: " + "; ".join(f"{ICON[level]} {name} ({detail})" for name, level, detail in checks)
        for heading, checks in groups
    )
    links = []
    if pr.get("url"):
        links.append(f"<{pr['url']}|PR #{pr.get('number', '')}>")
    if run_url:
        links.append(f"<{run_url}|Full report>")
    slack_checks = slack_bullets(groups, links)

    payload = {
        "issues": [key],
        "results": {
            "overall": overall,
            "summary": summary,
            "event": event,
            "pr_number": pr.get("number", ""),
            "pr_title": pr.get("title", ""),
            "pr_url": pr.get("url", ""),
            "run_url": run_url,
            "checks_text": checks_text,
            "slack_checks": slack_checks,
            "headline": HEADLINE[overall],
            "author_note": AUTHOR_NOTE[overall].format(key=key),
            "reviewer_note": REVIEWER_NOTE[overall],
            "script_version": SCRIPT_VERSION,
        },
    }
    Path(args.out_json).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    print(f"overall={overall}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    p_find = sub.add_parser("find-pr")
    p_find.add_argument("--key", required=True)
    p_find.add_argument("--prs", required=True, help="JSON from `gh pr list --json ...`")
    p_find.set_defaults(func=find_pr)

    p_code = sub.add_parser("code-changed")
    p_code.add_argument("--files", required=True, help="JSON from `gh pr view --json files`")
    p_code.set_defaults(func=code_changed)

    p_report = sub.add_parser("report")
    p_report.add_argument("--pr", help="JSON from `gh pr view --json ...` (absent when no PR was found)")
    p_report.add_argument("--out-md", default="report.md")
    p_report.add_argument("--out-json", default="jira_payload.json")
    p_report.set_defaults(func=build_report)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
