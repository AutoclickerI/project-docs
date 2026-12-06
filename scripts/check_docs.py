#!/usr/bin/env python3
"""Lean structural checker for a project-docs repository (run on demand; evidence, not a gate)."""
import datetime as dt
import re
import sys
from pathlib import Path

OWNER_DOCS = ("GOAL.md", "CONSTRAINTS.md", "RULINGS.md", "PLAN.md", "SOTA.md", "FINDINGS.md", "RESOURCES.md")
RULING_ID = re.compile(r"\bR-\d{8}-\d+\b")
LINK_RE = re.compile(r"\[[^\]\n]*\]\(([^)\s]+)\)")
LIVE_NUM = re.compile(r"\b\d+(?:\.\d+)?\s?(?:[GTM]i?B)\b[^|\n]*\b(?:free|used|avail)|\(\d+\s?%\)|\b\d+\s+cores\b", re.I)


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
        t = _read(repo / f)
        if t and "@AGENTS.md" not in t and len(t.splitlines()) > 3:
            issues.append(("ERROR", f"{f} may shadow AGENTS.md (fold into AGENTS.md or use `@AGENTS.md`)"))

    docs = repo / "docs"
    for name in OWNER_DOCS:
        if not (docs / name).is_file():
            issues.append(("WARN", f"missing docs/{name}"))

    goal = _read(docs / "GOAL.md") or ""
    if goal and not re.search(r"\bG0\b", goal):
        issues.append(("ERROR", "docs/GOAL.md has no G0"))

    plan = _read(docs / "PLAN.md") or ""
    if plan:
        h2s = re.findall(r"^##\s+(.+)$", plan, re.M)
        if h2s and not h2s[0].lower().startswith("now"):
            issues.append(("ERROR", f"docs/PLAN.md first ## section is '{h2s[0]}', expected 'Now'"))

    res = _read(docs / "RESOURCES.md") or ""
    if res and LIVE_NUM.search(res):
        issues.append(("WARN", "docs/RESOURCES.md appears to contain live capacity numbers"))

    rulings = _read(docs / "RULINGS.md") or ""
    defined_ids = set(re.findall(r"^##\s+(R-\d{8}-\d+)\b", rulings, re.M))
    for blk in re.split(r"(?=^##\s+R-\d{8}-\d+)", rulings, flags=re.M):
        m_id = re.match(r"^##\s+(R-\d{8}-\d+)", blk)
        if not m_id:
            continue
        kind = (re.search(r"^\s*-\s*Kind:\s*(\w+)", blk, re.M) or [None, ""])[1].lower()
        if kind in ("priority", "preference"):
            dates = re.findall(r"\b(20\d\d-\d\d-\d\d)\b", "\n".join(l for l in blk.splitlines() if "Confirmed:" in l) or blk)
            if dates:
                try:
                    last = max(dt.date.fromisoformat(d) for d in dates)
                    if (today - last).days > 7:
                        issues.append(("WARN", f"docs/RULINGS.md {m_id.group(1)} ({kind}) due for review (last {last})"))
                except ValueError:
                    pass

    md_files = ([repo / "AGENTS.md"] if (repo / "AGENTS.md").is_file() else []) + (sorted(docs.rglob("*.md")) if docs.is_dir() else [])
    for p in md_files:
        txt = _read(p) or ""
        rel = p.relative_to(repo).as_posix()
        for rid in sorted(set(RULING_ID.findall(txt))):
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
