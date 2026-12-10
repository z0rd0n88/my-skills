#!/usr/bin/env python3
"""Mechanical Phase 4 checks for a spec-tacular spec.

Usage: python3 check-spec.py <spec.md>
       python3 check-spec.py --self-test

Reports one line per finding:
  FAIL    the spec breaks a rule and must be fixed before handoff
  REVIEW  a hit Claude must read and give a disposition (real gap or fine)

Exit 0: no FAIL (REVIEW lines may remain); 1: at least one FAIL;
2: unable to run (missing file, not a spec).

Covers only what text matching can prove. The semantic checks in SKILL.md
Phase 4 (criteria that can really be run, constraints a phase breaks,
DR consequences in Risks) still need a read. Reads one file; writes nothing.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

H2 = re.compile(r"^##\s+(?:(\d+)\.\s+)?(.+?)\s*$")
PHASE = re.compile(r"^###\s+Phase\s+(\d+)(?![\w.])")
NEAR_PHASE = re.compile(r"^###\s+phase\s*\d", re.IGNORECASE)
DR_HEAD = re.compile(r"^###\s+DR-(\d+)\b")
D_HEAD = re.compile(r"^###\s+D(\d+)\b")
AC_DEF = re.compile(r"^\s*[-*]\s+((?:\[[^\]]*\]\s*)*)[*`]*AC-(\d+)\.(\d+)[*`]*\s*:")
AC_ANY = re.compile(r"\bAC-(\d+)\.(\d+)\b")
FR_ANY = re.compile(r"\bFR-(\d+)\b")
Q_DEF = re.compile(r"^\s*[-*]\s+(Q-\d+)\s*:")
L_ROW = re.compile(r"^\s*\|\s*(L-\d+)\s*\|")
L_ITEM = re.compile(r"^\s*(?:[-*]|\d+\.)\s+[*`]*L-\d+\b")
CELL_SPLIT = re.compile(r"(?<!\\)\|")
FENCE = re.compile(r"^\s*(```|~~~)")
CODE_SPAN = re.compile(r"`[^`]*`")
PATH_CELL = re.compile(r"`([^`\s]+\.[A-Za-z0-9]+|[^`\s]+/)(?::[\d,\-]+)?`")
FILE_LINE = re.compile(
    r"^\s*[-*]\s+(Create|Modify|Delete|Test)\s*:\s*`?([^`\s]+?)(?::[\d,\-]+)?`?(?:\s|$)"
)
LEAD_NAME = re.compile(r"[A-Za-z_][\w.]*")

HARD_TOKENS = re.compile(r"\b(TBD|TODO|FIXME|XXX)\b")
# a token with no word after it reads as a placeholder; "the TODO app" does not
HARD_ALONE = re.compile(r"\b(TBD|TODO|FIXME|XXX)\b(?=\s*(?:$|[^\w\s]))")
SOFT_TOKENS = re.compile(r"<[A-Za-z][A-Za-z -]*>|\.\.\.|…")
SEMANTIC = [
    r"appropriate error handling",
    r"add (?:appropriate |proper )?validation",
    r"handle (?:all )?edge cases",
    r"similar to phase \d+",
    r"same as phase \d+",
    r"decide (?:during|at) (?:implementation|build)",
    r"works correctly",
]
SEMANTIC_RE = re.compile("|".join(SEMANTIC), re.IGNORECASE)
NEGATIVE_HINT = re.compile(
    r"\b(not|never|no|nothing|none|rejects?|refuses?|fails?|errors?|4\d\d|5\d\d|denied|"
    r"invalid|raises?|throws?|unchanged|without)\b",
    re.IGNORECASE,
)
# baton-runner re-splits a phase past these, guessing at the seams
# (references/handoff-contract.md, "Phase sizing").
MAX_AC = 5
MAX_FILES = 10


@dataclass
class Phase:
    n: int
    start: int
    lines: list[tuple[int, str]] = field(default_factory=list)
    acs: list[tuple[int, str, str | None, int]] = field(default_factory=list)
    files: list[tuple[str, str]] = field(default_factory=list)
    consumes: list[tuple[int, str]] = field(default_factory=list)
    produces_text: str = ""
    gated_on: set[str] = field(default_factory=set)
    depends: set[int] = field(default_factory=set)
    restated: int = 0

    def has(self, label: str) -> bool:
        return self.text(label) is not None

    def text(self, label: str) -> str | None:
        """What follows '<label>:', plus the lines indented under it; None if no such line."""
        pat = re.compile(rf"^(\s*)[-*]\s+{label}\s*:(.*)", re.IGNORECASE)
        for k, (_, t) in enumerate(self.lines):
            m = pat.match(t)
            if m:
                out = [m.group(2).strip()]
                for _, nxt in self.lines[k + 1:]:
                    if not nxt.strip() or len(nxt) - len(nxt.lstrip()) <= len(m.group(1)):
                        break
                    out.append(nxt.strip())
                return " ".join(out).strip()
        return None


class Report:
    def __init__(self) -> None:
        self.items: list[tuple[str, str, int, str]] = []

    def fail(self, check: str, line: int, msg: str) -> None:
        self.items.append(("FAIL", check, line, msg))

    def review(self, check: str, line: int, msg: str) -> None:
        self.items.append(("REVIEW", check, line, msg))

    def render(self) -> str:
        out = []
        for kind, check, line, msg in sorted(self.items, key=lambda i: (i[2], i[1])):
            where = f"line {line}" if line else "spec"
            out.append(f"{kind:6}  {check:14} {where}: {msg}")
        fails = sum(1 for i in self.items if i[0] == "FAIL")
        reviews = len(self.items) - fails
        out.append(f"\n{fails} FAIL, {reviews} REVIEW")
        return "\n".join(out)

    @property
    def failed(self) -> bool:
        return any(i[0] == "FAIL" for i in self.items)


def sections(lines: list[str]) -> list[tuple[str, int, int]]:
    """(title, first line index, end index) for every H2, fences ignored."""
    heads = []
    in_fence = False
    for i, line in enumerate(lines):
        if FENCE.match(line):
            in_fence = not in_fence
            continue
        if not in_fence:
            m = H2.match(line)
            if m:
                heads.append((m.group(2).strip(), i))
    out = []
    for k, (title, i) in enumerate(heads):
        end = heads[k + 1][1] if k + 1 < len(heads) else len(lines)
        out.append((title, i, end))
    return out


def find(secs, *words: str):
    for title, start, end in secs:
        low = title.lower()
        if all(w in low for w in words):
            return start, end
    return None


def strip_code(text: str) -> str:
    return CODE_SPAN.sub("", text)


def check_placeholders(lines: list[str], rep: Report) -> None:
    in_fence = False
    for i, raw in enumerate(lines, 1):
        if FENCE.match(raw):
            in_fence = not in_fence
            continue
        prose = "" if in_fence else strip_code(raw)
        hard = HARD_ALONE.search(prose)
        if hard:
            rep.fail("placeholder", i, f"'{hard.group(0)}' in prose; fill it in, or put a literal in backticks")
        elif HARD_TOKENS.search(raw):
            tok = HARD_TOKENS.search(raw).group(0)
            rep.review("placeholder", i, f"'{tok}' in code or before a word; a literal or a placeholder?")
        sm = SEMANTIC_RE.search(prose)
        if sm:
            rep.fail("placeholder", i, f"deferred decision: '{sm.group(0)}'")
        if SOFT_TOKENS.search(raw) and not HARD_TOKENS.search(raw):
            tok = SOFT_TOKENS.search(raw).group(0)
            rep.review("placeholder", i, f"'{tok}': template token, or a real literal?")


def parse_phases(lines: list[str], start: int, end: int) -> list[Phase]:
    phases: list[Phase] = []
    cur: Phase | None = None
    mode = ""
    for i in range(start, end):
        raw = lines[i]
        m = PHASE.match(raw)
        if m:
            cur = Phase(int(m.group(1)), i + 1)
            phases.append(cur)
            mode = ""
            continue
        if cur is None:
            continue
        if raw.startswith("### ") or raw.startswith("## "):
            cur = None
            continue
        cur.lines.append((i + 1, raw))
        low = raw.strip().lower()
        if re.match(r"^[-*]\s+consumes\s*:", low):
            mode = "consumes"
        elif re.match(r"^[-*]\s+produces\s*:", low):
            mode = "produces"
        elif re.match(r"^[-*]\s+\w[\w -]*:", low) and not raw.startswith((" ", "\t")):
            mode = ""
        elif re.match(r"^[-*]\s+(unchanged|create|modify|delete|test)\s*:", low):
            mode = ""
        if mode == "consumes":
            for span in CODE_SPAN.findall(raw):
                cur.consumes.append((i + 1, span.strip("`")))
        elif mode == "produces":
            cur.produces_text += raw + "\n"
        g = re.search(r"gated on\s*:(.*)", raw, re.IGNORECASE)
        if g:
            cur.gated_on |= set(re.findall(r"Q-\d+", g.group(1)))
        d = re.match(r"^\s*[-*]\s+depends on\s*:(.*)", raw, re.IGNORECASE)
        if d:
            for seg in re.findall(r"\bPhases?\s+(\d+(?:\s*(?:,|&|and)\s*\d+)*)", d.group(1), re.IGNORECASE):
                cur.depends |= {int(n) for n in re.findall(r"\d+", seg)}
        a = AC_DEF.match(raw)
        if a:
            gate = re.search(r"\[gated:\s*(Q-\d+)\]", a.group(1))
            cur.acs.append((i + 1, f"AC-{a.group(2)}.{a.group(3)}", gate and gate.group(1), int(a.group(2))))
            cur.restated += "[constraint]" in a.group(1)
        f = FILE_LINE.match(raw)
        if f:
            cur.files.append((f.group(1), f.group(2)))
    return phases


def check_phases(phases: list[Phase], change: bool, rep: Report) -> None:
    files_label = "Changes" if change else "Files"
    for p in phases:
        for label in ("Outcome", "Non-goals", "Interfaces", "Consumes", "Produces", "Acceptance criteria"):
            body = p.text(label)
            if body is None:
                rep.fail("phase-shape", p.start, f"Phase {p.n} has no '{label}:' line")
            elif not body and label not in ("Interfaces", "Acceptance criteria"):
                rep.fail("phase-shape", p.start, f"Phase {p.n} has an empty '{label}:' line")
        for kind, path in p.files:
            if kind != "Delete" and (path.endswith("/") or "*" in path):
                rep.fail("sizing", p.start, f"Phase {p.n} lists `{path}`; name each file, not a directory or glob")
        if not p.has(files_label) and not p.files:
            rep.fail("phase-shape", p.start, f"Phase {p.n} lists no files")
        if not p.acs:
            rep.fail("criteria", p.start, f"Phase {p.n} has no AC-{p.n}.<n> criteria")
        if len(p.acs) - p.restated > MAX_AC:
            rep.fail("sizing", p.start, f"Phase {p.n} has {len(p.acs) - p.restated} criteria "
                     f"besides [constraint] ones (max ~{MAX_AC}); split it")
        nfiles = len({path for _, path in p.files})
        if nfiles > MAX_FILES:
            rep.fail("sizing", p.start, f"Phase {p.n} touches {nfiles} files (max ~{MAX_FILES}); split it")
        seen = set()
        for line, ac, gate, num in p.acs:
            if num != p.n:
                rep.fail("criteria", line, f"{ac} sits under Phase {p.n}")
            if ac in seen:
                rep.fail("criteria", line, f"{ac} defined twice")
            seen.add(ac)
            if p.gated_on and gate is None:
                rep.fail("waiver", line, f"{ac} lacks the [gated: {sorted(p.gated_on)[0]}] prefix")
        if p.acs:
            ac_text = " ".join(t for ln, t in p.lines if AC_DEF.match(t))
            if not NEGATIVE_HINT.search(ac_text):
                rep.review("negative-path", p.start, f"Phase {p.n}: no criterion reads as a negative path")


def consumed_names(span: str) -> list[str]:
    """Symbol names a Consumes code span relies on; paths are skipped."""
    span = span.strip()
    imp = re.match(r"from\s+\S+\s+import\s+(.+)", span)
    if imp:
        return [n.strip() for n in imp.group(1).split(",") if n.strip()]
    node = re.match(r"\S+\.\w+::(\S.*)", span)
    if node:
        span = node.group(1)
    elif "/" in span or span.startswith("import "):
        return []
    m = LEAD_NAME.match(span)
    if not m:
        return []
    name = m.group(0).rstrip(".")
    if len(name) < 3 or name.lower() in {"none", "nothing"}:
        return []
    return [name]


def check_interfaces(phases: list[Phase], preamble: str, rep: Report) -> None:
    produced = preamble
    for p in sorted(phases, key=lambda x: x.n):
        for line, span in p.consumes:
            for name in consumed_names(span):
                if not re.search(rf"(?<!\w){re.escape(name)}(?!\w)", produced):
                    rep.fail("interfaces", line,
                             f"Phase {p.n} consumes `{name}`, which no earlier Produces or §0–§6 defines")
        produced += p.produces_text


def phase_edges(phases: list[Phase]) -> dict[int, set[int]]:
    """Phases each phase builds on: its Depends on line, and earlier phases
    whose Produces defines a name it Consumes."""
    made = {q.n: {m.group(0).rstrip(".") for t in CODE_SPAN.findall(q.produces_text)
                  for m in [LEAD_NAME.match(t.strip("`"))] if m} for q in phases}
    edges = {p.n: set(p.depends) - {p.n} for p in phases}
    for p in phases:
        for _, span in p.consumes:
            for name in consumed_names(span):
                edges[p.n] |= {n for n, names in made.items() if n < p.n and any(
                    m == name or m.startswith(name + ".") or name.startswith(m + ".") for m in names)}
    return edges


def check_gating(phases: list[Phase], edges: dict[int, set[int]], rep: Report) -> set[int]:
    """A phase that builds on a gated phase is gated on the same questions."""
    gates = {p.n: set(p.gated_on) for p in phases}
    changed = True
    while changed:
        changed = False
        for n, deps in edges.items():
            for d in deps:
                extra = gates.get(d, set()) - gates[n]
                if extra:
                    gates[n] |= extra
                    changed = True
    for p in phases:
        missing = sorted(gates[p.n] - p.gated_on)
        if missing:
            rep.fail("gating", p.start, f"Phase {p.n} builds on a phase gated on {', '.join(missing)}; "
                     f"add 'Gated on: {', '.join(missing)}'")
    return {n for n, g in gates.items() if g}


def manifest_paths(lines: list[str], start: int, end: int) -> list[tuple[int, str]]:
    out = []
    for i in range(start, end):
        raw = lines[i]
        if PHASE.match(raw):
            break
        if raw.lstrip().startswith("|") or re.match(r"^\s*[-*]\s+", raw):
            if re.search(r"\b(create|modify|delete)\b", raw, re.IGNORECASE):
                for m in PATH_CELL.finditer(raw):
                    out.append((i + 1, m.group(1)))
                    break
    return out


def check_manifest(manifest: list[tuple[int, str]], phases: list[Phase], rep: Report) -> None:
    if not manifest:
        rep.review("manifest", 0, "no file manifest found to check phases against")
        return
    owners: dict[str, list[int]] = {}
    tested: set[str] = set()
    for p in phases:
        for kind, path in p.files:
            if kind == "Test":
                tested.add(path)
            else:
                owners.setdefault(path, []).append(p.n)
    listed = {path for _, path in manifest}
    for line, path in manifest:
        got = sorted(set(owners.get(path, [])))
        if not got and path not in tested:
            rep.fail("manifest", line, f"`{path}` is owned by no phase")
        elif len(got) > 1:
            rep.review("manifest", line,
                       f"`{path}` is in phases {got}; fine only for expand/migrate/contract or prefactor")
    for path, ns in owners.items():
        if path not in listed:
            rep.review("manifest", 0, f"`{path}` (phase {ns[0]}) is not in the manifest")


def check_trace(lines, phases, change, roots: list[int], rep: Report) -> None:
    text = "\n".join(lines)
    ac_lines = {ac: line for p in phases for line, ac, _, _ in p.acs}
    matrix_rows = [(i + 1, l) for i, l in enumerate(lines)
                   if l.lstrip().startswith("|") and AC_ANY.search(l)]
    if ac_lines and not matrix_rows:
        rep.fail("traceability", 0, "no traceability matrix; add a table row per AC-<phase>.<n> (template §9)")
    ac_cites: dict[str, bool] = {}
    for _, row in matrix_rows:
        cites = bool(FR_ANY.search(row) or (change and re.search(r"\bD\d+\b", row)))
        for m in AC_ANY.finditer(row):
            ac = f"AC-{m.group(1)}.{m.group(2)}"
            ac_cites[ac] = ac_cites.get(ac, False) or cites
    for p in phases:
        for line, ac, _, _ in p.acs:
            own = lines[line - 1]
            cited = FR_ANY.search(own) or (change and re.search(r"\bD\d+\b", own))
            restated = "[constraint]" in AC_DEF.match(own).group(1)
            if matrix_rows and ac not in ac_cites:
                rep.fail("traceability", line, f"{ac} is missing from the traceability matrix")
            elif not (ac_cites.get(ac) or cited or restated):
                rep.fail("traceability", line, f"{ac} cites no FR" + (" or D<n>" if change else ""))
    for ac in ac_cites:
        if ac not in ac_lines:
            row = next(i for i, r in matrix_rows if re.search(rf"\b{re.escape(ac)}\b", r))
            rep.fail("traceability", row, f"matrix row names {ac}, which no phase defines")
    covered = " ".join(r for _, r in matrix_rows) + " " + " ".join(
        lines[ln - 1] for ln in ac_lines.values())
    skip = {i for i, _ in matrix_rows} | set(ac_lines.values())
    elsewhere = "\n".join(l for i, l in enumerate(lines, 1) if i not in skip)
    for n in sorted({int(m.group(1)) for m in FR_ANY.finditer(covered)}):
        if not re.search(rf"\bFR-{n}\b", elsewhere):
            rep.fail("traceability", 0, f"FR-{n} is cited but defined nowhere; define it in Requirements")
    if change:
        for n in sorted({int(d) for d in re.findall(r"\bD(\d+)\b", covered)} - set(roots)):
            rep.fail("traceability", 0, f"D{n} is cited but no '### D{n}' block defines it")
        ids = sorted(set(roots))
        for n in ids:
            if not re.search(rf"\bD{n}\b", covered):
                rep.fail("traceability", 0, f"D{n} reaches no acceptance criterion")
    frs = sorted({int(m.group(1)) for m in FR_ANY.finditer(text)})
    for n in frs:
        if not re.search(rf"\bFR-{n}\b", covered):
            rep.fail("traceability", 0, f"FR-{n} reaches no acceptance criterion")


def check_decisions(lines: list[str], rep: Report) -> None:
    starts = [i for i, l in enumerate(lines) if DR_HEAD.match(l)]
    for i in starts:
        end = next((j for j in range(i + 1, len(lines))
                    if lines[j].startswith(("### ", "## "))), len(lines))
        block = "\n".join(lines[i:end])
        if not re.search(r"rejected because", block, re.IGNORECASE):
            n = DR_HEAD.match(lines[i]).group(1)
            rep.fail("decisions", i + 1, f"DR-{n} names no rejected alternative")


def check_ledger(lines: list[str], brief, rep: Report) -> None:
    if brief is None:
        rep.review("ledger", 0, "no '0. Brief' section")
        return
    start, end = brief
    rows = [(i + 1, lines[i]) for i in range(start, end) if L_ROW.match(lines[i])]
    for i in range(start, end):
        if L_ITEM.match(lines[i]):
            rep.fail("ledger", i + 1, "ledger row written as a list item; use the template's table")
    if not rows:
        rep.review("ledger", start + 1, "Brief has no L-<n> ledger rows")
    for line, row in rows:
        cells = [c.strip() for c in CELL_SPLIT.split(row.strip().strip("|"))]
        if len(cells) < 5:
            rep.fail("ledger", line, f"{cells[0]} has {len(cells)} cells, expected 5")
            continue
        lid, kind, basis, status = cells[0], cells[1].lower(), cells[3], cells[4].lower()
        if status not in {"confirmed", "corrected"}:
            rep.fail("ledger", line, f"{lid} status is '{cells[4]}', not confirmed or corrected")
        user = re.search(r"\buser\b|\bapprove|\badjust", basis, re.IGNORECASE)
        if (re.search(r"\binferr?ed\b|\bguess", basis, re.IGNORECASE)
                or not (user or re.search(r"\S:\d", basis))):
            rep.fail("ledger", line, f"{lid} basis is '{basis}'; needs a path:line or a user statement")
        elif kind == "decision" and not user:
            rep.fail("ledger", line, f"{lid} is a Decision; its basis must be the user's statement")


def check_questions(lines, oq, phases, rep: Report) -> set[str]:
    waived: set[str] = set()
    if oq is None:
        rep.fail("open-questions", 0, "no Open Questions section; keep it, with 'None.' when empty")
        return waived
    start, end = oq
    defs: list[tuple[int, str, list[str]]] = []
    item = False
    risk_table = None
    for i in range(start + 1, end):
        raw, s = lines[i], lines[i].strip()
        if s.startswith("|"):
            if risk_table is None:
                risk_table = bool(re.search(r"\brisks?\b", s, re.IGNORECASE))
            if not risk_table:
                rep.fail("open-questions", i + 1, "table row; write each question as '- Q-<n>: ...'")
            item = False
            continue
        risk_table = None
        q = Q_DEF.match(raw)
        if q:
            defs.append((i, q.group(1), [raw]))
            item = True
        elif not s or re.fullmatch(r"-{3,}", s):
            continue
        elif item and raw[:1] in (" ", "\t"):
            defs[-1][2].append(raw)
        elif s.strip("*_ ") in ("None", "None."):
            item = False
        else:
            item = False
            rep.fail("open-questions", i + 1, "not a '- Q-<n>:' item or 'None.'; write each question as one")
    for i, q, body in defs:
        block = "\n".join(body)
        if not re.search(r"^\s*WAIVED\b", "\n".join(body[1:]), re.MULTILINE):
            rep.fail("open-questions", i + 1, f"{q} is open and not waived; it blocks handoff")
            continue
        waived.add(q)
        for need in ("Options considered", "Recommendation", "Impact of waiting"):
            if need.lower() not in block.lower():
                rep.fail("waiver", i + 1, f"waived {q} lacks '{need}'")
        if not any(q in p.gated_on for p in phases):
            rep.fail("waiver", i + 1, f"waived {q} gates no phase (add 'Gated on: {q}')")
    for p in phases:
        for q in p.gated_on - waived:
            rep.fail("waiver", p.start, f"Phase {p.n} is gated on {q}, which is not a waived question")
    return waived


def wave_numbers(cell: str) -> list[int]:
    return [int(x) for x in re.findall(r"\d+", cell)]


def check_build_plan(lines, bp, phases, edges, gated: set[int], rep: Report) -> None:
    if bp is None:
        return
    start, end = bp
    body = lines[start:end]
    known = {p.n for p in phases}

    def table_after(heading: str):
        idx = next((k for k, l in enumerate(body) if re.match(rf"^###\s+{heading}", l)), None)
        if idx is None:
            return None
        rows = []
        for k in range(idx + 1, len(body)):
            l = body[k]
            if l.startswith("### "):
                break
            if l.lstrip().startswith("|") and not re.match(r"^\s*\|[\s|:-]+\|\s*$", l):
                rows.append((start + k + 1, [c.strip() for c in l.strip().strip("|").split("|")]))
        return rows[1:] if rows else rows

    waves = table_after("Waves")
    if waves is None:
        rep.fail("build-plan", start + 1, "Build Plan has no Waves table")
    else:
        placed: dict[int, int] = {}
        wave_of: dict[int, int] = {}
        for k, (line, cells) in enumerate(waves):
            for n in wave_numbers(cells[1] if len(cells) > 1 else ""):
                if n in placed:
                    rep.fail("build-plan", line, f"Phase {n} sits in two waves")
                placed[n] = line
                wave_of[n] = (wave_numbers(cells[0]) or [k + 1])[0]
                if n not in known:
                    rep.fail("build-plan", line, f"wave names Phase {n}, which §7 does not define")
                if n in gated:
                    rep.fail("build-plan", line, f"Phase {n} is gated on a waived question; it joins no wave")
        for n in sorted(known - gated - set(placed)):
            rep.fail("build-plan", start + 1, f"Phase {n} is in no wave")
        owner_in_wave: dict[tuple[int, str], int] = {}
        for p in sorted(phases, key=lambda x: x.n):
            if p.n not in wave_of:
                continue
            for d in sorted(edges.get(p.n, ())):
                if d in wave_of and wave_of[p.n] <= wave_of[d]:
                    rep.fail("build-plan", placed[p.n], f"Phase {p.n} builds on Phase {d}; put it in a later wave")
            for kind, path in p.files:
                if kind == "Test":
                    continue
                first = owner_in_wave.setdefault((wave_of[p.n], path), p.n)
                if first != p.n:
                    rep.fail("build-plan", placed[p.n],
                             f"Phases {first} and {p.n} both change `{path}` in wave {wave_of[p.n]}")
    routing = table_after("Routing")
    if routing is None:
        rep.fail("build-plan", start + 1, "Build Plan has no Routing table")
    else:
        routed = {n for _, c in routing for n in wave_numbers(c[0] if c else "")}
        for n in sorted(known - gated - routed):
            rep.fail("build-plan", start + 1, f"Phase {n} has no Routing row")
    if not any(re.match(r"^###\s+Start here", l) for l in body):
        rep.fail("build-plan", start + 1, "Build Plan has no Start here")
    text = "\n".join(body)
    for n in sorted(gated):
        pat = rf"Phase {n}\b[^\n]*gated on Q-\d+|gated on Q-\d+[^\n]*Phase {n}\b"
        if not re.search(pat, text, re.IGNORECASE):
            rep.review("build-plan", start + 1, f"gated Phase {n}: list it under Start here as 'gated on Q-<n>'")


def check(path: Path) -> Report:
    lines = path.read_text(encoding="utf-8").splitlines()
    secs = sections(lines)
    rep = Report()
    impl = find(secs, "implementation plan")
    if impl is None:
        impl = next(((s, e) for _, s, e in secs if any(PHASE.match(l) for l in lines[s:e])), None)
        if impl is None:
            raise ValueError("no 'Implementation Plan' section; is this a spec-tacular spec?")
        rep.fail("sections", impl[0] + 1, "the section holding the phases must be titled 'Implementation Plan'")
    in_fence = False
    for i in range(*impl):
        if FENCE.match(lines[i]):
            in_fence = not in_fence
        elif not in_fence and NEAR_PHASE.match(lines[i]) and not PHASE.match(lines[i]):
            rep.fail("phase-shape", i + 1, "write '### Phase <n> — <name>' with a whole number; "
                     "renumber the phases instead of lettering a split")
    change = find(secs, "root cause") is not None or find(secs, "current architecture") is not None
    phases = parse_phases(lines, *impl)
    if not phases:
        rep.fail("phase-shape", impl[0] + 1, "Implementation Plan has no '### Phase <n>' blocks")
    roots = [int(D_HEAD.match(l).group(1)) for l in lines if D_HEAD.match(l)]

    check_placeholders(lines, rep)
    check_ledger(lines, find(secs, "brief"), rep)
    check_phases(phases, change, rep)
    check_interfaces(phases, "\n".join(lines[: impl[0]]), rep)
    check_manifest(manifest_paths(lines, *(find(secs, "architecture", "design") or impl))
                   + manifest_paths(lines, *impl), phases, rep)
    check_trace(lines, phases, change, roots, rep)
    check_decisions(lines, rep)
    edges = phase_edges(phases)
    gated = check_gating(phases, edges, rep)
    check_questions(lines, find(secs, "open questions"), phases, rep)
    check_build_plan(lines, find(secs, "build plan"), phases, edges, gated, rep)
    return rep


def main(argv: list[str]) -> int:
    if argv[1:] == ["--self-test"]:
        import unittest
        here = Path(__file__).resolve().parent
        suite = unittest.defaultTestLoader.discover(str(here), pattern="test_check_spec.py")
        return 0 if unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful() else 1
    if len(argv) != 2 or argv[1].startswith("-"):
        print(__doc__.strip().splitlines()[2], file=sys.stderr)
        return 2
    path = Path(argv[1])
    if not path.is_file():
        print(f"error: {path} is not a file", file=sys.stderr)
        return 2
    try:
        rep = check(path)
    except (ValueError, UnicodeDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(rep.render())
    return 1 if rep.failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
