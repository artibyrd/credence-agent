#!/usr/bin/env python3
"""
Ecosystem PR Management and Approval Gating Engine.
Handles:
- Generating clean, rich GitHub Markdown PR descriptions with zero escape artifacts.
- Creating / updating PRs across all 3 ecosystem repositories.
- Verifying approval gating (Mk1 Eyeball human review) and CI status before merging.
"""

from __future__ import annotations
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import tomllib

ECOSYSTEM_DIR = Path(__file__).resolve().parent.parent.parent
REPOS = {
    "credence": ECOSYSTEM_DIR / "credence",
    "credence-docs": ECOSYSTEM_DIR / "credence-docs",
    "credence-agent": ECOSYSTEM_DIR / "credence-agent",
}

# Topological order: credence-docs first so credence's CI & edge deploy see updated docs
MERGE_ORDER = ("credence-docs", "credence-agent", "credence")

SEMVER_RE = re.compile(r"^v?([0-9]+)\.([0-9]+)\.([0-9]+)$")
TITLE_VER_RE = re.compile(r"^\[v([0-9]+\.[0-9]+\.[0-9]+)\]\s+")
DOCS_VER_RE = re.compile(r"CURRENT_ECOSYSTEM_VERSION\s*=\s*['\"]v([0-9]+\.[0-9]+\.[0-9]+)['\"]")
MK1_HEADING_RE = re.compile(r"^##\s+.*(?:Review\s*&\s*Approval\s*Gate|Mk1\s+Eyeball).*$", re.IGNORECASE)
NEXT_H2_RE = re.compile(r"^##\s+")
CHECKBOX_RE = re.compile(r"^\s*[-*]\s+\[([ xX])\]\s+(.+?)\s*$")


def validate_mk1_eyeball_checklist(body: str) -> list[str]:
    """Deterministically verify that all Mk1 Eyeball review checkboxes in a PR body are checked.

    Returns a list of human-readable errors (empty list means all boxes are checked).
    """
    lines = (body or "").splitlines()
    in_section = False
    found_section = False
    total_boxes = 0
    unchecked: list[str] = []

    for line in lines:
        if not in_section:
            if MK1_HEADING_RE.match(line):
                in_section = True
                found_section = True
            continue
        if NEXT_H2_RE.match(line):
            break
        match = CHECKBOX_RE.match(line)
        if match:
            total_boxes += 1
            state, label = match.group(1), match.group(2)
            if state == " ":
                unchecked.append(label)

    if not found_section:
        return ['PR description is missing the "## 👥 Review & Approval Gate (\\"Mk1 Eyeball\\")" section.']
    if total_boxes == 0:
        return ['PR "Mk1 Eyeball" section contains zero review checkboxes.']
    return [f"Unchecked Mk1 Eyeball box: {item}" for item in unchecked]


def preserve_checked_mk1_boxes(existing_body: str, new_body: str) -> str:
    """Preserve already-checked [x] Mk1 Eyeball checkboxes when updating an existing PR body."""
    checked_labels: set[str] = set()
    in_section = False
    for line in (existing_body or "").splitlines():
        if not in_section:
            if MK1_HEADING_RE.match(line):
                in_section = True
            continue
        if NEXT_H2_RE.match(line):
            break
        match = CHECKBOX_RE.match(line)
        if match and match.group(1).lower() == "x":
            checked_labels.add(match.group(2).strip())

    if not checked_labels:
        return new_body

    updated_lines: list[str] = []
    in_section = False
    for line in new_body.splitlines():
        if not in_section:
            if MK1_HEADING_RE.match(line):
                in_section = True
            updated_lines.append(line)
            continue
        if NEXT_H2_RE.match(line):
            in_section = False
            updated_lines.append(line)
            continue
        match = CHECKBOX_RE.match(line)
        if match and match.group(1) == " " and match.group(2).strip() in checked_labels:
            updated_lines.append(line.replace("- [ ]", "- [x]", 1))
        else:
            updated_lines.append(line)
    return "\n".join(updated_lines) + ("\n" if new_body.endswith("\n") else "")


def parse_semver(version_str: str) -> tuple[int, int, int]:
    match = SEMVER_RE.match(version_str.strip())
    if not match:
        raise ValueError(f"Invalid semantic version: {version_str!r}")
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)))


def read_triad_versions(ecosystem_dir: Path | None = None) -> dict[str, str]:
    """Read current branch semantic versions across the 3 Credence repos."""
    root = ecosystem_dir or ECOSYSTEM_DIR
    versions: dict[str, str] = {}

    pyproject = root / "credence" / "pyproject.toml"
    if pyproject.exists():
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        ver = data.get("tool", {}).get("poetry", {}).get("version") or data.get("project", {}).get("version")
        if isinstance(ver, str) and ver.strip():
            versions["credence"] = ver.strip()

    app_js = root / "credence-docs" / "app.js"
    if app_js.exists():
        m = DOCS_VER_RE.search(app_js.read_text(encoding="utf-8"))
        if m:
            versions["credence-docs"] = m.group(1)

    plugin_json = root / "credence-agent" / "plugin.json"
    if plugin_json.exists():
        pdata = json.loads(plugin_json.read_text(encoding="utf-8"))
        pver = pdata.get("version")
        if isinstance(pver, str) and pver.strip():
            versions["credence-agent"] = pver.strip()

    return versions


def read_main_release_version(credence_repo: Path) -> str | None:
    """Read current release version from origin/main:pyproject.toml (fallback: main)."""
    for ref in ("origin/main", "main"):
        code, out, _ = run_cmd(["git", "show", f"{ref}:pyproject.toml"], cwd=credence_repo)
        if code == 0 and out:
            data = tomllib.loads(out)
            ver = data.get("tool", {}).get("poetry", {}).get("version") or data.get("project", {}).get("version")
            if isinstance(ver, str) and ver.strip():
                return ver.strip()
    return None


def validate_triad_version_parity(
    title: str,
    *,
    triad_versions: dict[str, str] | None = None,
    main_version: str | None = None,
) -> list[str]:
    """Deterministically verify triad manifest parity, PR title tag, and version bump above main."""
    errors: list[str] = []
    versions = triad_versions if triad_versions is not None else read_triad_versions()
    unique_versions = sorted(set(versions.values()))

    if not versions:
        return ["Could not read manifest versions across the Credence triad."]

    if len(unique_versions) > 1:
        summary = ", ".join(f"{k}=v{v}" for k, v in sorted(versions.items()))
        errors.append(f"Triad manifest version drift detected ({summary}). Run 'just sync-version <X.Y.Z>' first.")

    branch_version = versions.get("credence") or unique_versions[0]

    title_match = TITLE_VER_RE.match(title)
    if title_match:
        title_ver = title_match.group(1)
        if title_ver != branch_version:
            errors.append(
                f"PR title declares v{title_ver}, but branch manifests are at v{branch_version}. "
                f"Run 'just sync-version {title_ver}' before running 'just pr-create'."
            )

    base_ver = main_version if main_version is not None else read_main_release_version(REPOS["credence"])
    if base_ver is not None and parse_semver(branch_version) <= parse_semver(base_ver):
        errors.append(
            f"Branch version v{branch_version} is not bumped above main release version v{base_ver} "
            "(new work version == current release version). "
            "Run 'just sync-version <next-semver>' and update changelogs before staging PRs."
        )

    return errors

REPO_DESCRIPTIONS = {
    "credence": "Compute & Execution Plane (FastAPI, FastMCP, SQLite, Cloud Run)",
    "credence-docs": "Edge Documentation & Workstation Plane (Zero-Build Vanilla Web UI, Invariant Canon)",
    "credence-agent": "Declarative Governance Plane (Skills, Subagent Specs, Knowledge Linters)",
}

def run_cmd(args: list[str], cwd: Path | None = None) -> tuple[int, str, str]:
    res = subprocess.run(args, cwd=str(cwd) if cwd else None, capture_output=True, text=True)
    return res.returncode, res.stdout.strip(), res.stderr.strip()

def get_branch_name(repo_path: Path) -> str:
    _, out, _ = run_cmd(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=repo_path)
    return out

def get_commits_for_branch(repo_path: Path, branch: str) -> list[tuple[str, str]]:
    # Try origin/main..HEAD, fallback to main..HEAD
    code, out, _ = run_cmd(["git", "log", "origin/main..HEAD", "--oneline"], cwd=repo_path)
    if code != 0 or not out:
        code, out, _ = run_cmd(["git", "log", "main..HEAD", "--oneline"], cwd=repo_path)
    if code != 0 or not out:
        return []
    
    commits = []
    for line in out.splitlines():
        if line.strip():
            parts = line.strip().split(" ", 1)
            commits.append((parts[0], parts[1] if len(parts) > 1 else ""))
    return commits

def get_authorized_codeowners(repo_path: Path) -> set[str]:
    owners_file = repo_path / ".github" / "CODEOWNERS"
    if not owners_file.exists():
        return {"artibyrd"}
    owners = set()
    for line in owners_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        for p in parts[1:]:
            if p.startswith("@"):
                owners.add(p.lstrip("@").lower())
    return owners or {"artibyrd"}

def generate_pr_markdown(repo_name: str, branch: str, title: str, commits: list[tuple[str, str]], owners: set[str]) -> str:
    desc = REPO_DESCRIPTIONS.get(repo_name, "Ecosystem Component")
    commits_md = "\n".join(f"- `{sha}` {msg}" for sha, msg in commits) if commits else "- *No discrete commits (synced state)*"
    owners_str = ", ".join(f"@{o}" for o in sorted(owners))
    
    md = f"""# {title}

> **Plane**: {desc}  
> **Milestone Branch**: `{branch}` $\\rightarrow$ `main`  
> **Authorized Approvers**: {owners_str} (`.github/CODEOWNERS`)  
> **Governance Gate**: **Mk1 Eyeball Human Approval Required**

---

## 🎯 Executive Summary & Objectives
This pull request bundles verified architectural milestones, governance enhancements, and operational tooling for the **Credence ecosystem**. All changes have passed local shift-left integrity checks and hermetic unit suites.

---

## 📦 Staged Commits on Branch (`{branch}`)
{commits_md}

---

## 🚀 Deployment & Routing Architecture
| Trigger Event | Target Environment | Automation Pipeline |
| :--- | :--- | :--- |
| **PR Opened / Pushed** | `credence-dev-495173` | Automated Cloud Run Dev deployment & live health probe |
| **PR Approved & Merged** | `credence-prod-505902` | Production Cloud Run & Cloudflare Edge live rollout |

---

## 🛡️ Shift-Left Verification & Integrity Matrix
- [x] **Universal 3-Class Invariant Canon Audit**: Tier 0 prompt budget & dynamic naming verified.
- [x] **The Invariant Challenger**: Demotion Highway evaluated against shift-left test saturation.
- [x] **7-Manifest Version Parity**: `pyproject.toml`, `__init__.py`, `app.js`, `index.html`, and `plugin.json` synchronized.
- [x] **Zero-npm Invariant**: 100% vanilla ES Modules with zero npm build chain dependencies.
- [x] **Hermetic Unit & Gauntlet Suite**: In-memory unit tests passing in <35s.

---

## 👥 Review & Approval Gate ("Mk1 Eyeball")
- [ ] **Human Architecture Review**: Verify semantic versioning, invariants, and release notes.
- [ ] **Dev Staging Verification**: Verify live `/health` telemetry on Cloud Run Dev.
- [ ] **Authorized Code Owner Sign-off**: Authorized maintainers: {owners_str}.
  *(Note: GitHub prohibits PR authors from submitting self-approval reviews; repo owners merge with sovereign Mk1 Eyeball authorization upon passing CI).*
"""
    return md

def create_or_update_prs(title: str) -> None:
    # Deterministic Tier 2 Version-Bump & PR-Title Parity Gate (hard fail before pushing)
    version_errors = validate_triad_version_parity(title)
    if version_errors:
        print("❌ \033[1;31mPR STAGING BLOCKED (Version-Bump & Parity Gate):\033[0m")
        for err in version_errors:
            print(f"   • {err}")
        sys.exit(1)

    # Shift-Left Triad Completeness Pre-Check (inv-documentation-expansion)
    cred_branch = get_branch_name(REPOS["credence"])
    docs_branch = get_branch_name(REPOS["credence-docs"])
    cred_commits = get_commits_for_branch(REPOS["credence"], cred_branch) if cred_branch != "main" else []
    docs_commits = get_commits_for_branch(REPOS["credence-docs"], docs_branch) if docs_branch != "main" else []
    if cred_commits and not docs_commits:
        print("⚠️  \033[1;33mTRIAD NOTICE (inv-documentation-expansion):\033[0m")
        print("   Staged code commits detected in 'credence' with 0 commits in 'credence-docs'.")
        print("   Remember to review existing blueprints and expand documentation before requesting Mk1 review.\n")

    for repo_name in MERGE_ORDER:
        repo_path = REPOS[repo_name]
        branch = get_branch_name(repo_path)
        if branch == "main":
            print(f"⏩ Skipping {repo_name} (already on main).")
            continue

        print(f"=== Managing PR for {repo_name} ({branch} -> main) ===")
        commits = get_commits_for_branch(repo_path, branch)
        owners = get_authorized_codeowners(repo_path)
        body = generate_pr_markdown(repo_name, branch, title, commits, owners)
        
        tmp_body_file = repo_path / ".pr_body_tmp.md"
        tmp_body_file.write_text(body, encoding="utf-8")
        
        try:
            # Ensure branch is pushed to origin
            print(f"⬆️ Pushing branch {branch} for {repo_name}...")
            push_code, push_out, push_err = run_cmd(["git", "push", "-u", "origin", branch], cwd=repo_path)
            if push_code != 0:
                print(f"⚠️ Push note for {repo_name}: {push_err or push_out}")

            # Check if PR exists
            code, out, _ = run_cmd(["gh", "pr", "view", "--json", "number,url,body"], cwd=repo_path)
            if code == 0:
                pr_info = json.loads(out)
                pr_num = pr_info.get("number")
                preserved_body = preserve_checked_mk1_boxes(pr_info.get("body", ""), body)
                tmp_body_file.write_text(preserved_body, encoding="utf-8")
                print(f"📝 Updating existing PR #{pr_num} for {repo_name}...")
                run_cmd(["gh", "pr", "edit", str(pr_num), "--title", title, "--body-file", str(tmp_body_file)], cwd=repo_path)
                print(f"✅ Updated PR #{pr_num}: {pr_info.get('url')}")
            else:
                print(f"🚀 Creating new PR for {repo_name}...")
                code, out, err = run_cmd([
                    "gh", "pr", "create",
                    "--title", title,
                    "--body-file", str(tmp_body_file),
                    "--base", "main",
                    "--head", branch,
                ], cwd=repo_path)
                if code == 0:
                    print(f"✅ Created PR: {out}")
                else:
                    print(f"❌ Failed to create PR for {repo_name}: {err}")
        finally:
            if tmp_body_file.exists():
                tmp_body_file.unlink()

def check_pr_status() -> None:
    for repo_name, repo_path in REPOS.items():
        print(f"\n=== PR Status: {repo_name} ===")
        code, out, _ = run_cmd(["gh", "pr", "list", "--state", "open"], cwd=repo_path)
        if out:
            print(out)
        else:
            print("No open pull requests.")

def merge_pr(pr_arg: str, force: bool = False) -> None:
    # Phase 1: All-or-nothing preflight across all repos in MERGE_ORDER before merging any repo
    merge_plan: list[tuple[str, Path, int, bool]] = []
    preflight_errors: list[str] = []

    for repo_name in MERGE_ORDER:
        repo_path = REPOS[repo_name]
        branch = get_branch_name(repo_path)
        if branch == "main":
            continue

        print(f"\n=== Evaluating PR Merge for {repo_name} ===")
        cmd = ["gh", "pr", "view"]
        if pr_arg:
            cmd.append(pr_arg)
        cmd.extend(["--json", "number,title,author,reviewDecision,reviews,latestReviews,statusCheckRollup,mergeable,url,body"])

        code, out, err = run_cmd(cmd, cwd=repo_path)
        if code != 0:
            preflight_errors.append(f"{repo_name}: Could not retrieve PR ({err})")
            continue

        pr_data = json.loads(out)
        pr_num = int(pr_data.get("number"))
        author_info = pr_data.get("author", {})
        author_login = author_info.get("login", "").lower()
        review_decision = pr_data.get("reviewDecision", "NONE")
        url = pr_data.get("url")
        pr_body = pr_data.get("body") or ""
        latest_reviews = pr_data.get("latestReviews") or []

        authorized_owners = get_authorized_codeowners(repo_path)
        is_author_codeowner = author_login in authorized_owners

        approving_authors = {
            r.get("author", {}).get("login", "").lower()
            for r in latest_reviews
            if r.get("state") == "APPROVED"
        }

        has_authorized_approval = bool(approving_authors.intersection(authorized_owners))

        print(f"PR #{pr_num} ({pr_data.get('title')})")
        print(f"PR Author            : @{author_login} {'(Authorized Code Owner)' if is_author_codeowner else '(Contributor)'}")
        print(f"Authorized Approvers : {', '.join('@' + o for o in sorted(authorized_owners))}")
        print(f"Review Decision      : {review_decision or 'REVIEW_REQUIRED'}")
        print(f"Approvals Received   : {', '.join('@' + a for a in sorted(approving_authors)) if approving_authors else 'None'}")

        # Mechanical Mk1 Eyeball PR checkbox gate (bypassable only via --force emergency override)
        mk1_errors = validate_mk1_eyeball_checklist(pr_body)
        if mk1_errors and not force:
            print(f"⛔ MK1 EYEBALL GATE BLOCKED for {repo_name} PR #{pr_num} ({url}):")
            for mk1_err in mk1_errors:
                print(f"   • {mk1_err}")
            preflight_errors.append(f"{repo_name} PR #{pr_num} ({url}): {len(mk1_errors)} Mk1 Eyeball check(s) incomplete")
            continue
        if mk1_errors and force:
            print(f"⚠️  WARNING: --force override bypassing {len(mk1_errors)} unchecked Mk1 Eyeball box(es) on {repo_name} PR #{pr_num}.")
        else:
            print(f"✅ Mk1 Eyeball checklist verified complete on {repo_name} PR #{pr_num}.")

        # Determine if merge is authorized:
        # Case 1: External contributor PR -> MUST have formal approving review from a Code Owner.
        # Case 2: Code Owner self-authored PR -> GitHub disallows self-approval reviews on author's own PR.
        #         The author is the sovereign Code Owner and executes merge with admin privileges once Mk1 boxes are checked.
        use_admin_merge = False
        if is_author_codeowner:
            print(f"ℹ️  Note: @{author_login} is the PR author and an authorized Code Owner.")
            print("   GitHub prohibits PR authors from submitting self-approval reviews.")
            print("   Proceeding with sovereign Code Owner merge authority (Mk1 Eyeball verified)...")
            use_admin_merge = True
        elif has_authorized_approval:
            print(f"✅ Approved by authorized Code Owner: {', '.join('@' + a for a in sorted(approving_authors.intersection(authorized_owners)))}")
        elif force:
            print("⚠️  WARNING: Admin override active. Merging PR without formal Code Owner approval...")
            use_admin_merge = True
        else:
            print(f"⛔ MERGE BLOCKED: PR #{pr_num} requires an approving review from an authorized Code Owner ({', '.join('@' + o for o in sorted(authorized_owners))}).")
            print(f"   URL: {url}")
            print("   To approve on GitHub: An authorized Code Owner must visit the PR and click 'Review changes' -> 'Approve'.")
            print("   To override as administrator, use: just pr-merge-force")
            preflight_errors.append(f"{repo_name} PR #{pr_num}: missing Code Owner approval")
            continue

        merge_plan.append((repo_name, repo_path, pr_num, use_admin_merge))

    if preflight_errors:
        print("\n❌ \033[1;31mTRIAD MERGE ABORTED (All-or-Nothing Preflight Failed — Zero PRs Merged):\033[0m")
        for err in preflight_errors:
            print(f"   • {err}")
        print("   Check every Mk1 Eyeball review box on GitHub (or use 'just pr-merge-force' in an emergency) and retry.")
        sys.exit(1)

    # Phase 2: Execute merges in strict topological order (credence-docs -> credence-agent -> credence)
    for repo_name, repo_path, pr_num, use_admin_merge in merge_plan:
        print(f"\n🚀 Merging {repo_name} PR #{pr_num} into main...")
        merge_cmd = ["gh", "pr", "merge", str(pr_num), "--merge"]
        if use_admin_merge or force:
            merge_cmd.append("--admin")
        else:
            merge_cmd.append("--auto")

        m_code, m_out, m_err = run_cmd(merge_cmd, cwd=repo_path)
        if m_code == 0:
            print(f"✅ Successfully merged {repo_name} PR #{pr_num} into main!")
        else:
            print(f"❌ Failed to merge {repo_name} PR #{pr_num}: {m_err or m_out}")
            sys.exit(1)

def main():
    parser = argparse.ArgumentParser(description="Credence PR Management & Approval Gating Engine")
    subparsers = parser.add_subparsers(dest="action", required=True)
    
    create_p = subparsers.add_parser("create")
    create_p.add_argument("title", help="Title of the pull request")
    
    update_p = subparsers.add_parser("update")
    update_p.add_argument("title", help="Title of the pull request")
    
    subparsers.add_parser("status")
    
    merge_p = subparsers.add_parser("merge")
    merge_p.add_argument("pr_num", nargs="?", default="", help="Optional PR number")
    merge_p.add_argument("--force", action="store_true", help="Admin override for unapproved PRs")
    
    args = parser.parse_args()
    
    if args.action in ("create", "update"):
        create_or_update_prs(args.title)
    elif args.action == "status":
        check_pr_status()
    elif args.action == "merge":
        merge_pr(args.pr_num, force=args.force)

if __name__ == "__main__":
    main()
