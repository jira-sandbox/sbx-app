#!/usr/bin/env python3
"""Helper for the "Jira review check" GitHub Actions workflow.

Two subcommands:

  find-pr  Pick the open pull request that belongs to a Jira work item key.
           Prints GitHub Actions outputs (pr_number=..., head_sha=..., found=...).

  code-changed  Print code_changed=false when a PR only touches documentation
           or assets, so the workflow can skip install, tests and build.

  report   Combine the check outcomes and the pull request facts into
           report.md (for the PR comment and job summary) and
           jira_payload.json (for the Jira automation incoming webhook).

Standard library only, so it runs on any GitHub-hosted runner.
"""

import argparse
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

KEY_FORMAT = re.compile(r"^[A-Z][A-Z0-9]+-\d+$")
MARKER = "<!-- jira-review-check -->"

# Check outcome from GitHub ("success", "failure", "skipped", "cancelled", "")
# mapped to our result levels.
PASS, WARN, FAIL, SKIP, INFO = "pass", "warn", "fail", "skip", "info"
ICON = {PASS: "✅", WARN: "⚠️", FAIL: "❌", SKIP: "➖", INFO: "ℹ️"}

TEST_FILE = re.compile(
    r"(^|/)(tests?|__tests__|specs?|androidTest|testing)/"
    r"|\.(test|spec)\.[A-Za-z0-9]+$"
    r"|_test\.(go|py|rb|dart)$"
    r"|(^|/)test_[^/]+\.py$"
    r"|Tests?\.(java|kt|swift|cs)$",
    re.IGNORECASE,
)
DOC_FILE = re.compile(r"\.(md|mdx|txt|rst|png|jpe?g|svg|gif)$|(^|/)docs?/", re.IGNORECASE)

# (pattern, why a reviewer should look closely)
RISKY = [
    (re.compile(r"(^|/)(migrations?|migrate|db/schema)|\.sql$", re.I), "database migration or schema"),
    (re.compile(r"(^|/)(auth|security|permissions?|oauth|crypto)(/|\.|_)", re.I), "authentication or security code"),
    (re.compile(r"(^|/)\.github/workflows/", re.I), "CI pipeline"),
    (re.compile(r"(^|/)(Dockerfile|docker-compose[^/]*|k8s/|helm/|terraform/|infra/)|\.tf$", re.I), "infrastructure or deployment"),
    (re.compile(r"(^|/)(package(-lock)?\.json|yarn\.lock|pnpm-lock\.yaml|requirements[^/]*\.txt|poetry\.lock|Pipfile(\.lock)?|go\.(mod|sum)|Podfile(\.lock)?|build\.gradle(\.kts)?|pubspec\.(yaml|lock)|Gemfile(\.lock)?)$", re.I), "dependency change"),
    (re.compile(r"(^|/)(\.env[^/]*|config/[^/]*(prod|production)[^/]*|settings\.py)$", re.I), "configuration or secrets"),
]


def outcome_level(outcome, failure_level=FAIL):
    outcome = (outcome or "").strip().lower()
    if outcome == "success":
        return PASS
    if outcome in ("failure", "cancelled"):
        return failure_level
    return SKIP


def find_pr(args):
    key = args.key.strip().upper()
    if not KEY_FORMAT.match(key):
        print(f"::error::'{args.key}' is not a valid Jira key", file=sys.stderr)
        print("found=false")
        return
    pattern = re.compile(rf"(?<![A-Z0-9]){re.escape(key)}(?!\d)")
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


def top_areas(files, limit=5):
    totals = defaultdict(int)
    for f in files:
        parts = f.get("path", "").split("/")
        if len(parts) >= 3:
            area = "/".join(parts[:2]) + "/"   # e.g. src/payments/
        elif len(parts) == 2:
            area = parts[0] + "/"              # e.g. docs/
        else:
            area = "(repo root)"
        totals[area] += int(f.get("additions", 0)) + int(f.get("deletions", 0))
    return sorted(totals.items(), key=lambda kv: kv[1], reverse=True)[:limit]


def risky_files(files, limit=8):
    found = []
    for f in files:
        path = f.get("path", "")
        for pattern, why in RISKY:
            if pattern.search(path):
                found.append((path, why))
                break
    return found[:limit]


def build_report(args):
    env = os.environ
    key = env.get("ISSUE_KEY", "").strip().upper()
    found = env.get("FOUND", "false") == "true"
    run_url = env.get("RUN_URL", "")
    event = env.get("EVENT", "")
    size_warn = int(env.get("SIZE_WARN") or 400)
    bases = [b.strip() for b in (env.get("BASE_BRANCHES") or "main,master,develop").split(",") if b.strip()]

    pr = {}
    if args.pr and Path(args.pr).exists():
        text = Path(args.pr).read_text().strip()
        pr = json.loads(text) if text else {}

    checks = []  # (name, level, detail)

    if found and pr:
        # Results of the commands run against the PR's code.
        job_result = env.get("CHECKS_RESULT", "")
        commands = [
            ("Install", "OUT_INSTALL", FAIL),
            ("Lint", "OUT_LINT", FAIL),
            ("Type check", "OUT_TYPECHECK", FAIL),
            ("Tests", "OUT_TEST", FAIL),
            ("Build", "OUT_BUILD", FAIL),
            ("Security scan", "OUT_SECURITY", WARN),
        ]
        ran_any = False
        for name, var, failure_level in commands:
            level = outcome_level(env.get(var), failure_level)
            if level == SKIP:
                continue
            ran_any = True
            detail = {PASS: "passed", FAIL: "failed: see run logs", WARN: "reported problems: see run logs"}[level]
            checks.append((name, level, detail))
        if env.get("DOCS_ONLY") == "true":
            checks.append(("Code checks", INFO, "skipped: documentation-only change"))
        elif job_result in ("failure", "cancelled") and not ran_any:
            checks.append(("Checks job", FAIL, f"did not complete ({job_result})"))
        elif not ran_any:
            checks.append(("Code checks", WARN, "none configured: set LINT_CMD, TEST_CMD or BUILD_CMD"))

        # Facts about the pull request itself.
        mergeable = (pr.get("mergeable") or "UNKNOWN").upper()
        if mergeable == "CONFLICTING":
            checks.append(("Merge conflicts", FAIL, f"conflicts with `{pr.get('baseRefName', 'base')}`"))
        elif mergeable == "MERGEABLE":
            checks.append(("Merge conflicts", PASS, "none"))
        else:
            checks.append(("Merge conflicts", WARN, "not computed yet by GitHub; re-run if needed"))

        if pr.get("isDraft"):
            checks.append(("Draft", WARN, "PR is still marked as draft"))

        title, branch = (pr.get("title") or ""), (pr.get("headRefName") or "")
        if key and key in title.upper():
            checks.append(("Linked to Jira", PASS, f"title mentions {key}"))
        elif key and key in branch.upper():
            checks.append(("Linked to Jira", WARN, f"only the branch mentions {key}; add it to the PR title"))
        else:
            checks.append(("Linked to Jira", WARN, f"{key} not found in title or branch"))

        body = (pr.get("body") or "").strip()
        if len(body) >= 30:
            checks.append(("Description", PASS, "present"))
        else:
            checks.append(("Description", WARN, "empty or very short: explain what and why"))

        base = pr.get("baseRefName", "")
        if base in bases:
            checks.append(("Target branch", PASS, f"`{base}`"))
        else:
            checks.append(("Target branch", WARN, f"`{base}` is not one of {', '.join(bases)}"))

        adds, dels = int(pr.get("additions", 0)), int(pr.get("deletions", 0))
        nfiles = int(pr.get("changedFiles", 0))
        size = f"+{adds} / -{dels} in {nfiles} files"
        if adds + dels <= size_warn:
            checks.append(("Size", PASS, size))
        else:
            checks.append(("Size", WARN, f"{size}: over {size_warn} lines, consider splitting"))

        files = pr.get("files") or []
        code_files = [f for f in files if not DOC_FILE.search(f.get("path", ""))]
        test_files = [f for f in files if TEST_FILE.search(f.get("path", ""))]
        if test_files:
            checks.append(("Tests changed", PASS, f"{len(test_files)} test file(s) touched"))
        elif code_files:
            checks.append(("Tests changed", WARN, "code changed but no test files"))
        else:
            checks.append(("Tests changed", INFO, "docs or assets only"))
    else:
        files, size = [], ""
        checks.append(("Pull request", FAIL, f"no open PR mentions {key} in its title or branch"))

    levels = [level for _, level, _ in checks]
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
    summary = f"{counts[PASS]} passed · {counts[WARN]} warnings · {counts[FAIL]} failed"

    areas = top_areas(files)
    risky = risky_files(files)

    # Markdown for the PR comment and the job summary.
    md = [MARKER, f"### {overall_icon} Jira review check: {overall} ({key})", ""]
    if pr:
        md.append(f"[{pr.get('title', '')}]({pr.get('url', '')}) · {summary}")
        md.append("")
    md += ["| Check | Result | Detail |", "| --- | --- | --- |"]
    md += [f"| {name} | {ICON[level]} | {detail} |" for name, level, detail in checks]
    if areas:
        md += ["", "**Where to look first** (most changed lines)", ""]
        md += [f"- `{area}`: {lines} lines" for area, lines in areas]
    if risky:
        md += ["", "**Needs careful review**", ""]
        md += [f"- `{path}`: {why}" for path, why in risky]
    if run_url:
        md += ["", f"[Full run and logs]({run_url})"]
    Path(args.out_md).write_text("\n".join(md) + "\n")

    # Plain-text pieces the Jira automation rule drops into a comment and a Slack message.
    checks_text = "\n".join(f"{ICON[level]} {name}: {detail}" for name, level, detail in checks)
    focus_lines = [f"• {area} ({lines} lines)" for area, lines in areas]
    focus_lines += [f"• {path}: {why}" for path, why in risky]
    focus_text = "\n".join(focus_lines) if focus_lines else "Nothing flagged."
    slack_checks = "  ".join(f"{ICON[level]} {name}" for name, level, _ in checks if level != INFO)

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
            "size": size,
            "checks_text": checks_text,
            "focus_text": focus_text,
            "slack_checks": slack_checks,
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
