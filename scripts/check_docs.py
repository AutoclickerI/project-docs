#!/usr/bin/env python3
"""Lean structural checker for a project-docs repository (evidence, not a gate)."""
import argparse
from datetime import date
import re
import subprocess
import sys
from pathlib import Path

LINK_RE = re.compile(r"\[[^\]\n]*\]\(([^)\s]+)\)")
EVICTABLE_RE = re.compile(r"^\W*(?:done|dropped|stopped|closed|landed|merged|completed?|finished|superseded|archived|fixed|shipped|retired|obsolete|non-?goal|n/a)\b", re.I)
EXPIRES_RE = re.compile(r"\bExpires:\s*(\d{4}-\d{2}-\d{2})\b", re.I)
ISO_DATE_RE = re.compile(r"\b(20\d{2}-\d{2}-\d{2})\b")
FROZEN_RE = re.compile(r"\b(?:frozen|never reopen|invariant)\b", re.I)
PERSONAL_HOME_RE = re.compile(r"(?:/home/[a-zA-Z0-9._-]+/|/Users/[a-zA-Z0-9._-]+/|[A-Za-z]:\\Users\\[a-zA-Z0-9._-]+\\)")
CLOSED_STALE_DAYS = 14
LINE_BUDGETS = (
    ("AGENTS.md", 40),
    ("docs/PLAN.md", 120),
    ("docs/CONSTRAINTS.md", 120),
    ("docs/SOTA.md", 60),
    ("docs/FINDINGS.md", 250),
)


def _read(p: Path) -> str | None:
    return p.read_text(encoding="utf-8", errors="replace") if p.is_file() else None


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)


def _check_git(repo: Path) -> list[tuple[str, str]]:
    issues: list[tuple[str, str]] = []
    if _git(repo, "rev-parse", "--is-inside-work-tree").returncode != 0:
        return issues
    base = next((b for b in ("main", "master") if _git(repo, "show-ref", "--verify", "--quiet", f"refs/heads/{b}").returncode == 0), None)
    branches = [b.strip().lstrip("*+ ") for b in _git(repo, "branch", "--format=%(refname:short)").stdout.splitlines() if b.strip()]
    extra_branches = [b for b in branches if b not in ("main", "master")]
    if extra_branches:
        merged = set()
        if base:
            merged = {b.strip().lstrip("*+ ") for b in _git(repo, "branch", "--merged", base, "--format=%(refname:short)").stdout.splitlines() if b.strip()}
        m_extra = [b for b in extra_branches if b in merged]
        u_extra = [b for b in extra_branches if b not in merged]
        if m_extra:
            issues.append(("WARN", f"git: {len(m_extra)} merged branch(es) ready to delete ({', '.join(m_extra[:6])})"))
        if u_extra:
            issues.append(("WARN", f"git: {len(u_extra)} unmerged non-main branch(es) ({', '.join(u_extra[:6])}) — merge or record negative receipt and delete"))
    wts = [l[9:].strip() for l in _git(repo, "worktree", "list", "--porcelain").stdout.splitlines() if l.startswith("worktree ")]
    if len(wts) > 1:
        issues.append(("WARN", f"git: {len(wts) - 1} extra worktree(s) active — remove once merged/harvested"))
    return issues


def check_repo(repo: Path, *, check_git: bool = False, today: date | None = None) -> list[tuple[str, str]]:
    issues: list[tuple[str, str]] = []
    now_day = today or date.today()
    if (agents := _read(repo / "AGENTS.md")) is None:
        issues.append(("ERROR", "missing root AGENTS.md"))
    elif PERSONAL_HOME_RE.search(agents):
        issues.append(("WARN", "AGENTS.md contains hardcoded user-home path — keep repo boot file portable and move local paths to external config or docs/reference/environment.md"))
    for f in ("CLAUDE.md", ".claude/CLAUDE.md"):
        if (t := _read(repo / f)) and "@AGENTS.md" not in t and len(t.splitlines()) > 3:
            issues.append(("ERROR", f"{f} may shadow AGENTS.md (fold into AGENTS.md or use `@AGENTS.md`)"))

    docs = repo / "docs"
    if (docs / "RULINGS.md").is_file():
        issues.append(("WARN", "docs/RULINGS.md duplicates docs/CONSTRAINTS.md — fold into CONSTRAINTS.md and delete"))
    if (docs / "RESOURCES.md").is_file():
        issues.append(("WARN", "docs/RESOURCES.md duplicates centralized resource config — move repo-local paths to docs/reference/environment.md and delete"))
    if (goal := _read(docs / "GOAL.md") or "") and not re.search(r"\bG0\b", goal):
        issues.append(("ERROR", "docs/GOAL.md has no G0"))
    if (plan := _read(docs / "PLAN.md") or "") and (h2s := re.findall(r"^##\s+(.+)$", plan, re.M)) and not h2s[0].lower().startswith("now"):
        issues.append(("ERROR", f"docs/PLAN.md first ## section is '{h2s[0]}', expected 'Now'"))
    if plan:
        evictable, hdr = 0, None
        for ln in plan.splitlines():
            if not ln.lstrip().startswith("|"):
                hdr = None
                continue
            cells = [c.strip() for c in re.split(r"(?<!\\)\|", ln.strip().strip("|"))]
            if hdr is None:
                hdr = cells
            elif len(cells) == len(hdr) and not all(set(c) <= set("-: ") for c in cells):
                row = dict(zip(hdr, cells))
                st = next((row[k].strip() for k in ("State", "Status", "Standing", "Prio") if k in row and row[k].strip()), "")
                if st and EVICTABLE_RE.match(st):
                    evictable += 1
        if evictable:
            issues.append(("WARN", f"docs/PLAN.md has {evictable} completed/settled row(s) — evict done/stale items"))

    if cons := _read(docs / "CONSTRAINTS.md"):
        for raw_dt in EXPIRES_RE.findall(cons):
            try:
                exp = date.fromisoformat(raw_dt)
            except ValueError:
                issues.append(("WARN", f"docs/CONSTRAINTS.md has invalid Expires date ({raw_dt})"))
                continue
            if exp < now_day:
                issues.append(("WARN", f"docs/CONSTRAINTS.md has expired constraint (Expires: {raw_dt}) — remove or renew"))

    if findings := _read(docs / "FINDINGS.md"):
        m_closed = re.search(r"^##\s+Closed recipes[^\n]*\n(.*?)(?=^##\s+|\Z)", findings, re.S | re.M | re.I)
        if m_closed:
            hdr, missing_reopen, stale_closed = None, 0, 0
            for ln in m_closed.group(1).splitlines():
                if not ln.lstrip().startswith("|"):
                    hdr = None
                    continue
                cells = [c.strip() for c in re.split(r"(?<!\\)\|", ln.strip().strip("|"))]
                if hdr is None:
                    hdr = cells
                elif len(cells) == len(hdr) and not all(set(c) <= set("-: ") for c in cells):
                    row = dict(zip(hdr, cells))
                    row_txt = " ".join(cells)
                    reopen_col = next((row[k].strip() for k in row if re.search(r"reopen|leaves open", k, re.I)), "")
                    if not reopen_col:
                        missing_reopen += 1
                    if not FROZEN_RE.search(row_txt):
                        dts = []
                        for raw_dt in ISO_DATE_RE.findall(row_txt):
                            try:
                                dts.append(date.fromisoformat(raw_dt))
                            except ValueError:
                                pass
                        if not dts or (now_day - max(dts)).days > CLOSED_STALE_DAYS:
                            stale_closed += 1
            if missing_reopen:
                issues.append(("WARN", f"docs/FINDINGS.md has {missing_reopen} closed recipe row(s) missing Reopen-if condition"))
            if stale_closed:
                issues.append(("WARN", f"docs/FINDINGS.md has {stale_closed} closed recipe row(s) older than {CLOSED_STALE_DAYS}d (or undated, non-frozen) — re-verify if blocking"))

    for rel, limit in LINE_BUDGETS:
        if (txt := _read(repo / rel)) is not None and (n := len(txt.splitlines())) > limit:
            issues.append(("WARN", f"{rel} is {n} lines (budget ≤{limit}) — compact and move raw tables to docs/reference/"))

    md_files = ([repo / "AGENTS.md"] if (repo / "AGENTS.md").is_file() else []) + (sorted(docs.rglob("*.md")) if docs.is_dir() else [])
    for p in md_files:
        txt, rel = _read(p) or "", p.relative_to(repo).as_posix()
        for raw in LINK_RE.findall(txt):
            if "://" in raw or raw.startswith(("#", "mailto:")):
                continue
            target = raw.split("#", 1)[0].split("?", 1)[0]
            if target and not (p.parent / target).exists():
                issues.append(("ERROR", f"{rel}: broken link ({raw})"))

    if check_git:
        issues.extend(_check_git(repo))
    return issues


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="check_docs.py", description=__doc__)
    ap.add_argument("repo", help="repository path to check")
    ap.add_argument("--git", action="store_true", help="also warn on extra non-main branches and unharvested worktrees")
    o = ap.parse_args(argv)
    issues = check_repo(Path(o.repo).resolve(), check_git=o.git)
    for lvl, msg in issues:
        print(f"{lvl}: {msg}")
    errs = sum(1 for lvl, _ in issues if lvl == "ERROR")
    print(f"Summary: {errs} error(s), {len(issues) - errs} warning(s)")
    return 1 if errs else 0


if __name__ == "__main__":
    raise SystemExit(main())
