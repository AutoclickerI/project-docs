#!/usr/bin/env python3
"""Check a repository's project docs against the project-docs format: a tool for an init or a restructure, run on
demand. What it reports is evidence for the agent doing that work, not a gate.

Errors: a missing AGENTS.md, AGENTS.md not pointing to CONSTRAINTS or RESOURCES, a CLAUDE.md that hides
AGENTS.md, PLAN Now not first in PLAN, a goal tree without G0, a plan item citing an undefined subgoal, a
dangling RULINGS id, a broken relative link.
Warnings: a missing docs/ file of the seven, old root-level layout, missing sections (GOAL
target, PLAN levers, SOTA baseline, FINDINGS closed recipes and failures, CONSTRAINTS hard limits, decision
rights and boundary cases), decision rights in GOAL (move them to CONSTRAINTS), missing Setup or Inventory in docs/reference/environment.md when it exists,
Setup/Inventory/Consumers headings in RESOURCES (move them to environment.md), AGENTS.md not linking PLAN
Now, CONSTRAINTS and RESOURCES, AGENTS.md, CONSTRAINTS or RESOURCES repeating the global
instructions, live capacity numbers in RESOURCES, superseded or due RULINGS entries, unknown ruling kinds,
rules without a class or source tag or out of order, owner rules whose cited rulings record no confirmation, RULINGS entries
without a source, owner attributions without a RULINGS id, restated text, plan rows
that serve no subgoal, closed recipes without a mechanism, what they leave open or a receipt, and listed
consumers outside the repo that cite moved docs or bring back a dropped rule.
Info: plan states outside the vocabulary, reference docs without a 'Serves: G<k>' line, a PLAN without a
'Serves' column, a closed-recipes table without its mechanism, leaves-open or receipt column.
Consumers are listed only in docs/reference/environment.md; RESOURCES needs no sections and may simply
inherit the global resource list.
"""
import argparse
import datetime as dt
import glob
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

OWNER_DOCS = ["GOAL", "CONSTRAINTS", "RULINGS", "PLAN", "SOTA", "FINDINGS", "RESOURCES"]
REQUIRED = [f"{d}.md" for d in OWNER_DOCS]
SECTIONS = {
    "GOAL.md": ["Target"],
    "PLAN.md": ["Levers"],
    "reference/environment.md": ["Setup", "Inventory"],
    "SOTA.md": ["Baseline"],
    "FINDINGS.md": ["Closed recipes", "Failures"],
    "CONSTRAINTS.md": ["Hard limits", "Decision rights", "Boundary cases"],
}
CLASS_TAGS = {"hard", "owner"}
ANNOTATED = re.compile(r"\bR-\d{8}-\d+\b|superseded|not a rule|dropped agent rules", re.I)
BOOT = ["AGENTS.md", "docs/CONSTRAINTS.md", "docs/RESOURCES.md"]   # AGENTS.md and the docs it points to first
GLOBAL_FILES = [Path.home() / ".claude" / "CLAUDE.md", Path.home() / ".codex" / "AGENTS.md"]
LIVE_NUMBER = re.compile(r"\b\d+(?:\.\d+)?\s?(?:[GTM]i?B)\b[^|\n]*\b(?:free|used|avail)|\(\d+\s?%\)|\b\d+\s+cores\b"
                         r"|\b\d+\s?[GT]i?B\s+(?:of\s+)?RAM\b", re.I)
PLAN_STATE = re.compile(r"(?:active|next)\b.*|parked:\s*\S.*", re.I)
CLAUDE_FILES = ["CLAUDE.md", ".claude/CLAUDE.md", "CLAUDE.local.md"]
RULING_ID = re.compile(r"\bR-\d{8}-\d+\b")
ISO_DATE = re.compile(r"\b(20\d\d)-(\d\d)-(\d\d)\b")
GOAL_ID = re.compile(r"\bG(?:\d+|[A-Z])\b")  # G0..Gn, or a lettered subgoal such as GF
TAG = re.compile(r"\[([^\]\n]{2,160})\](?!\()")
LINK = re.compile(r"\[[^\]\n]*\]\(([^)\s]+)\)")
UNTAGGED_SECTIONS = re.compile(r"not constraints|open questions|boundary cases|dropped|history", re.I)
SKIP_DIRS = {".git", "node_modules", "target", ".venv", "venv", "__pycache__", "work"}


class Report:
    def __init__(self):
        self.items = []

    def add(self, level, area, msg):
        self.items.append((level, area, msg))

    def count(self, level):
        return sum(1 for lvl, _, _ in self.items if lvl == level)


def read(path):
    return path.read_text(errors="replace") if path.is_file() else None


def list_items(text):
    """Yield (line_no, heading, item_text) for top-level list items, with continuation lines."""
    heading, item, start = "", None, 0
    for no, line in enumerate(text.splitlines() + [""], 1):
        top = re.match(r"(?:[-*]|\d+\.)\s+\S", line)
        if line.startswith("#") or top or not line.strip() or line.startswith("|"):
            if item is not None:
                yield start, heading, item
                item = None
            if line.startswith("#"):
                heading = line.lstrip("#").strip()
            elif top:
                item, start = line, no
        elif item is not None:
            item += " " + line.strip()


def table_rows(text):
    """Yield (line_no, header_cells, row_cells) for every markdown table data row."""
    header = None
    for no, line in enumerate(text.splitlines(), 1):
        if not line.lstrip().startswith("|"):
            header = None
            continue
        cells = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
        if header is None:
            header = cells
        elif all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
            continue
        else:
            yield no, header, cells


def section(text, title):
    """Text of the first heading whose title starts with `title`, up to the next heading of the same or higher level."""
    m = re.search(rf"^(#+)\s*{title}\b.*$", text or "", re.I | re.M)
    if not m:
        return None
    level = len(m.group(1))
    rest = text[m.end():]
    end = re.search(rf"^#{{1,{level}}}\s", rest, re.M)
    return rest[:end.start()] if end else rest


def constraints_text(repo):
    text = read(repo / "docs" / "CONSTRAINTS.md")
    return (text, "docs/CONSTRAINTS.md") if text is not None else (None, None)


def check_layout(repo, rep):
    if not (repo / "AGENTS.md").is_file():
        rep.add("ERROR", "layout", "missing AGENTS.md at the repo root")
    for name in REQUIRED:
        if not (repo / "docs" / name).is_file():
            rep.add("WARN", "layout", f"missing docs/{name} (the set has seven docs)")
        if (repo / name).is_file():
            rep.add("WARN", "layout", f"{name} is at the repo root; move it to docs/ (git mv)")


def check_sections(repo, rep):
    """Check doc sections, including optional environment docs, and flag misplaced resource details."""
    for name, titles in SECTIONS.items():
        text = read(repo / "docs" / name)
        if text is None:
            continue
        for title in titles:
            if not re.search(rf"^#+\s*{title}\b", text, re.I | re.M):
                rep.add("WARN", "sections", f"docs/{name} has no '## {title}' section")
    if section(read(repo / "docs" / "GOAL.md"), "Decision rights") is not None:
        rep.add("WARN", "sections", "docs/GOAL.md has a '## Decision rights' section; move it to docs/CONSTRAINTS.md, "
                "where every limit, reservations included, binds")
    resources = read(repo / "docs" / "RESOURCES.md")
    for title in ("Setup", "Inventory", "Consumers"):
        if section(resources, title) is not None:
            rep.add("WARN", "resources", f"docs/RESOURCES.md has a '## {title}' section; "
                    "move it to docs/reference/environment.md")


def imports_agents_only(path, directory):
    """A CLAUDE.md whose only content is `@AGENTS.md` (Claude Code's import) loads the boot file instead of hiding it."""
    lines = [l.strip() for l in (read(path) or "").splitlines() if l.strip() and not l.strip().startswith("<!--")]
    return lines == ["@AGENTS.md"] and (directory / "AGENTS.md").is_file()


def check_boot(repo, rep):
    agents = read(repo / "AGENTS.md") or ""
    for name in BOOT[1:]:
        if agents and name not in agents:
            rep.add("ERROR", "boot", f"AGENTS.md does not point to {name}")
    home_claude = (Path.home() / ".claude" / "CLAUDE.md").resolve()
    for d in [repo] + list(repo.parents):
        for f in CLAUDE_FILES:
            p = d / f
            if p.is_file() and p.resolve() != home_claude and not imports_agents_only(p, d):
                where = "in the repo" if d == repo else "above the repo"
                rep.add("ERROR", "boot", f"{p} {where} makes Claude Code read it instead of AGENTS.md; "
                        "move its content to AGENTS.md (or its owner file) and delete it")


def check_now(repo, rep):
    """PLAN "Now" holds the owner's order and the work in flight: first in PLAN and linked from the top of AGENTS.md."""
    text = read(repo / "docs" / "PLAN.md")
    if text is None:
        return
    lines = text.splitlines()
    heads = [(no, line[3:].strip()) for no, line in enumerate(lines) if line.startswith("## ")]
    if not any(re.match(r"Now\b", title) for _, title in heads):
        rep.add("WARN", "now", "docs/PLAN.md has no '## Now' block (the owner's order, the critical chain, work in "
                "flight, parked work); a compacted agent has nothing binding to re-read")
        return
    if not re.match(r"Now\b", heads[0][1]):
        rep.add("ERROR", "now", "docs/PLAN.md '## Now' is not PLAN's first section")
        return
    restated = [title for _, title in heads[1:] if re.match(r"(Status|Priority|Critical path)\b", title, re.I)]
    if restated:
        rep.add("WARN", "now", "docs/PLAN.md has " + ", ".join(f"'## {title}'" for title in restated) + " beside Now; "
                "the order, the chain and the work in flight have one owner (Now), and a second copy drifts")
    if "PLAN.md#now" not in (read(repo / "AGENTS.md") or ""):
        rep.add("WARN", "now", "AGENTS.md does not link docs/PLAN.md#now, where an agent starts")


def goal_ids(repo, rep):
    text = read(repo / "docs" / "GOAL.md")
    if text is None:
        return set()
    ids = set(re.findall(r"^#+\s*(G\d+)\b", text, re.M))
    for _, _, cells in table_rows(text):
        ids.update(c for c in cells if GOAL_ID.fullmatch(c))
    if "G0" not in ids:
        rep.add("ERROR", "goal", "docs/GOAL.md defines no G0 (a '## G0 — ...' heading)")
    if not ids - {"G0"}:
        rep.add("WARN", "goal", "docs/GOAL.md defines no subgoals (G1..Gn in the ranked table)")
    return ids


def check_plan(repo, rep, ids):
    text = read(repo / "docs" / "PLAN.md")
    if text is None or not ids:
        return
    saw_serves, missing, bad_state = False, [], []
    # A separate project the owner authorized keeps its own goal file under docs/<project>/ (invariant 1).
    projects = {p.parent.name for p in (repo / "docs").glob("*/GOAL.md")}
    for no, header, cells in table_rows(text):
        col = next((i for i, h in enumerate(header) if h.lower().startswith("serves")), None)
        if col is None:
            continue
        scol = next((i for i, h in enumerate(header) if h.lower() == "state"), None)
        if scol is not None and scol < len(cells) and not PLAN_STATE.fullmatch(cells[scol].strip("`* ")):
            bad_state.append(f"docs/PLAN.md:{no}: '{cells[scol][:40]}'")
        saw_serves = True
        cell = cells[col] if col < len(cells) else ""
        cited = GOAL_ID.findall(cell)
        if not cited and not projects & set(re.findall(r"[\w-]+", cell)):
            missing.append(f"docs/PLAN.md:{no}")
        for gid in cited:
            if gid not in ids:
                rep.add("ERROR", "goal", f"docs/PLAN.md:{no} serves {gid}, which docs/GOAL.md does not define")
    if not saw_serves:
        rep.add("INFO", "goal", "docs/PLAN.md has no table with a 'Serves' column; tie each item to a subgoal")
    if missing:
        rep.add("WARN", "goal", f"{len(missing)} plan row(s) serve no subgoal, e.g. {missing[0]}")
    for b in bad_state[:10]:
        rep.add("INFO", "plan", f"state is not active, next or 'parked: <blocker>': {b}; a negative result "
                "goes to FINDINGS 'Closed recipes', a finished row is deleted")


def check_closed(repo, rep):
    text = read(repo / "docs" / "FINDINGS.md")
    for no, header, cells in table_rows(text or ""):
        low = [h.lower() for h in header]
        if not any(h.startswith("recipe") for h in low):
            continue
        for need in ("mechanism", "leaves open", "receipt"):
            col = next((i for i, h in enumerate(low) if h.startswith(need)), None)
            if col is None:
                rep.add("INFO", "plan", f"docs/FINDINGS.md:{no}: closed-recipes table has no '{need}' column")
                return
            if col >= len(cells) or cells[col].strip(" -—") == "":
                rep.add("WARN", "plan", f"docs/FINDINGS.md:{no}: closed recipe without {need}")


def check_serves(repo, rep, files):
    for path in files:
        rel = path.relative_to(repo)
        if rel.parts[:2] == ("docs", "reference") or path.name == "FOCUS.md":
            head = "\n".join((files[path] or "").splitlines()[:10])
            if not re.search(r"Serves:\s*" + GOAL_ID.pattern.removeprefix(r"\b"), head):
                rep.add("INFO", "goal", f"{rel} has no 'Serves: G<k>' line near the top")


def check_constraints(repo, rep, owner, have_rulings):
    text, rel = constraints_text(repo)
    if text is None:
        return
    untagged, unsourced, unclassed, misclassed, numbers = [], [], [], [], []
    owner_cites = []        # (rule number, line, cited RULINGS ids) for every rule sourced to the owner
    in_hard = None
    for no, heading, item in list_items(text):
        if re.search(r"hard limits", heading, re.I):
            in_hard = True
        elif re.search(r"below g0|owner rules|project rules|['’]s rules\b", heading, re.I):
            in_hard = False
        if UNTAGGED_SECTIONS.search(heading):
            continue
        if re.search(r"decision rights", heading, re.I) and re.match(r"[^:]*:\s*none\b", item, re.I):
            continue        # 'Reserved for <Owner>: none beyond the global list' reserves and grants nothing
        tags = TAG.findall(item) + TAG.findall(heading)
        sources = [t for t in tags if t.strip().lower() not in CLASS_TAGS]
        numbered = re.match(r"(\d+)\.\s", item)
        if numbered:
            numbers.append((int(numbered.group(1)), no))
            cls = {t.strip().lower() for t in TAG.findall(item)} & CLASS_TAGS
            from_owner = any(owner.lower() in s.lower() for s in sources) if owner else cls == {"owner"}
            if from_owner:
                owner_cites.append((numbered.group(1), no, RULING_ID.findall(item)))
            if not cls:
                unclassed.append(f"{rel}:{no}: rule {numbered.group(1)}")
            elif in_hard is not None and cls != ({"hard"} if in_hard else {"owner"}):
                misclassed.append(f"{rel}:{no}: rule {numbered.group(1)} is [{'/'.join(cls)}] in the "
                                  f"{'hard limits' if in_hard else 'owner rules'} section")
        if not sources:
            untagged.append(f"{rel}:{no}: {item[:90]}")
        elif owner and have_rulings and any(owner.lower() in t.lower() for t in sources):
            if not RULING_ID.search(item) and not RULING_ID.search(heading):
                unsourced.append(f"{rel}:{no}: {item[:90]}")
    if unclassed:
        rep.add("WARN", "rules", f"{len(unclassed)} rule(s) without a [hard] or [owner] class tag, e.g. {unclassed[0]}")
    for m in misclassed[:5]:
        rep.add("WARN", "rules", m)
    out_of_order = [f"rule {a} before rule {b} (line {lb})" for (a, _), (b, lb) in zip(numbers, numbers[1:]) if b <= a]
    if out_of_order:
        rep.add("WARN", "rules", f"rules are not in ascending order ({out_of_order[0]}); renumber hard limits first, "
                "then owner rules, and add a 'Renumbered <date> (old→new): ...' line")
    for line in untagged[:15]:
        rep.add("WARN", "rules", f"rule without a source tag: {line}")
    if len(untagged) > 15:
        rep.add("WARN", "rules", f"... {len(untagged) - 15} more untagged rules")
    if unsourced:
        rep.add("WARN", "rules", f"{len(unsourced)} [{owner}] rule(s) cite no RULINGS id, e.g. {unsourced[0]}")
    check_confirmed(repo, rep, rel, owner_cites)


# A bare yes takes its sense from the question, so it names no effect.
BARE_YES = {"yes", "y", "ok", "okay", "approved", "confirmed", "네", "예", "응"}
QUOTED_ANSWER = re.compile(r'"([^"]*)"|“([^”]*)”')
NOT_A_YES = re.compile(r"\?|\b(?:no|not|none|n/?a|tbd|pending|maybe|perhaps|unclear|unsure|unconfirmed|unanswered"
                       r"|declined|rejected|refused|deferred|later|awaiting)\b"
                       r"|아니|아뇨|보류|미정|미확인|거절|모르|글쎄", re.I)


def confirmed_line(entry):
    """The 'Confirmed:' value when it records a dated yes naming the entry's effect."""
    m = re.search(r"^\s*-\s*Confirmed\s*:(.*)$", entry, re.M | re.I)
    value = m.group(1).strip() if m else ""
    unquoted = QUOTED_ANSWER.sub(" ", value)
    date = ISO_DATE.search(unquoted)
    if not date or NOT_A_YES.search(unquoted):
        return None
    try:
        dt.date.fromisoformat(date.group())
    except ValueError:
        return None
    # The answer: quoted words, or words pointing at the entry's own quote ("in the words", "the selected option").
    answer = any((straight or curly).strip() for straight, curly in QUOTED_ANSWER.findall(value))
    rest = re.findall(r"\w+", ISO_DATE.sub(" ", unquoted))
    return value if answer or any(w.lower() not in BARE_YES for w in rest) else None


def check_confirmed(repo, rep, rel, owner_cites):
    """A rule from the owner's words exists only after their yes to every cited ruling."""
    text = read(repo / "docs" / "RULINGS.md")
    if text is None:
        return
    entries = {}
    for chunk in re.split(r"^#+\s*(?=R-\d{8}-\d+)", text, flags=re.M)[1:]:
        entries[chunk.split()[0]] = chunk
    confirmed = {rid for rid, body in entries.items() if confirmed_line(body)}
    for n, no, ids in owner_cites:
        missing = sorted(set(ids) - confirmed)
        if missing:
            rep.add("WARN", "rules", f"rule {n} ({rel}:{no}) cites unconfirmed RULINGS entries: {', '.join(missing)}")


def check_rulings(repo, rep, files):
    text = read(repo / "docs" / "RULINGS.md")
    defined = set(re.findall(r"^#+\s*(R-\d{8}-\d+)", text or "", re.M))
    entries = re.split(r"^#+\s*(?=R-\d{8}-\d+)", text or "", flags=re.M)[1:]
    nosource = [e.split()[0] for e in entries if not re.search(r"^\s*-\s*Source\b", e, re.M | re.I)]
    stale = [e.split()[0] for e in entries if re.search(r"\bsuperseded\b", e, re.I)]
    if stale:
        rep.add("WARN", "rulings", f"{len(stale)} ruling(s) marked superseded, e.g. {stale[0]}; delete superseded "
                "entries and rewrite changed effects to the current state (git keeps the old text)")
    if nosource:
        rep.add("WARN", "rulings", f"{len(nosource)} ruling(s) without a 'Source:' line, e.g. {nosource[0]}")
    for path, body in files.items():
        if path.name == "RULINGS.md":
            continue
        for no, line in enumerate(body.splitlines(), 1):
            for rid in RULING_ID.findall(line):
                if rid not in defined:
                    rep.add("ERROR", "rulings", f"{path.relative_to(repo)}:{no} cites {rid}, which no RULINGS entry defines")


AGED_KINDS = {"priority", "preference"}   # quick steers that drift; other kinds come due on events
KINDS = AGED_KINDS | {"goal", "judgment", "temporary", "grant", "reservation"}   # doc-set.md's RULINGS Kind


def check_due(repo, rep, max_age, today):
    """Decisions come due by kind: priority, preference and untyped entries max_age days after the owner last stated
    or confirmed them (the ID date or a date in a yes on 'Confirmed:'); other kinds come due on events. Warns on an
    unknown kind, which would otherwise never come due."""
    text = read(repo / "docs" / "RULINGS.md")
    if text is None:
        return
    due, untyped = [], 0
    for chunk in re.split(r"^#+\s*(?=R-\d{8}-\d+)", text, flags=re.M)[1:]:
        rid = chunk.split()[0]
        kind = re.search(r"^\s*-\s*Kind\s*:\s*([a-z]+)", chunk, re.M | re.I)
        kind = kind.group(1).lower() if kind else None
        untyped += kind is None
        if kind is not None and kind not in KINDS:
            rep.add("WARN", "rulings", f"{rid} has unknown Kind {kind!r}; use one of {', '.join(sorted(KINDS))}")
        if kind is not None and kind not in AGED_KINDS:
            continue
        confirmation = QUOTED_ANSWER.sub(" ", confirmed_line(chunk) or "")
        dates = [rid[2:6] + "-" + rid[6:8] + "-" + rid[8:10]] + ["-".join(d) for d in ISO_DATE.findall(confirmation)]
        valid = []
        for d in dates:
            try:
                valid.append(dt.date.fromisoformat(d))
            except ValueError:
                pass
        if valid and (today - max(valid)).days > max_age:
            due.append(rid)
    if due:
        more = ", ..." if len(due) > 8 else ""
        rep.add("WARN", "due", f"{len(due)} priority, preference or untyped decision(s) last stated or confirmed over "
                f"{max_age} days ago ({', '.join(due[:8])}{more}); grill the owner about them")
    if untyped:
        rep.add("INFO", "due", f"{untyped} RULINGS entr(y/ies) without 'Kind:'; each counts as aged until typed")


def check_attributions(repo, rep, owner, files):
    if not owner:
        return
    o = re.escape(owner)
    pat = re.compile(
        rf"\b{o}\b[^.\n]{{0,40}}\b(said|says|ruled|ruling|rulings|asked|wants|wanted|decided|verbatim|corrected|confirmed|dropped)\b"
        rf"|\b{o},?\s+(\d{{1,2}}:\d|\d{{4}}-\d\d-\d\d|(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d)",
        re.I,
    )
    held = re.compile(rf"hold by {o}\b[^|\n]*[\"“][^\"”|\n]{{3,}}[\"”]", re.I)   # a one-time hold quotes its words
    hits = []
    for path, body in files.items():
        if path.name in ("RULINGS.md", "CONSTRAINTS.md"):
            continue
        for no, line in enumerate(body.splitlines(), 1):
            prose = re.sub(r"\[[^\]]*\]\([^)]*\)", "", line)   # a link to a doc such as [RULINGS](...) attributes nothing
            if pat.search(prose) and not RULING_ID.search(line) and not held.search(line):
                hits.append(f"{path.relative_to(repo)}:{no}: {line.strip()[:100]}")
    if hits:
        rep.add("WARN", "attribution", f"{len(hits)} line(s) attribute words to {owner} without a RULINGS id")
        for h in hits[:10]:
            rep.add("WARN", "attribution", "  " + h)


def consumer_paths(repo):
    """Files listed under 'Consumers' in the optional docs/reference/environment.md only."""
    paths = []
    sec = section(read(repo / "docs" / "reference" / "environment.md"), "Consumers")
    for pat in re.findall(r"`([~/][^`]+)`", sec or ""):
        paths += [Path(p) for p in sorted(glob.glob(os.path.expanduser(pat), recursive=True)) if os.path.isfile(p)]
    return list(dict.fromkeys(paths))


def dropped_patterns(repo):
    """(regex, label) for each RULINGS 'Dropped agent rules' row that has a Match cell."""
    text = read(repo / "docs" / "RULINGS.md")
    out = []
    for _, header, cells in table_rows(section(text, "Dropped agent rules") or ""):
        col = next((i for i, h in enumerate(header) if h.lower().startswith("match")), None)
        if col is not None and col < len(cells) and cells[col].strip("` "):
            try:
                out.append((re.compile(cells[col].strip("` "), re.I), cells[0][:60]))
            except re.error as e:
                out.append((None, f"bad Match regex {cells[col]!r}: {e}"))
    return out


def check_consumers(repo, rep, files):
    consumers = consumer_paths(repo)
    patterns = dropped_patterns(repo)
    for rx, label in patterns:
        if rx is None:
            rep.add("WARN", "consumers", label)
    patterns = [(rx, label) for rx, label in patterns if rx is not None]
    moved = [d for d in OWNER_DOCS if (repo / "docs" / f"{d}.md").is_file() and not (repo / f"{d}.md").exists()]
    bare = re.compile(rf"(?<![\w/.-])({'|'.join(moved)})\.md") if moved else None
    absolute = re.compile(rf"{re.escape(str(repo))}/([\w./-]+\.md)")
    dead, back = [], []
    for path in consumers:
        try:
            body = path.read_text(errors="replace") if path.stat().st_size < 4_000_000 else ""
        except OSError:
            continue
        for no, line in enumerate(body.splitlines(), 1):
            if bare and bare.search(line):
                dead.append(f"{path}:{no}: {bare.search(line).group(0)} (now docs/)")
            for rel in absolute.findall(line):
                if not (repo / rel).exists():
                    dead.append(f"{path}:{no}: {repo}/{rel} does not exist")
            if not ANNOTATED.search(line):
                for rx, label in patterns:
                    if rx.search(line):
                        back.append(f"{path}:{no}: '{rx.search(line).group(0)}' ({label})")
    owner_files = {p: b for p, b in files.items() if p.name != "RULINGS.md"}
    for path, body in owner_files.items():
        for no, line in enumerate(body.splitlines(), 1):
            if not ANNOTATED.search(line):
                for rx, label in patterns:
                    if rx.search(line):
                        back.append(f"{path.relative_to(repo)}:{no}: '{rx.search(line).group(0)}' ({label})")
    if consumers:
        rep.add("INFO", "consumers", f"scanned {len(consumers)} consumer file(s), {len(patterns)} dropped-rule pattern(s)")
    for d in dead[:10]:
        rep.add("WARN", "consumers", f"moved or missing doc: {d}")
    if len(dead) > 10:
        rep.add("WARN", "consumers", f"... {len(dead) - 10} more moved-doc references")
    for b in back[:10]:
        rep.add("WARN", "consumers", f"dropped rule restated: {b}")
    if len(back) > 10:
        rep.add("WARN", "consumers", f"... {len(back) - 10} more restated dropped rules")


def anchors(text):
    """GitHub's heading slugs (lowercase, punctuation dropped, spaces to hyphens, repeats numbered) plus HTML ids."""
    seen, out, fence = defaultdict(int), set(re.findall(r"""<a\s+(?:id|name)=["']([^"']+)["']""", text)), False
    for line in text.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            fence = not fence
        m = None if fence else re.match(r"#{1,6}\s+(.*?)\s*#*\s*$", line)
        if m:
            title = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", m.group(1))
            slug = re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")
            out.add(slug if not seen[slug] else f"{slug}-{seen[slug]}")
            seen[slug] += 1
    return out


def check_links(repo, rep, files):
    cache = {}
    for path, body in files.items():
        for no, line in enumerate(body.splitlines(), 1):
            for target in LINK.findall(line):
                if re.match(r"[a-z]+:", target):
                    continue
                file, _, frag = target.partition("#")
                dest = path.parent / file if file else path
                if not dest.exists():
                    rep.add("ERROR", "links", f"{path.relative_to(repo)}:{no} links to missing {target}")
                elif frag and dest.suffix == ".md":
                    if dest not in cache:
                        cache[dest] = anchors(read(dest))
                    if frag.lower() not in cache[dest]:
                        rep.add("ERROR", "links", f"{path.relative_to(repo)}:{no} links to missing heading {target}")


def sentences(text, minimum=60):
    flat = re.sub(r"[`*_>|#\[\]()]", " ", text or "")
    for para in re.split(r"\n\s*\n", flat):
        for sent in re.split(r"(?<=[.;:])\s+", " ".join(para.split())):
            norm = sent.lower().strip(" .;:-")
            if len(norm) >= minimum:
                yield norm


def check_restated(repo, rep, files):
    seen = defaultdict(set)
    for path, body in files.items():
        if path.name != "RULINGS.md":
            for norm in sentences(body, 80):
                seen[norm].add(str(path.relative_to(repo)))
    dup = [(s, sorted(f)) for s, f in seen.items() if len(f) > 1]
    for s, f in dup[:10]:
        rep.add("WARN", "restated", f"same text in {', '.join(f)}: \"{s[:90]}...\"")
    if len(dup) > 10:
        rep.add("WARN", "restated", f"... {len(dup) - 10} more restated sentences")


def check_boot_repeats(repo, rep):
    texts = {rel: read(repo / rel) or "" for rel in BOOT}
    global_sents = set()
    for g in GLOBAL_FILES:
        global_sents.update(sentences(read(g) if g.is_file() else ""))
    for rel, text in texts.items():
        dup = [s for s in sentences(text) if s in global_sents]
        if dup:
            rep.add("WARN", "restated", f"{rel} repeats {len(dup)} sentence(s) from the global instructions, e.g. \"{dup[0][:80]}\"")


def check_live_numbers(repo, rep):
    text = read(repo / "docs" / "RESOURCES.md") or ""
    hits = [f"docs/RESOURCES.md:{no}" for no, line in enumerate(text.splitlines(), 1) if LIVE_NUMBER.search(line)]
    if hits:
        rep.add("WARN", "resources", f"{len(hits)} line(s) with live capacity or usage numbers, e.g. {hits[0]}; "
                "measure them when needed instead")


def focus_files(repo, depth=4):
    out = []

    def walk(d, level):
        if level > depth:
            return
        for child in sorted(d.iterdir()):
            if child.is_symlink():
                continue
            if child.is_dir() and child.name not in SKIP_DIRS:
                walk(child, level + 1)
            elif child.name == "FOCUS.md":
                out.append(child)

    walk(repo, 0)
    return out


def main():
    ap = argparse.ArgumentParser(description="Check a repo's project docs against the project-docs format.")
    ap.add_argument("repo", nargs="?", default=".")
    ap.add_argument("--owner", help="owner name used in tags, e.g. Ada (default: 'Owner: X' in AGENTS.md)")
    ap.add_argument("--quiet", action="store_true", help="omit INFO lines")
    ap.add_argument("--max-age", type=int, default=7, help="days after which a priority or preference decision comes due (default 7)")
    args = ap.parse_args()

    repo = Path(args.repo).resolve()
    agents = read(repo / "AGENTS.md") or ""
    m = re.search(r"\bOwner:\s*\**([A-Z][\w-]*)", agents)
    owner = args.owner or (m.group(1) if m else None)

    paths = [repo / "AGENTS.md"] + [repo / "docs" / n for n in REQUIRED]
    paths += sorted((repo / "docs" / "reference").glob("*.md")) + focus_files(repo)
    files = {p: read(p) for p in paths}
    files = {p: b for p, b in files.items() if b is not None}

    rep = Report()
    check_layout(repo, rep)
    check_sections(repo, rep)
    check_boot(repo, rep)
    check_now(repo, rep)
    ids = goal_ids(repo, rep)
    check_plan(repo, rep, ids)
    check_closed(repo, rep)
    check_serves(repo, rep, files)
    check_constraints(repo, rep, owner, (repo / "docs" / "RULINGS.md").is_file())
    check_rulings(repo, rep, files)
    check_due(repo, rep, args.max_age, dt.date.today())
    check_attributions(repo, rep, owner, files)
    check_links(repo, rep, files)
    check_restated(repo, rep, files)
    check_boot_repeats(repo, rep)
    check_live_numbers(repo, rep)
    check_consumers(repo, rep, files)

    print(f"project-docs check: {repo} (owner: {owner or 'unknown; pass --owner'})")
    order = {"ERROR": 0, "WARN": 1, "INFO": 2}
    for level, area, msg in sorted(rep.items, key=lambda x: order[x[0]]):
        if args.quiet and level == "INFO":
            continue
        print(f"{level:5}  {area:11}  {msg}")
    print(f"summary: {rep.count('ERROR')} error(s), {rep.count('WARN')} warning(s)")
    sys.exit(1 if rep.count("ERROR") else 0)


if __name__ == "__main__":
    main()
