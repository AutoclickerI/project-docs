#!/usr/bin/env python3
"""Lean structural checker for a project-docs repository (run on demand; evidence, not a gate)."""
import datetime as dt
import re
import sys
from pathlib import Path

OWNER_DOCS = ("GOAL.md", "CONSTRAINTS.md", "RULINGS.md", "PLAN.md", "SOTA.md", "FINDINGS.md", "RESOURCES.md")
RULING_ID = re.compile(r"\bR-\d{8}-\d+\b")
LINK_RE = re.compile(r"\[[^\]\n]*\]\(([^)\s]+)\)")
LIVE_NUM = re.compile(r"\b\d+(?:\.\d+)?\s?(?:[GTM]i?B)\b[^|\n]*\b(?:free|used|avail)|\(\d+\s?%\)|\b\d+\s+cores\b|^##\s+Live\s+(?:inventory|status)\b", re.I | re.M)
EVICTABLE_RE = re.compile(r"^\W*(?:done|dropped|stopped|closed|landed|merged|completed?|finished|superseded|archived|fixed|shipped|retired|obsolete|non-?goal|n/a)\b", re.I)
PLAN_CELL_WARN_CHARS = 600


def _read(p: Path) -> str | None:
    return p.read_text(encoding="utf-8", errors="replace") if p.is_file() else None


def check_repo(repo: Path, today: dt.date | None = None) -> list[tuple[str, str]]:
    today = today or dt.date.today()
    issues: list[tuple[str, str]] = []
    agents = _read(repo / "AGENTS.md")
    if agents is None:
        issues.append(("ERROR", "missing root AGENTS.md"))
    else:
        for req in ("CONSTRAINTS", "RESOURCES", "PLAN"):
            if req not in agents:
                issues.append(("WARN", f"AGENTS.md does not reference {req}"))
    for f in ("CLAUDE.md", ".claude/CLAUDE.md"):
        if (t := _read(repo / f)) and "@AGENTS.md" not in t and len(t.splitlines()) > 3:
            issues.append(("ERROR", f"{f} may shadow AGENTS.md (fold into AGENTS.md or use `@AGENTS.md`)"))

    docs = repo / "docs"
    for name in OWNER_DOCS:
        if not (docs / name).is_file():
            issues.append(("WARN", f"missing docs/{name}"))
    if (goal := _read(docs / "GOAL.md") or "") and not re.search(r"\bG0\b", goal):
        issues.append(("ERROR", "docs/GOAL.md has no G0"))
    if (plan := _read(docs / "PLAN.md") or "") and (h2s := re.findall(r"^##\s+(.+)$", plan, re.M)) and not h2s[0].lower().startswith("now"):
        issues.append(("ERROR", f"docs/PLAN.md first ## section is '{h2s[0]}', expected 'Now'"))
    if plan:
        evictable, bloated, hdr = 0, 0, None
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
                if any(len(c) > PLAN_CELL_WARN_CHARS for c in cells):
                    bloated += 1
        if evictable:
            issues.append(("WARN", f"docs/PLAN.md has {evictable} completed/settled row(s) — evict done/stale/obsolete items (move receipts to FINDINGS.md/SOTA.md)"))
        if bloated:
            issues.append(("WARN", f"docs/PLAN.md has {bloated} oversized table row(s) (>{PLAN_CELL_WARN_CHARS} chars/cell) — rewrite cells in place and move history to FINDINGS.md"))
    if LIVE_NUM.search(_read(docs / "RESOURCES.md") or ""):
        issues.append(("WARN", "docs/RESOURCES.md appears to contain live capacity numbers"))

    rulings = _read(docs / "RULINGS.md") or ""
    defined_ids = set(re.findall(r"^##\s+(R-\d{8}-\d+)\b", rulings, re.M))
    for blk in re.split(r"(?=^##\s+R-\d{8}-\d+)", rulings, flags=re.M):
        if not (m_id := re.match(r"^##\s+(R-\d{8}-\d+)", blk)):
            continue
        kind = (re.search(r"^\s*-\s*Kind:\s*(\w+)", blk, re.M) or [None, ""])[1].lower()
        if kind in ("priority", "preference"):
            dates = re.findall(r"\b(20\d\d-\d\d-\d\d)\b", "\n".join(l for l in blk.splitlines() if "Confirmed:" in l) or blk)
            if dates and (today - max(dt.date.fromisoformat(d) for d in dates)).days > 7:
                issues.append(("WARN", f"docs/RULINGS.md {m_id.group(1)} ({kind}) due for review (last {max(dates)})"))

    md_files = ([repo / "AGENTS.md"] if (repo / "AGENTS.md").is_file() else []) + (sorted(docs.rglob("*.md")) if docs.is_dir() else [])
    for p in md_files:
        txt, rel = _read(p) or "", p.relative_to(repo).as_posix()
        for ln in txt.splitlines():
            if rel == "docs/RULINGS.md" and re.search(r"\b(?:dropped|superseded)\b", ln, re.I):
                continue
            for rid in sorted(set(RULING_ID.findall(ln))):
                if defined_ids and rid not in defined_ids:
                    issues.append(("ERROR", f"{rel}: dangling ruling ID {rid}"))
        for raw in LINK_RE.findall(txt):
            if "://" in raw or raw.startswith(("#", "mailto:")):
                continue
            target = raw.split("#", 1)[0].split("?", 1)[0]
            if target and not (p.parent / target).exists():
                issues.append(("ERROR", f"{rel}: broken link ({raw})"))
    return issues


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if not args or args[0] in ("-h", "--help"):
        print("Usage: check_docs.py <repo>", file=sys.stderr)
        return 2
    issues = check_repo(Path(args[0]).resolve())
    for lvl, msg in issues:
        print(f"{lvl}: {msg}")
    errs = sum(1 for lvl, _ in issues if lvl == "ERROR")
    print(f"Summary: {errs} error(s), {len(issues) - errs} warning(s)")
    return 1 if errs else 0


if __name__ == "__main__":
    raise SystemExit(main())
