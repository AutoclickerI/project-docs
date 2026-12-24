#!/usr/bin/env python3
"""Lean structural & anti-bloat checker for a project-docs repository."""
import argparse
from datetime import date
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

LINK_RE = re.compile(r"\[[^\]\n]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
BACKTICK_MD_RE = re.compile(r"`([^`\n]+\.md(?:#[^`\n]*)?)`")
FENCE_RE = re.compile(r"```.*?```", re.S)
# A hyphen inside a compound (fixed-point, closed-loop) is not a status boundary.
EVICTABLE_RE = re.compile(
    r"^\W*(?:done|dropped|stopped|closed|landed|merged|completed?|finished|superseded|"
    r"archived|fixed|shipped|retired|obsolete|non-?goal|n/a)\b(?!-\w)", re.I,
)
EXPIRES_RE = re.compile(r"\bExpires:\s*(\d{4}-\d{2}-\d{2})\b", re.I)
ISO_DATE_RE = re.compile(r"\b(20\d{2}-\d{2}-\d{2})\b")
FROZEN_RE = re.compile(r"\b(?:frozen|never reopen|invariant)\b", re.I)
PERSONAL_HOME_RE = re.compile(r"(?:/home/[a-zA-Z0-9._-]+/|/Users/[a-zA-Z0-9._-]+/|[A-Za-z]:\\Users\\[a-zA-Z0-9._-]+\\)")
EPHEMERAL_TMP_LINK_RE = re.compile(r"^(?:/tmp/|~/tmp/|/home/[^/\s]+/tmp/|/Users/[^/\s]+/tmp/)")
ABS_LINK_RE = re.compile(r"^(?:/|~/|[A-Za-z]:[\\/])")
# Word-boundary dump/archive tokens (avoids false positives like `topology.md`).
FORBIDDEN_REF_NAME_RE = re.compile(
    r"(?:^|[_-])(?:archive|archived|logs?|dump|raw|diary|scratch|old|legacy)(?:$|[_.-])|\b20\d{6}\b",
    re.I,
)
CLOSED_STALE_DAYS = 14
LINE_BUDGETS = (
    ("AGENTS.md", 30),
    ("docs/PLAN.md", 120),
    ("docs/CONSTRAINTS.md", 120),
    ("docs/SOTA.md", 60),
    ("docs/FINDINGS.md", 250),
)
REF_MAX_FILES = 12
REF_MAX_FILE_LINES = 300
REF_MAX_TOTAL_LINES = 2000


def _read(p: Path) -> str | None:
    return p.read_text(encoding="utf-8", errors="replace") if p.is_file() else None


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)


def _strip_fences(text: str) -> str:
    return FENCE_RE.sub("", text)


def _local_target(raw: str) -> str:
    if "://" in raw or raw.startswith(("#", "mailto:")):
        return ""
    return unquote(raw.split("#", 1)[0].split("?", 1)[0])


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


def _ref_snapshot_at_commit(repo: Path, base_ref: str) -> dict[str, int] | None:
    """Return ``{rel_path: line_count}`` for ``docs/reference/**/*.md`` at ``base_ref``, or None if unavailable."""
    # NUL delimiters also disable Git's quoting of non-ASCII paths.
    ls = _git(repo, "ls-tree", "-rz", "--name-only", base_ref, "docs/reference")
    if ls.returncode != 0:
        return None
    snap: dict[str, int] = {}
    for rel in ls.stdout.split("\0"):
        if not rel.endswith(".md"):
            continue
        blob = _git(repo, "show", f"{base_ref}:{rel}")
        if blob.returncode != 0:
            return None
        snap[rel] = len(blob.stdout.splitlines())
    return snap


def _check_ref_ratchet(repo: Path, cur_refs: dict[str, int], base_ref: str) -> list[tuple[str, str]]:
    """Independently ratchet file count, aggregate lines, and each file's excess lines against base_ref."""
    issues: list[tuple[str, str]] = []
    base = _ref_snapshot_at_commit(repo, base_ref)
    if base is None:
        return [("ERROR", f"ratchet({base_ref}): cannot read Git baseline for docs/reference/")]
    cur_count, base_count = len(cur_refs), len(base)
    if cur_count > REF_MAX_FILES and cur_count > base_count:
        issues.append(("ERROR", f"ratchet({base_ref}): docs/reference/ file count grew {base_count} -> {cur_count} (limit ≤{REF_MAX_FILES})"))
    cur_tot, base_tot = sum(cur_refs.values()), sum(base.values())
    if cur_tot > REF_MAX_TOTAL_LINES and cur_tot > base_tot:
        issues.append(("ERROR", f"ratchet({base_ref}): docs/reference/ total lines grew {base_tot} -> {cur_tot} (limit ≤{REF_MAX_TOTAL_LINES})"))
    for rel, n in sorted(cur_refs.items()):
        if n > REF_MAX_FILE_LINES and n > base.get(rel, 0):
            issues.append(("ERROR", f"ratchet({base_ref}): {rel} grew {base.get(rel, 0)} -> {n} lines (limit ≤{REF_MAX_FILE_LINES})"))
    return issues


def _reachable_refs(repo: Path, docs: Path, ref_files: list[Path]) -> set[Path]:
    """Graph reachability from AGENTS.md and top-level docs/*.md via links or backtick .md paths."""
    ref_set = {p.resolve() for p in ref_files}
    roots = ([repo / "AGENTS.md"] if (repo / "AGENTS.md").is_file() else []) + (
        sorted(p for p in docs.glob("*.md") if p.is_file()) if docs.is_dir() else []
    )
    visited: set[Path] = set()
    queue: list[Path] = [p.resolve() for p in roots]
    while queue:
        src = queue.pop(0)
        if src in visited or not src.is_file():
            continue
        visited.add(src)
        txt = _strip_fences(_read(src) or "")
        # Markdown links resolve from the source file. Inline paths may be repo-relative.
        targets = [(_local_target(raw), (src.parent,)) for raw in LINK_RE.findall(txt)]
        targets.extend((raw.split("#", 1)[0], (src.parent, repo, docs)) for raw in BACKTICK_MD_RE.findall(txt))
        for target, bases in targets:
            if not target or "://" in target or ABS_LINK_RE.match(target):
                continue
            for base_dir in bases:
                cand = base_dir / target
                if not cand.is_file():
                    continue
                cand = cand.resolve()
                if cand in ref_set and cand not in visited:
                    queue.append(cand)
                    break
    return visited & ref_set


def check_repo(
    repo: Path,
    *,
    check_git: bool = False,
    ratchet_base: str | None = None,
    today: date | None = None,
) -> list[tuple[str, str]]:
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
    if (goal := _read(docs / "GOAL.md")) is not None and not re.search(r"\bG0\b", goal):
        issues.append(("ERROR", "docs/GOAL.md has no G0"))

    plan = _read(docs / "PLAN.md")
    if plan is None:
        issues.append(("ERROR", "missing docs/PLAN.md (required crash-safe live state with ## Now)"))
    else:
        plan = _strip_fences(plan)
        h2s = re.findall(r"^##[ \t]+(.+)$", plan, re.M)
        if not h2s or not re.match(r"now\b", h2s[0], re.I):
            found = f"'{h2s[0]}'" if h2s else "none"
            issues.append(("ERROR", f"docs/PLAN.md first ## section is {found}, expected 'Now'"))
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
            issues.append(("WARN", f"{rel} is {n} lines (budget ≤{limit}) — compact and keep raw logs/tables as data artifacts with commit:path receipts"))

    # Bounded docs/reference/ anti-bloat checks
    ref_dir = docs / "reference"
    if ref_dir.is_dir():
        ref_files = sorted(p for p in ref_dir.rglob("*.md") if p.is_file())
        ref_counts = {p.relative_to(repo).as_posix(): len((_read(p) or "").splitlines()) for p in ref_files}
        if len(ref_files) > REF_MAX_FILES:
            issues.append(("WARN", f"docs/reference/ has {len(ref_files)} files (budget ≤{REF_MAX_FILES}) — prune stale/superseded docs; git keeps history"))
        tot_ref = sum(ref_counts.values())
        if tot_ref > REF_MAX_TOTAL_LINES:
            issues.append(("WARN", f"docs/reference/ totals {tot_ref} lines (budget ≤{REF_MAX_TOTAL_LINES}) — move raw logs/tables out of Markdown"))
        for p in ref_files:
            rel = p.relative_to(repo).as_posix()
            n = ref_counts[rel]
            if n > REF_MAX_FILE_LINES:
                issues.append(("WARN", f"{rel} is {n} lines (budget ≤{REF_MAX_FILE_LINES}) — compact or store raw data outside docs/"))
            if FORBIDDEN_REF_NAME_RE.search(p.stem):
                issues.append(("WARN", f"{rel}: archive/log/dated dump filename — commit history in git and delete Markdown dump"))
        reachable = _reachable_refs(repo, docs, ref_files)
        for p in ref_files:
            if p.resolve() not in reachable:
                issues.append(("WARN", f"{p.relative_to(repo).as_posix()}: unreachable orphan reference doc (not linked from AGENTS.md or top-level docs)"))
        if ratchet_base and ref_counts:
            issues.extend(_check_ref_ratchet(repo, ref_counts, ratchet_base))

    md_files = ([repo / "AGENTS.md"] if (repo / "AGENTS.md").is_file() else []) + (sorted(docs.rglob("*.md")) if docs.is_dir() else [])
    for p in md_files:
        txt, rel = _strip_fences(_read(p) or ""), p.relative_to(repo).as_posix()
        for raw in LINK_RE.findall(txt):
            target = _local_target(raw)
            if not target:
                continue
            if EPHEMERAL_TMP_LINK_RE.match(target):
                issues.append(("ERROR", f"{rel}: ephemeral tmp link ({raw})"))
            elif ABS_LINK_RE.match(target):
                if Path(target).exists():
                    issues.append(("WARN", f"{rel}: non-portable absolute link ({raw})"))
                else:
                    issues.append(("ERROR", f"{rel}: broken link ({raw})"))
            elif not (p.parent / target).exists():
                issues.append(("ERROR", f"{rel}: broken link ({raw})"))

    if check_git:
        issues.extend(_check_git(repo))
    return issues


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="check_docs.py", description=__doc__,
                                 usage="%(prog)s [-h] repo [--git] [--ratchet[=BASE]]")
    ap.add_argument("repo", help="repository path to check")
    ap.add_argument("--git", action="store_true", help="also warn on extra non-main branches and unharvested worktrees")
    ap.add_argument("--ratchet", nargs="?", const="HEAD", default=None, metavar="BASE",
                    help="fail on over-budget growth in docs/reference/ vs HEAD (use --ratchet=BASE for another revision)")
    # Reserve the only positional argument for repo in `--ratchet <repo>`.
    # Keep accepting the original two-argument `--ratchet BASE <repo>` form.
    args = list(sys.argv[1:] if argv is None else argv)
    if "--ratchet" in args and sum(not arg.startswith("-") for arg in args) == 1:
        args[args.index("--ratchet")] = "--ratchet=HEAD"
    o = ap.parse_args(args)
    issues = check_repo(Path(o.repo).resolve(), check_git=o.git, ratchet_base=o.ratchet)
    for lvl, msg in issues:
        print(f"{lvl}: {msg}")
    errs = sum(1 for lvl, _ in issues if lvl == "ERROR")
    print(f"Summary: {errs} error(s), {len(issues) - errs} warning(s)")
    return 1 if errs else 0


if __name__ == "__main__":
    raise SystemExit(main())
