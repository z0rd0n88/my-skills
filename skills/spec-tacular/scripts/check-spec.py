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
NEAR_PHASE = re.compile(r"^#{1,6}\s+phase\s*\d", re.IGNORECASE)
DR_HEAD = re.compile(r"^###\s+DR-(\d+)\b")
D_HEAD = re.compile(r"^###\s+D(\d+)\b")
AC_DEF = re.compile(r"^\s*[-*]\s+((?:\[[^\]]*\]\s*)*)[*`]*AC-(\d+)\.(\d+)[*`]*\s*:")
AC_ANY = re.compile(r"\bAC-(\d+)\.(\d+)\b")
FR_ANY = re.compile(r"\bFR-(\d+)\b")
# a requirement ID: FR-<n>, or NFR-<n> for a numbered non-functional target (template §4)
REQ_ANY = re.compile(r"\b(N?FR)-(\d+)\b")
# a label that opens a non-functional block: a heading, a list item, or bold text with a separator
NFR_LABEL = re.compile(
    r"^(\s*)(#{2,6}\s+(?:\d+(?:\.\d+)*\.?\s+)?|[-*+]\s+)?[*_]*non[- ]?functional(?:\s+requirements?)?\b[*_]*"
    r"\s*(?:([:—–]|-(?=\s))[*_]*)?\s*(.*?)\s*$", re.IGNORECASE)
NFR_LED = re.compile(r"^\s*(?:(?:[-*+]|\d+[.)])\s+)?(?:\|\s*)?[*_`]*NFR-\d+\b")
LIST_ITEM = re.compile(r"^(\s*)(?:[-*+]|\d+[.)])\s+")
# §0's Base commit line, with a 7-40 character hex SHA as its value
BASE_COMMIT = re.compile(r"^\s*(?:[-*+]\s+)?[*_]*base commit(?:\s+sha)?[*_]*\s*(?:[:—–]|-\s)\s*[*_]*\s*`?[0-9a-f]{7,40}\b",
                         re.IGNORECASE)
Q_DEF = re.compile(r"^\s*[-*]\s+(Q-\d+)\s*:")
# a question in any list or table form, for finding one outside Open Questions
Q_ANY = re.compile(r"^\s*(?:(?:(?:[-*+>]|\d+[.)]|\||#{1,6})\s*)+[*_`(]*(Q-\d+)\b|[*_`(]*(Q-\d+)[*_`]*\s*[:—–.)])")
L_ROW = re.compile(r"^\s*\|\s*[*_`]*(L-\d+)[*_`]*\s*\|")
L_ITEM = re.compile(r"^\s*(?:[-*]|\d+\.)\s+[*_`]*L-\d+\b")
L_CELL = re.compile(r"[*_`]*L-\d+[*_`]*")
# a ledger Basis must start with one of these; FACT_BASIS only for an Assumption row
USER_BASIS = re.compile(r"(?:user statement|user\s*:|approved?\b|adjust(?:ed)?\b)", re.IGNORECASE)
FACT_BASIS = re.compile(
    r"`[^`\s]*[A-Za-z][^`\s]*:\d+(?:[-,]\d+)*`"  # `path:line`
    r"|probe \d{4}-\d{2}-\d{2}\b"  # probe <date>: <request> -> <result>
    r"|(?:GET|HEAD|OPTIONS) <?https?://"  # the read-only request itself
    r"|<?https?://|\[[^\]]+\]\(https?://",  # a docs URL, bare or as a link
    re.IGNORECASE,
)
Q_BLOCKS = re.compile(r"\bblocks\b[*_]*\s*:(.*)", re.IGNORECASE)
SECRET_SHAPES = [
    ("private key", re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----")),
    ("AWS access key id", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}|\bgithub_pat_\w{22,}")),
    ("Slack token", re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}")),
    ("Stripe live key", re.compile(r"\b[sr]k_live_[A-Za-z0-9]{16,}")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}")),
    ("API key (sk-...)", re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}")),
    ("JWT", re.compile(r"\beyJ[\w-]{8,}\.[\w-]{8,}\.")),
    ("npm token", re.compile(r"\bnpm_[A-Za-z0-9]{36}\b")),
    ("Azure account key", re.compile(r"\b(?:Account|SharedAccess)Key=[A-Za-z0-9+/]{20,}")),
    ("Slack webhook", re.compile(r"\bhooks\.slack\.com/services/T\w+/B\w+/\w{16,}")),
    ("SendGrid key", re.compile(r"\bSG\.[\w-]{16,}\.[\w-]{16,}")),
    ("Telegram bot token", re.compile(r"(?<![\w])(?:bot)?\d{8,10}:AA[\w-]{30,}")),
    ("Discord webhook", re.compile(r"\bdiscord(?:app)?\.com/api/(?:v\d+/)?webhooks/\d+/[\w-]{20,}")),
    ("Hugging Face token", re.compile(r"\bhf_[A-Za-z0-9]{30,}")),
    ("Stripe webhook secret", re.compile(r"\bwhsec_[A-Za-z0-9]{20,}")),
    ("Google OAuth client secret", re.compile(r"\bGOCSPX-[\w-]{20,}")),
    ("Vault token", re.compile(r"\bhv[sb]\.[\w-]{20,}")),
    ("base64 private key", re.compile(r"LS0tLS1CRUdJTi[A-Za-z0-9+/=]{20,}")),
]
# words a credential name may end with after the credential word: `DB_PASSWORD_PROD`, `apiKeyV2`
CRED_SUFFIX = (r"(?:[_-]?(?:prod|production|dev|develop|staging|stage|stg|test|testing|qa|uat|live|sandbox"
               r"|ro|rw|readonly|old|new|primary|secondary|backup|admin|root|v\d+|\d+))*")
# tokens that name a page, a request or a limit, not a credential, by the segment just before `token`
NOT_CRED_TOKEN = {"page", "cursor", "next", "prev", "continuation", "pagination", "resume", "sync", "idempotency",
                  "fencing", "lock", "lease", "request", "client", "csrf", "xsrf", "max", "min"}
SHORT_CRED = r"passphrase|pwd|pass|(?:signing|encryption|master|hmac|jwt|session)[_-]?key"
CRED_CORE = (r"(?:[A-Za-z0-9]+[_-])*(?:(?!hash(?:ed)?pass)[A-Za-z0-9]*(?:password|passwd|secretkey|apikey|secret|accesskey)"
             rf"|[A-Za-z0-9]+token|secret_key|{SHORT_CRED}"
             r"|api[_ -]?key|token|access_key|private_key|credentials?)")
# any other word after the credential word (`DB_PASSWORD_EU`, `SECRET_KEY_BASE`) still names a credential,
# unless it names a setting of one (`PASSWORD_MIN_LENGTH`); such a name fails only on an opaque value
SETTING_WORDS = (r"min|max|length|len|ttl|seconds|secs|ms|minutes|hours|days|hash|hashed|file|path|dir"
                 r"|name|id|count|size|type|url|uri|endpoint|env|var|ref|policy|rotation|expiry|expires|header|field"
                 r"|prefix|regex|pattern|enabled|required|mode|version|store|backend|provider|issuer|iss|audience|aud"
                 r"|label|template|scope|scopes|algorithm|alg|claim|claims|subject|format|kind|location|lifetime")
OPEN_SUFFIX = rf"(?:[_-]?(?!(?:{SETTING_WORDS})(?![a-z0-9]))[A-Za-z0-9]+)*"
CRED_NAME = CRED_CORE + OPEN_SUFFIX
CRED_STRICT = re.compile(CRED_CORE + CRED_SUFFIX, re.IGNORECASE)
# a label in words that names a credential (`Prod DB password`), for a table cell or a phrase
LABEL_CRED = re.compile(r"\b(?:password|passwd|passphrase|secret|token|api[ _-]?key|private[ _-]?key|credentials?)\b",
                        re.IGNORECASE)
# a credential word, up to three words or a `(prod)`, then a separator and a quoted value: `API key for staging: `...``
LABEL_ASSIGN = re.compile(
    r"\b(?:password|passwd|passphrase|secret|token|api[ _-]?key|private[ _-]?key|access[ _-]?key|credentials?)\b"
    r"((?:\s+(?:\([^()\n]{1,30}\)|[A-Za-z][\w-]*)){0,3}?)\s*\**\s*(?::|=|—|–|->|→|\bis\b)\s*\**\s*"
    r"(?:`([^`\n]+)`|\"([^\"\n]+)\")", re.IGNORECASE)
# an upper-case name ending _KEY, _PASS or _PWD (`OPENAI_KEY`); a bare _KEY may also be a sort or cache key
# a bold key or separator (`**password:**`) reads as a plain one
ENV_KEY = (r"(?-i:[A-Z0-9]+(?:_[A-Z0-9]+)*_(?:KEY|PASS|PWD)(?:_(?:PROD|PRODUCTION|DEV|STAGING|STG|TEST|QA|UAT|LIVE"
           r"|SANDBOX|RO|RW|OLD|NEW|PRIMARY|SECONDARY|BACKUP|ADMIN|ROOT|V\d+|\d+))*)")
SECRET_ASSIGN = re.compile(
    rf"\b(_?{CRED_NAME}|_?auth[_-]?token|{ENV_KEY})\b\**[\"'`]?\**"
    # a qualifier may sit before the separator: `DB_PASSWORD` (prod): ..., DB_PASSWORD for prod: ...
    r"(?:\s*\([^()\n]{1,30}\)|\s+(?:for|in|on)\s+[\w-]+)?\s*(=(?!=)|:|is(?=\s)|→|->|—|–)\**\s*"
    r"(?:\"([^\"\n]*)\"|'([^'\n]*)'|`([^`\n]*)`|(<[^<>\n]*>|\[[^\]\n]*\]|\$\{\{[^}\n]*\}\}|\$\{[^}\n]*\}|\$\([^)\n]*\)"
    r"|[^\s\"'`,;)}]*)(?=[\s\"'`,;)}]|$))",
    re.IGNORECASE,
)
URL_CRED = re.compile(r"\b[a-z][a-z0-9+.-]*://[^/\s:@`<>]*:([^/\s@`]+)@", re.IGNORECASE)
# netrc's `password <value>`; judged by its shape (opaque())
PASS_WORD = re.compile(r"\bpass(?:word|wd)\s+([^\s`'\",;)]+)", re.IGNORECASE)
# a credential in a URL query, or after an Authorization scheme; judged by its shape (opaque())
URL_QUERY_CRED = re.compile(
    r"[?&](?:sig|signature|x-amz-signature|x-goog-signature|token|access_token|id_token|refresh_token"
    r"|api[_-]?key|password|passwd|pwd|client_secret|secret)=([A-Za-z0-9%+/=_.~-]{12,})", re.IGNORECASE)
AUTH_SCHEME = re.compile(r"\b((?i:bearer|basic|authorization\s*:\s*token)|Token)\s+([A-Za-z0-9._~+/-]{16,}=*)")
# a key that names a credential, not a page or cursor token; its opaque value fails whatever the case
CRED_KEY = re.compile(r"(?:(?:[a-z0-9]+[_-])*(?:(?!hash(?:ed)?pass)[a-z0-9]*(?:password|passwd|secretkey|apikey|secret|accesskey)"
                      rf"|[a-z0-9]+token|secret_key|{SHORT_CRED}"
                      r"|api[_ -]?key|access_key|private_key|credentials?)"
                      r"|(?:(?:x[_-])?(?:access|auth|refresh|id|bearer|api|session|oauth)[_-]?)?token"
                      # any other `<service>_token`; a page or cursor token is skipped by not_cred_token()
                      r"|(?:[a-z0-9]+[_-])+token"
                      rf"|{ENV_KEY})" + OPEN_SUFFIX, re.IGNORECASE)
# values that are not a secret: empty, the redaction mark, a mask, an env var or config lookup
NOT_SECRET = re.compile(r"|\[redacted\]|\*{3,}|…|\.\.\.|none|null|nil|true|false", re.IGNORECASE)
# an unquoted value alone at the end of a line or code span, shaped like a password (`secret: swordfish`),
# unless the whole value is a word that says it is elsewhere, or an env var's name
LONE_END = r"\.?(?:\s*(?:$|[`|])|\s+#)"
LONE_VALUE = re.compile(rf"(?!(?:required|optional|example|placeholder|redacted){LONE_END})"
                        rf"(?-i:(?![A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+{LONE_END}))[\w!@#$%^&*+=~-]{{6,}}{LONE_END}",
                        re.IGNORECASE)
# ...or a secret manager's reference: `${X:?msg}`, `$(aws secretsmanager ...)`, a vault path, ARN or GCP secret name
SECRET_REF = re.compile(r"\$\{\{\s*[\w.]+\s*\}\}|\$\{[A-Z_][A-Z0-9_]*(?::?\?[^}\n]*|:?-)?\}|\$[A-Z_][A-Z0-9_]*(?![\w-])"
                        r"|(?:os\.environ|os\.getenv|getenv|process\.env|System\.getenv|ENV|env|settings|config)[.\[(]"
                        r"|\$\(\s*(?:aws\s+(?:secretsmanager|ssm)|vault|gcloud\s+secrets|op\s+read|az\s+keyvault"
                        r"|kubectl\s+get\s+secrets?)\b[^)\n]*\)|vault:[\w-]+(?:/[\w#.-]+)+"
                        r"|arn:aws[\w-]*:(?:secretsmanager|ssm):[\w-]+:\d{12}:\S+"
                        r"|projects/[\w-]+/secrets/[\w-]+(?:/versions/(?:\d+|latest))?(?![\w/-])")
CELL_SPLIT = re.compile(r"(?<!\\)\|")
FENCE = re.compile(r"^\s*(```|~~~)")
CODE_SPAN = re.compile(r"`[^`]*`")
REJECTED = re.compile(r"\s[—–-]\s*rejected\b|\brejected\s+(?:because|since)\b", re.IGNORECASE)
FILE_LINE = re.compile(r"^\s*[-*]\s+(Create|Modify|Delete|Test)\s*:\s*(.*)$")
FILE_TOKEN = re.compile(r"`([^`\s]+?)(?::[\d,\-]+)?`|([^\s`,(][^\s`,]*?)(?::[\d,\-]+)?(?=[\s,]|$)")
FILE_SEP = re.compile(r"\s*(?:(?:,|&|\+|\band\b)\s*)*")
MANIFEST_KIND = re.compile(r"^[*_`\s]*(create|modify|delete)\b", re.IGNORECASE)
DEPENDS = r"[*_]*depends on[*_]*"
REQUIRES = r"[*_]*requires deployed[*_]*"
PHASE_NUM = r"\d+(?:\s*[-–]\s*\d+)?"
PHASE_LIST = re.compile(
    rf"phases?\s+{PHASE_NUM}(?:\s*(?:,\s*(?:and\s+)?|&\s*|and\s+)(?:phases?\s+)?{PHASE_NUM})*", re.IGNORECASE)
BLOCKS_LIST = re.compile(
    rf"(?:phases?\s+)?{PHASE_NUM}(?:\s*(?:,\s*(?:and\s+)?|&\s*|and\s+)(?:phases?\s+)?{PHASE_NUM})*", re.IGNORECASE)
CONSUMES_WORDS = {"none", "nothing", "from", "in", "at", "and", "via", "phase", "phases"}
# an orchestrator or parallel step named in Start here, with or without '/' and a plugin prefix; a path is not one
COMMAND = re.compile(r"(?<![\w./-])/?(?:[\w-]+:)?(baton-runner|big-next-job|spec-to-test-development"
                     r"|remote-session-orchestration)(?![\w/-]|\.\w)|`(Agent)\b")
# a command for a skill that no longer exists
RETIRED = re.compile(r"(?<![\w./-])/?(?:[\w-]+:)?baton-runner-managed(?![\w/-]|\.\w)")
PARALLEL = {"Agent", "remote-session-orchestration"}
# a name without '/', in backticks or not, is a command only after 'run', or before its phase list, a path,
# 'over' or 'with'; a backticked parallel step also on its own, but not as a possessive (`Agent`'s)
BARE_RUN = re.compile(r"\brun\b[*_\s`]*$", re.IGNORECASE)
BARE_TAIL = re.compile(r"[*_\s`]*(?:over\b|with\s+th(?:is|e)\s+spec\b|\(?\s*phases?\s+(?:\d|N\b)|[^\s`()*]*/"
                       r"|\S+\.md\b)", re.IGNORECASE)
# what may sit between the command and its phase list: spaces, backticks, bold marks, a spec path, big-next-job's brief
SCOPE_SKIP = re.compile(r"[\s`*_]+|[^\s`()*]*[/.][^\s`()*]*|with\s+th(?:is|e)\s+spec\s+as\s+(?:the|its)\s+brief,?"
                        r"|scoped\s+as\b", re.IGNORECASE)
SCOPE_LIST = r"(?:\d+|N)\b(?:\s*(?:[-–]|,\s*(?:and\s+)?|&|and\s)\s*(?:phases?\s+)?(?:\d+|N)\b)*"
COMMAND_SCOPE = re.compile(
    rf"\(\s*phases?\s+({SCOPE_LIST})(?:\s+from\s+§\s*7)?\s*\)|(?:(?:over|for|on)\s+)?phases?\s+({SCOPE_LIST})",
    re.IGNORECASE)
PAREN_SCOPE = re.compile(rf"\(\s*phases?\s+({SCOPE_LIST})\s+from\s+§\s*7\s*\)", re.IGNORECASE)
LEAD_NAME = re.compile(r"[A-Za-z_][\w.]*")
# declaration words before the name a span gives: `class SyncClient`, `async def diff(...)`, `pub fn put`
DECL_WORDS = re.compile(r"(?:(?:export|default|pub(?:\([\w ]*\))?|public|private|protected|internal|static|abstract"
                        r"|final|sealed|async|def|class|function|interface|type|const|let|var|struct|enum|trait"
                        r"|fn|fun|func(?:\s+\([^()]*\))?)\s+)*")

HARD_TOKENS = re.compile(r"\b(TBD|TODO|FIXME|XXX)\b")
# a token with no word after it reads as a placeholder; "the TODO app" does not
HARD_ALONE = re.compile(r"\b(TBD|TODO|FIXME|XXX)\b(?=\s*(?:$|[^\w\s]))")
SOFT_TOKENS = re.compile(r"<[A-Za-z][^<>\n]*>|\.\.\.|…")
# a template token left in prose; an autolink is not one
TEMPLATE_TOKEN = re.compile(r"<(?!https?://[^\s<>]+>|mailto:[^\s<>]+>)[A-Za-z][^<>\n]*>")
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
    requires: set[int] = field(default_factory=set)
    bad_refs: list[tuple[int, str, str]] = field(default_factory=list)
    restated: int = 0
    annotations: dict[int, str] = field(default_factory=dict)
    joined: set[int] = field(default_factory=set)

    def has(self, label: str) -> bool:
        return self.text(label) is not None

    def blocks(self, label: str) -> list[list[tuple[int, str]]]:
        """Each '<label>:' line (what follows the colon), with the lines indented under it."""
        pat = re.compile(rf"^(\s*)[-*]\s+{label}\s*:(.*)", re.IGNORECASE)
        out = []
        for k, (ln, t) in enumerate(self.lines):
            m = pat.match(t)
            if m:
                blk = [(ln, m.group(2))]
                for nln, nxt in self.lines[k + 1:]:
                    if not nxt.strip() or len(nxt) - len(nxt.lstrip()) <= len(m.group(1)):
                        break
                    blk.append((nln, nxt))
                out.append(blk)
        return out

    def text(self, label: str) -> str | None:
        """What follows '<label>:', plus the lines indented under it; None if no such line."""
        b = self.blocks(label)
        return " ".join(t.strip() for _, t in b[0]).strip() if b else None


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


def file_paths(rest: str) -> list[str]:
    """Every path a Files line or manifest cell names before its description: the
    first, and each further one joined by ',', '&', '+', 'and' or a space."""
    out: list[str] = []
    pos = 0
    while True:
        m = FILE_TOKEN.match(rest, pos)
        if not m:
            return out
        tok = m.group(1) or m.group(2)
        if out and m.group(1) is None and not re.search(r"/|\.\w+$", tok):
            return out
        out.append(tok)
        pos = FILE_SEP.match(rest, m.end()).end()


def phase_refs(value: str) -> set[int] | None:
    """Phases a 'Depends on:' or 'Requires deployed:' value names; None unless it is
    'none' or 'Phase <n>', comma-separated for several."""
    v = re.sub(r"[*_`\"]", "", value).strip().rstrip(".").strip()
    if v.lower() == "none":
        return set()
    if not PHASE_LIST.fullmatch(v):
        return None
    out: set[int] = set()
    for a, b in re.findall(r"(\d+)(?:\s*[-–]\s*(\d+))?", v):
        out |= set(range(int(a), int(b or a) + 1))
    return out or None


def parse_phases(lines: list[str], start: int, end: int) -> list[Phase]:
    phases: list[Phase] = []
    cur: Phase | None = None
    mode = ""
    gap = ""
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
        if mode != "consumes":
            gap = ""
        if mode == "consumes":
            pos = 0
            for c in CODE_SPAN.finditer(raw):
                gap += raw[pos:c.start()]
                pos = c.end()
                # `path:line` (`Symbol`): the name the cited line sits in, not another consume
                if (raw[:c.start()].rstrip().endswith("(") and raw[c.end():].lstrip().startswith(")")
                        and cur.consumes and CITE.match(cur.consumes[-1][1].strip())):
                    cur.annotations[len(cur.consumes) - 1] = c.group(0).strip("`")
                    gap = ""
                    continue
                span = c.group(0).strip("`")
                # `name` from `path:line`: the cite is that name's; after a comma it stands alone
                if CITE.match(span.strip()) and re.fullmatch(r"[ \t\n(]*(?:from|at|in|see|via)?[ \t\n(]*", gap,
                                                             re.IGNORECASE):
                    cur.joined.add(len(cur.consumes))
                cur.consumes.append((i + 1, span))
                gap = ""
            gap += raw[pos:] + "\n"
        elif mode == "produces":
            cur.produces_text += raw + "\n"
        g = re.search(r"gated on\s*:(.*)", raw, re.IGNORECASE)
        if g:
            cur.gated_on |= set(re.findall(r"Q-\d+", g.group(1)))
        a = AC_DEF.match(raw)
        if a:
            gate = re.search(r"\[gated:\s*(Q-\d+)\]", a.group(1))
            cur.acs.append((i + 1, f"AC-{a.group(2)}.{a.group(3)}", gate and gate.group(1), int(a.group(2))))
            cur.restated += "[constraint]" in a.group(1)
        f = FILE_LINE.match(raw)
        if f:
            cur.files += [(f.group(1), path) for path in file_paths(f.group(2))]
    for p in phases:
        for name, label, refs in (("Depends on", DEPENDS, p.depends), ("Requires deployed", REQUIRES, p.requires)):
            for blk in p.blocks(label):
                value = " ".join(t.strip() for _, t in blk).strip()
                got = phase_refs(value)
                if got is None:
                    p.bad_refs.append((blk[0][0], name, value))
                else:
                    refs |= got
    return phases


def prose_lines(p: Phase) -> list[tuple[int, str]]:
    """A phase's Outcome, Non-goals and criteria lines, fenced code left out."""
    picked = {ln: t for label in ("Outcome", "Non-goals", "Acceptance criteria")
              for blk in p.blocks(label) for ln, t in blk}
    picked.update((ln, t) for ln, t in p.lines if AC_DEF.match(t))
    out, fenced = [], False
    for ln, t in p.lines:
        if FENCE.match(t):
            fenced = not fenced
        elif not fenced and ln in picked:
            out.append((ln, picked[ln]))
    return out


def check_phases(phases: list[Phase], change: bool, rep: Report) -> None:
    files_label = "Changes" if change else "Files"
    known = {p.n for p in phases}
    first: dict[int, int] = {}
    for p in phases:
        if p.n in first:
            rep.fail("phase-shape", p.start, f"Phase {p.n} defined twice (first at line {first[p.n]}); "
                     "give each phase its own number")
        first.setdefault(p.n, p.start)
    seen: set[str] = set()
    for p in phases:
        for line, name, value in p.bad_refs:
            rep.fail("phase-shape", line, f"Phase {p.n} '{name}: {value}'; write 'none', or "
                     "'Phase <n>', comma-separated for several")
        for d in sorted(p.requires - {q for q in known if q < p.n}):
            rep.fail("phase-shape", p.start, f"Phase {p.n} requires Phase {d} deployed; name an earlier phase")
        for blk in p.blocks("Consumes"):
            body = " ".join(t.strip() for _, t in blk).strip()
            words = re.findall(r"[A-Za-z_]\w*", strip_code(body))
            loose = [w for w in words if w.lower() not in CONSUMES_WORDS]
            if loose or not (CODE_SPAN.search(body) or {"none", "nothing"} & {w.lower() for w in words}):
                rep.fail("interfaces", blk[0][0], f"Phase {p.n} Consumes '{(loose or [body])[0]}' outside "
                         "backticks; backtick each signature and its import path, or write 'none'")
        for line, t in prose_lines(p):
            tok = TEMPLATE_TOKEN.search(strip_code(t))
            if tok:
                rep.fail("placeholder", line, f"Phase {p.n}: template token '{tok.group(0)}'; write the real text")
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


def lead_name(span: str) -> re.Match | None:
    """The name a code span starts with, past any declaration words."""
    return LEAD_NAME.match(span, DECL_WORDS.match(span).end())


RUST_PATH = re.compile(r"(?:[A-Za-z_]\w*::)+[A-Za-z_]\w*")


def span_name(span: str) -> str | None:
    """The name a code span gives: past a `path::` test-node prefix and declaration words; a
    `crate::store::NoteStore::read` path gives its last two parts, `NoteStore.read`."""
    node = re.match(r"\S+\.\w+::(\S.*)", span)
    if node:
        span = node.group(1)
    start = DECL_WORDS.match(span).end()
    rust = RUST_PATH.match(span, start)
    if rust:
        parts = [x for x in rust.group(0).split("::") if x not in ("crate", "self", "super")]
        if not parts:
            return None
        return ".".join(parts[-2:]) if len(parts) > 1 and parts[-2][:1].isupper() else parts[-1]
    m = LEAD_NAME.match(span, start)
    return m.group(0).rstrip(".") if m else None


def consumed_names(span: str) -> list[str]:
    """Symbol names a Consumes code span relies on; paths are skipped."""
    span = span.strip()
    imp = re.match(r"from\s+\S+\s+import\s+(.+)", span)
    if imp:
        return [n.strip() for n in imp.group(1).split(",") if n.strip()]
    if not re.match(r"\S+\.\w+::", span) and ("/" in span or span.startswith("import ")):
        return []
    name = span_name(span)
    if not name or len(name) < 3 or name.lower() in {"none", "nothing"}:
        return []
    return [name]


CITE = re.compile(r"^(\S+?\.\w+):\d+(?:[-–,]\d+)*$")


def consume_items(p: Phase):
    """(line, name, cite) for each name a phase Consumes; cite matches the `path:line` joined to it by
    `from`, which says the phase uses that code as it is at the Base commit. A cite that stands alone,
    `path:line` (`Symbol`), is that symbol's."""
    for k, (line, span) in enumerate(p.consumes):
        own = CITE.match(span.strip())
        if own:
            if k not in p.joined and k in p.annotations:
                for name in consumed_names(p.annotations[k]):
                    yield line, name, own
            continue
        cite = CITE.match(p.consumes[k + 1][1].strip()) if k + 1 in p.joined else None
        for name in consumed_names(span):
            yield line, name, cite


def consume_paths(p: Phase) -> set[str]:
    """Files a phase's Consumes import from, cited or not."""
    out = set()
    for _, span in p.consumes:
        span = span.strip()
        c = CITE.match(span)
        imp = re.match(r"from\s+([\w.]+)\s+import\b", span)
        node = re.match(r"(\S+\.\w+)::", span)
        if c:
            out.add(c.group(1))
        elif imp:
            out.add(imp.group(1).replace(".", "/") + ".py")
        elif node:
            out.add(node.group(1))
        elif re.fullmatch(r"[\w.-]+(?:/[\w.-]+)*\.\w+", span):
            out.add(span)
    return out


def name_pattern(name: str) -> str:
    """A dotted name as text, also written with `::`."""
    return r"(?<!\w)" + r"(?:\.|::)".join(map(re.escape, name.split("."))) + r"(?!\w)"


def check_interfaces(phases: list[Phase], preamble: str, rep: Report) -> None:
    produced = preamble
    made = produced_names(phases, preamble)
    created = {path.split(":")[0] for q in phases for kind, path in q.files if kind == "Create"}
    for p in sorted(phases, key=lambda x: x.n):
        gone = {f.split(":")[0] for q in phases if q.n <= p.n for k, f in q.files if k == "Delete"}
        cited = {c.group(1) for _, span in p.consumes if (c := CITE.match(span.strip()))}
        for path in sorted(consume_paths(p) - cited):
            later = [q.n for q in phases if q.n > p.n and any(k == "Create" and f.split(":")[0] == path
                                                              for k, f in q.files)]
            if later:
                rep.fail("interfaces", p.start, f"Phase {p.n} imports from `{path}`, which only a later phase "
                         f"(Phase {later[0]}) Creates; reorder the phases")
        for line, name, cite in consume_items(p):
            if not (re.search(name_pattern(name), produced)
                    or any(name in names for n, names in made.items() if n < p.n)):
                rep.fail("interfaces", line,
                         f"Phase {p.n} consumes `{name}`, which no earlier Produces or §0–§6 defines")
                continue
            if cite and cite.group(1) in created:
                rep.fail("interfaces", line, f"Phase {p.n} cites `{cite.group(0)}` for `{name}`, but the spec "
                         "Creates that file, so no such line exists at the Base commit")
                continue
            if cite and cite.group(1) in gone:
                rep.fail("interfaces", line, f"Phase {p.n} cites `{cite.group(0)}` for `{name}`, but the spec "
                         "Deletes that file by then")
                continue
            if cite:
                continue
            exact = {n for n, names in made.items() if n > p.n and name in names}
            later = sorted(n for n, names in made.items() if n > p.n
                           and any(m == name or name.startswith(m + ".") for m in names))
            # an earlier class stands in for a member only when no later phase adds that exact member
            earlier = any((name in names or any(m.startswith(name + ".") for m in names)) if exact
                          else name_hits(name, names) for n, names in made.items() if n < p.n)
            if later and not earlier:
                rep.fail("interfaces", line, f"Phase {p.n} consumes `{name}`, which only a later phase "
                         f"(Phase {later[0]}) Produces; reorder the phases, or if an earlier phase makes it, "
                         f"name it there as `{name}`, or follow the name with today's `path:line` "
                         "if the phase uses the code as it is at the Base commit")
        produced += p.produces_text


def cited_today(name: str, preamble: str) -> bool:
    """§0–§6 names `name` on a line that cites today's code (`path:line`): an existing type, not a new one."""
    return any(re.search(name_pattern(name), l) and re.search(r"[\w.-]+\.\w+:\d+", l)
               for l in preamble.splitlines())


def produced_names(phases: list[Phase], preamble: str = "") -> dict[int, set[str]]:
    """The names each phase's Produces spans start with; a `path::name` span gives its name. A type a
    signature returns is that phase's too, unless §0–§6 cites it in today's code, the signature
    also takes it, or another phase's Produces names it."""
    out: dict[int, set[str]] = {}
    leads = {q.n: {span_name(c.group(0).strip("`").strip()) for c in CODE_SPAN.finditer(q.produces_text)}
             for q in phases}
    for q in phases:
        for c in CODE_SPAN.finditer(q.produces_text):
            t = c.group(0).strip("`").strip()
            name = span_name(t)
            if name:
                out.setdefault(q.n, set()).add(name)
                go = re.match(r"func\s+\(\s*\w+\s+\*?([A-Z]\w*)\s*\)\s+(\w+)", t)
                if go:
                    out[q.n].add(f"{go.group(1)}.{go.group(2)}")
                # `def delete(self, key) -> None` on SyncClient makes `SyncClient.delete`
                on = re.match(r"\s+(?:on|of)\s+`?([A-Z]\w*)`?", q.produces_text[c.end():])
                if on and "." not in name:
                    out[q.n].add(f"{on.group(1)}.{name}")
            ret = re.search(r"(?:->|\)\s*:)\s*(.+)$", t)
            if ret:
                out.setdefault(q.n, set()).update(
                    x for x in re.findall(r"\b[A-Z]\w*", ret.group(1))
                    if x not in WRAPPER_TYPES and not cited_today(x, preamble)
                    # a type the signature also takes (`diff(old: Manifest) -> Manifest`) exists already
                    and not re.search(name_pattern(x), t[: ret.start()])
                    and not any(x in names for n, names in leads.items() if n != q.n))
        out.setdefault(q.n, set())
    return out


WRAPPER_TYPES = {"None", "Optional", "List", "Dict", "Set", "Tuple", "Iterable", "Iterator", "Sequence", "Mapping",
                 "Any", "Union", "Result", "Option", "Vec", "Promise", "Self", "Box", "Awaitable", "Generator",
                 "AsyncIterator", "Callable", "Type", "Literal", "True", "False", "Map", "Array", "Record", "Partial",
                 "Readonly", "Error", "String", "Ok", "Err", "HashMap", "Arc", "Rc", "Future", "Stream"}


def name_hits(name: str, names: set[str]) -> bool:
    """A consumed name matches a produced one in full, or as a dotted prefix either way."""
    return any(m == name or m.startswith(name + ".") or name.startswith(m + ".") for m in names)


def phase_edges(phases: list[Phase], preamble: str = "") -> dict[int, set[int]]:
    """Phases each phase builds on: its Depends on line, and earlier phases
    whose Produces defines a name it Consumes, matched in full or by prefix; only
    when no earlier phase matches so, by its last dotted part, so `put` and
    `client.put` still reach `SyncClient.put` but `SyncClient.put` skips `Index.put`."""
    made = produced_names(phases, preamble)
    edges = {p.n: set(p.depends) - {p.n} for p in phases}
    for p in phases:
        earlier = {n: names for n, names in made.items() if n < p.n}
        for _, name, cite in consume_items(p):
            if cite:  # today's code, which no phase of this spec provides
                continue
            last = name.rsplit(".", 1)[-1]
            direct = {n for n, names in earlier.items() if name_hits(name, names)}
            # by the last part alone only for an instance (`client.put`) or a bare name, not another class
            if not direct and ("." not in name or name[:1].islower()):
                direct = {n for n, names in earlier.items() if any(m.rsplit(".", 1)[-1] == last for m in names)}
            edges[p.n] |= direct
        cited = {c.group(1) for _, span in p.consumes if (c := CITE.match(span.strip()))}
        for path in consume_paths(p) - cited:
            edges[p.n] |= {q.n for q in phases if q.n < p.n and any(k == "Create" and f.split(":")[0] == path
                                                                    for k, f in q.files)}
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


def manifest_paths(lines: list[str], start: int, end: int, rep: Report) -> list[tuple[int, str]]:
    """Paths in the File cell of each '| File | Create / Modify / Delete | Responsibility |' row."""
    out = []
    for i in range(start, end):
        raw = lines[i]
        if PHASE.match(raw):
            break
        if not raw.lstrip().startswith("|"):
            continue
        cells = [c.strip() for c in CELL_SPLIT.split(raw.strip().strip("|"))]
        if len(cells) < 2 or not MANIFEST_KIND.match(cells[1]):
            continue
        if cells[0].strip("*_ ").lower() in ("file", "files", "path", "paths"):
            continue  # the header row
        paths = file_paths(cells[0])
        if not paths:
            rep.fail("manifest", i + 1, "manifest row names no file in its File cell")
        out += [(i + 1, path) for path in paths]
    return out


def check_manifest(manifest: list[tuple[int, str]], phases: list[Phase], rep: Report) -> None:
    if not manifest:
        if phases:
            rep.fail("manifest", 0, "no file manifest; add the '| File | Create / Modify / Delete | "
                     "Responsibility |' table (§5, or the top of §7 in a change spec)")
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


def check_nfr_ids(lines: list[str], rep: Report) -> None:
    """A non-functional target with a number gets an NFR-<n> ID, so check_trace can hold a criterion to it."""
    def need_id(i: int, text: str) -> None:
        if re.search(r"\d", text) and not NFR_LED.match(text):
            rep.fail("traceability", i + 1, "non-functional target with no NFR-<n> ID; write it as "
                     "'- NFR-<n>: ...' and cite it from a criterion (template §4)")
    fence = False
    for i, raw in enumerate(lines):
        if FENCE.match(raw):
            fence = not fence
        m = None if fence else NFR_LABEL.match(raw)
        if not m or not (m.group(2) or m.group(3)):
            continue
        ind, marker = len(m.group(1)), (m.group(2) or "").strip()
        level = len(marker) - len(marker.lstrip("#"))
        if not level:
            need_id(i, m.group(4))
        child, parent_ok, prev_blank = None, False, False
        for j in range(i + 1, len(lines)):
            t = lines[j]
            if not t.strip():
                prev_blank = True
                continue
            jind, s, lm = len(t) - len(t.lstrip()), t.strip(), LIST_ITEM.match(t)
            if FENCE.match(t):
                break
            if s.startswith("#"):
                if level and len(s) - len(s.lstrip("#")) > level:
                    continue
                break
            if not level and jind <= ind and (marker or not (lm or s.startswith("|"))):
                break
            if s.startswith("|"):
                nxt = next((l for l in lines[j + 1:] if l.strip()), "")
                if not (re.fullmatch(r"\|?[\s:|-]+", s) or re.fullmatch(r"\s*\|?[\s:|-]+", nxt)):
                    need_id(j, t)
            elif lm:
                if child is None:
                    child = len(lm.group(1))
                if len(lm.group(1)) <= child:
                    parent_ok = bool(NFR_LED.match(t))
                    need_id(j, t)
                elif not parent_ok:
                    need_id(j, t)
            elif not (parent_ok and (jind > child or not prev_blank)):
                need_id(j, t)
            prev_blank = False


def check_trace(lines, phases, change, roots: list[int], rep: Report) -> None:
    text = "\n".join(lines)
    check_nfr_ids(lines, rep)
    ac_lines = {ac: line for p in phases for line, ac, _, _ in p.acs}
    matrix_rows = [(i + 1, l) for i, l in enumerate(lines)
                   if l.lstrip().startswith("|") and AC_ANY.search(l)]
    if ac_lines and not matrix_rows:
        rep.fail("traceability", 0, "no traceability matrix; add a table row per AC-<phase>.<n> (template §9)")
    ac_cites: dict[str, bool] = {}
    for _, row in matrix_rows:
        cites = bool(REQ_ANY.search(row) or (change and re.search(r"\bD\d+\b", row)))
        for m in AC_ANY.finditer(row):
            ac = f"AC-{m.group(1)}.{m.group(2)}"
            ac_cites[ac] = ac_cites.get(ac, False) or cites
    for p in phases:
        for line, ac, _, _ in p.acs:
            own = lines[line - 1]
            cited = REQ_ANY.search(own) or (change and re.search(r"\bD\d+\b", own))
            restated = "[constraint]" in AC_DEF.match(own).group(1)
            if matrix_rows and ac not in ac_cites:
                rep.fail("traceability", line, f"{ac} is missing from the traceability matrix")
            elif not (ac_cites.get(ac) or cited or restated):
                rep.fail("traceability", line, f"{ac} cites no FR or NFR" + (" or D<n>" if change else ""))
    for ac in ac_cites:
        if ac not in ac_lines:
            row = next(i for i, r in matrix_rows if re.search(rf"\b{re.escape(ac)}\b", r))
            rep.fail("traceability", row, f"matrix row names {ac}, which no phase defines")
    covered = " ".join(r for _, r in matrix_rows) + " " + " ".join(
        lines[ln - 1] for ln in ac_lines.values())
    skip = {i for i, _ in matrix_rows} | set(ac_lines.values())
    elsewhere = "\n".join(l for i, l in enumerate(lines, 1) if i not in skip)
    for kind, n in sorted({(m.group(1), int(m.group(2))) for m in REQ_ANY.finditer(covered)}):
        if not re.search(rf"\b{kind}-{n}\b", elsewhere):
            rep.fail("traceability", 0, f"{kind}-{n} is cited but defined nowhere; define it in Requirements")
    if change:
        for n in sorted({int(d) for d in re.findall(r"\bD(\d+)\b", covered)} - set(roots)):
            rep.fail("traceability", 0, f"D{n} is cited but no '### D{n}' block defines it")
        ids = sorted(set(roots))
        for n in ids:
            if not re.search(rf"\bD{n}\b", covered):
                rep.fail("traceability", 0, f"D{n} reaches no acceptance criterion")
    for kind, n in sorted({(m.group(1), int(m.group(2))) for m in REQ_ANY.finditer(text)}):
        if not re.search(rf"\b{kind}-{n}\b", covered):
            rep.fail("traceability", 0, f"{kind}-{n} reaches no acceptance criterion")


def check_decisions(lines: list[str], rep: Report) -> None:
    starts = [i for i, l in enumerate(lines) if DR_HEAD.match(l)]
    for i in starts:
        end = next((j for j in range(i + 1, len(lines))
                    if lines[j].startswith(("### ", "## "))), len(lines))
        block = "\n".join(lines[i:end])
        if not REJECTED.search(block):
            n = DR_HEAD.match(lines[i]).group(1)
            rep.fail("decisions", i + 1, f"DR-{n} names no rejected alternative")


def opaque(value: str, size: int, loose: bool = False) -> bool:
    """Shaped like a generated credential: long, with letters and two or more runs of digits
    (loose: or base64 padding, or digits in mixed case), unlike `AES-256-GCM` or `base64url`."""
    if len(value) < size or not re.search(r"[A-Za-z]", value):
        return False
    if len(re.findall(r"\d+", value)) >= 2:
        return True
    return loose and (value.endswith("=") or value.upper().endswith("%3D") or bool(
        re.search(r"\d", value) and re.search(r"[a-z]", value) and re.search(r"[A-Z]", value)))


def worded(value: str) -> bool:
    """A value in words (`argon2id m=65536 t=3 p=4`), none of whose words is shaped like a credential."""
    return bool(re.search(r"\s", value.strip())) and not any(
        opaque(w, 12) for w in re.split(r"[\s,;()\"'`]+", value))


def pathy(value: str) -> bool:
    """A URL, or a lower-case path or reference (`secret/data/prod/db`), not base64 that holds a `/`."""
    if not re.search(r"[/:]", value) or any(opaque(x, 12) for x in re.split(r"[/:@]", value)):
        return False
    return "://" in value or not re.search(r"[A-Z+=]", value)


def not_cred_token(key: str) -> bool:
    """`pageToken`, `next_page_token`, `idempotencytoken`: the segment before `token` names a page, a
    request or a limit; `adminToken` stays a credential although it ends in 'min'."""
    segs = [x.lower() for x in re.findall(r"[A-Z]?[a-z0-9]+|[A-Z]+(?![a-z])", key)]
    if not segs or not segs[-1].endswith("token"):
        return False
    if segs[-1] != "token":
        return segs[-1][:-5] in NOT_CRED_TOKEN
    return len(segs) > 1 and segs[-2] in NOT_CRED_TOKEN


def check_secrets(lines: list[str], rep: Report) -> None:
    """The spec is committed and pushed; a credential in it is published."""
    fix = "write [redacted] and cite where the value lives"
    for i, raw in enumerate(lines, 1):
        for name, pat in SECRET_SHAPES:
            if pat.search(raw):
                rep.fail("secrets", i, f"{name} in the spec; {fix}")
        for m in URL_CRED.finditer(raw):
            if not (NOT_SECRET.fullmatch(m.group(1)) or SECRET_REF.fullmatch(m.group(1))):
                rep.fail("secrets", i, f"password in a URL; {fix}")
        for m in URL_QUERY_CRED.finditer(raw):
            if opaque(m.group(1), 12, loose=True):
                rep.fail("secrets", i, f"credential in a URL query; {fix}")
        for m in AUTH_SCHEME.finditer(raw):
            if opaque(m.group(2), 16, loose=True):
                rep.fail("secrets", i, f"credential after `{m.group(1)}`; {fix}")
        for m in PASS_WORD.finditer(raw):
            if opaque(m.group(1), 12, loose=True) and not SECRET_REF.fullmatch(m.group(1)):
                rep.fail("secrets", i, f"password after `{m.group(0).split()[0]}`; {fix}")
        pairs = []
        if raw.lstrip().startswith("|"):  # a table row: a cell that names a credential, then a one-word value
            cells = [c.strip().strip("`*\"' ") for c in CELL_SPLIT.split(raw.strip().strip("|"))]
            pairs = [(k, ":", False, v, False, bool(CRED_KEY.fullmatch(k))) for k, v in zip(cells, cells[1:])
                     if (CRED_KEY.fullmatch(k) or LABEL_CRED.search(k)) and re.fullmatch(r"\S+", v)]
        for m in SECRET_ASSIGN.finditer(raw):
            key, sep = m.group(1), m.group(2)
            quoted = m.group(3) is not None or m.group(4) is not None
            # a backticked value, or `is` / an arrow, reads as prose: only an opaque value fails
            prose = m.group(5) is not None or sep not in ("=", ":")
            strict = bool(CRED_STRICT.fullmatch(key.lstrip("_")) or re.fullmatch(ENV_KEY, key)
                          or re.fullmatch(r"_?auth[_-]?token", key, re.IGNORECASE))
            review = strict and not prose and (quoted or sep == "=" or key.isupper() or bool(LONE_VALUE.match(raw, m.start(6))))
            value = next(g for g in m.group(3, 4, 5, 6) if g is not None)
            pairs.append((key, ":" if prose else sep, quoted or prose, value, review, strict))
        for m in LABEL_ASSIGN.finditer(raw):
            words = re.findall(r"[a-z]+", m.group(1).lower())
            value = m.group(2) if m.group(2) is not None else m.group(3)
            if any(re.fullmatch(SETTING_WORDS, w) for w in words) or any(v == value for _, _, _, v, _, _ in pairs):
                continue
            pairs.append((m.group(0).split()[0].strip("*`"), ":", True, value, False, False))
        for key, sep, quoted, value, review, strict in pairs:
            if NOT_SECRET.fullmatch(value) or (SECRET_REF.fullmatch(value) if quoted else SECRET_REF.match(value)):
                continue
            if not_cred_token(key.lstrip("_")):
                continue
            # in prose, or after a looser name, a lower-case path or a URL is a place, not a value
            if ((pathy(value) or worded(value))
                    and (not strict or (quoted and sep == ":" and not review))):
                continue
            if not strict:
                if opaque(value, 12):
                    rep.fail("secrets", i, f"`{key}` is given a literal value; {fix}")
                continue
            # a bare *_KEY may name a sort or cache key: only an opaque value with no path or dot fails;
            # a bare *_PASS may name a pass of a job (`FIRST_PASS=2`): only a value with letters and digits fails
            soft = key.endswith("_KEY") and not re.fullmatch(CRED_NAME, key, re.IGNORECASE)
            word = key.endswith("_PASS") and not re.fullmatch(r"(?=.*[A-Za-z])(?=.*\d).{6,}", value)
            if (opaque(value, 12) and not re.search(r"[/.:]", value)) if soft else (
                    (key.isupper() and sep == "=" and not word)
                    or (CRED_KEY.fullmatch(key.lstrip("_")) and opaque(value, 12))):
                rep.fail("secrets", i, f"`{key}` is given a literal value; {fix}")
            elif review:
                rep.review("secrets", i, f"`{key}` is given a literal value; a real credential ({fix}) "
                           "or an example value?")


def check_ledger(lines: list[str], brief, rep: Report) -> None:
    if brief is None:
        rep.fail("ledger", 0, "no '0. Brief' section; keep it, with the L-<n> ledger (template §0)")
        return
    start, end = brief
    if not any(BASE_COMMIT.match(lines[i]) for i in range(start, end)):
        rep.fail("ledger", start + 1, "§0 gives no Base commit SHA; add '- **Base commit** — <sha>' "
                 "from `git rev-parse HEAD` (template §0)")
    rows = []
    for i in range(start, end):
        raw = lines[i]
        if L_ITEM.match(raw):
            rep.fail("ledger", i + 1, "ledger row written as a list item; use the template's table")
        elif L_ROW.match(raw):
            rows.append((i + 1, [c.strip() for c in CELL_SPLIT.split(raw.strip().strip("|"))]))
        elif raw.lstrip().startswith("|") and any(
                L_CELL.fullmatch(c.strip()) for c in CELL_SPLIT.split(raw.strip().strip("|"))):
            rep.fail("ledger", i + 1, "ledger row does not start with its L-<n> ID; use the template's columns")
    if not rows:
        rep.review("ledger", start + 1, "Brief has no L-<n> ledger rows")
    for line, cells in rows:
        lid = cells[0].strip("*_` ")
        if len(cells) < 5:
            rep.fail("ledger", line, f"{lid} has {len(cells)} cells, expected 5")
            continue
        kind, basis = cells[1].strip("*_` ").lower(), cells[3]
        # a major Decision row may end with '→ DR-<n>' (template §0)
        status = re.sub(r"\s*(?:→|->)\s*`?DR-\d+`?$", "", cells[4]).strip("*_` ").lower()
        if status not in {"confirmed", "corrected"}:
            rep.fail("ledger", line, f"{lid} status is '{cells[4]}', not confirmed or corrected")
        if kind not in {"assumption", "decision"}:
            rep.fail("ledger", line, f"{lid} Kind is '{cells[1]}'; write Assumption or Decision")
        lead = basis.lstrip("*_ ")
        if re.search(r"\binferr?ed\b|\bguess", basis, re.IGNORECASE):
            rep.fail("ledger", line, f"{lid} basis is '{basis}'; inferred is not allowed in the spec")
        elif kind == "decision" and not USER_BASIS.match(lead.lstrip("`")):
            rep.fail("ledger", line, f"{lid} is a Decision; start its basis with 'user statement', "
                     "'user:', 'Approve' or 'Adjust'")
        elif not (USER_BASIS.match(lead.lstrip("`")) or FACT_BASIS.match(lead)):
            rep.fail("ledger", line, f"{lid} basis is '{basis}'; start it with a backticked `path:line`, "
                     "'probe <date>', a docs URL, 'user statement', 'user:', 'Approve' or 'Adjust'")


def check_questions(lines, oq, phases, rep: Report) -> set[str]:
    waived: set[str] = set()
    if oq is None:
        rep.fail("open-questions", 0, "no Open Questions section; keep it, with 'None.' when empty")
        return waived
    start, end = oq
    defs: list[tuple[int, str, list[str]]] = []
    item = False
    risk_table = None
    risk_refs: list[tuple[int, str]] = []
    for i in range(start + 1, end):
        raw, s = lines[i], lines[i].strip()
        if s.startswith("|"):
            cells = [c.strip().strip("*_` ") for c in CELL_SPLIT.split(s.strip("|"))]
            if risk_table is None:
                # only the template's Risks table (first column 'Risk') may sit here
                risk_table = cells[0].lower() in {"risk", "risks"}
            if not risk_table:
                rep.fail("open-questions", i + 1, "table row; write each question as '- Q-<n>: ...'")
            else:
                risk_refs += [(i + 1, q) for q in re.findall(r"\bQ-\d+\b", s)]
                if any(c.endswith("?") for c in cells):
                    rep.review("open-questions", i + 1, "Risks row reads as a question; "
                               "if it is one, write it as '- Q-<n>: ...'")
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
    known = {p.n: p for p in phases}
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
        b = Q_BLOCKS.search(block)
        said = re.sub(r"(\d)\s*(?:—|–|-|\bthrough\b|\bthru\b|\bto\b)\s*(?:phases?\s+)?(\d)", r"\1-\2",
                      b.group(1) if b else "", flags=re.IGNORECASE)
        # the phase list, and nothing else, comes before any '(<requirement it holds up>)'
        head = re.sub(r"[*_`]", "", said.split("(")[0]).strip().rstrip(".;:,—– ").strip()
        if head and not BLOCKS_LIST.fullmatch(head):
            rep.fail("waiver", i + 1, f"waived {q} blocks an open-ended range or extra words; write 'blocks: "
                     "Phase <n>[, Phase <m>] (<requirement it holds up>)' naming every phase it blocks")
        named = {n for seg in PHASE_LIST.findall(said)
                 for a, z in re.findall(r"(\d+)(?:\s*[-–]\s*(\d+))?", seg) for n in range(int(a), int(z or a) + 1)}
        if not named:
            rep.fail("waiver", i + 1, f"waived {q} names no phase after 'blocks:'; write 'blocks: Phase <n>'")
        for n in sorted(named):
            if n not in known:
                rep.fail("waiver", i + 1, f"waived {q} blocks Phase {n}, which §7 does not define")
            elif q not in known[n].gated_on:
                rep.fail("waiver", known[n].start, f"{q} blocks Phase {n}, which lacks 'Gated on: {q}'")
    for line, q in risk_refs:
        if q not in waived:
            rep.fail("open-questions", line, f"Risks row names {q}, which is not a waived '- Q-<n>:' item")
    for p in phases:
        for q in p.gated_on - waived:
            rep.fail("waiver", p.start, f"Phase {p.n} is gated on {q}, which is not a waived question")
    return waived


def wave_numbers(cell: str) -> list[int]:
    return [int(x) for x in re.findall(r"\d+", cell)]


def command_scope(name: str, tail: str, known: set[int]) -> set[int] | None:
    """Phases a Start here command runs: the '(phases <list>)' after it (past a spec path), or for a
    parallel step every one after it; None, meaning every phase in §7, if there is none or the
    command is spec-to-test-development."""
    if name in PARALLEL:
        lists = [m.group(1) for m in PAREN_SCOPE.finditer(tail)]
    else:
        pos = 0
        while (skip := SCOPE_SKIP.match(tail, pos)) and skip.end() > pos:
            pos = skip.end()
        m = COMMAND_SCOPE.match(tail, pos)
        lists = [m.group(1) or m.group(2)] if m and name != "spec-to-test-development" else []
    if not lists:
        return None
    out: set[int] = set()
    for nums in lists:
        nums = re.sub(r"\bN\b", str(max(known, default=0)), nums, flags=re.IGNORECASE)
        for a, b in re.findall(r"(\d+)(?:\s*[-–]\s*(\d+))?", nums):
            out |= set(range(int(a), int(b or a) + 1))
    return out


def check_start_here(body, sh: int, start: int, phases, edges, gated: set[int], rep: Report) -> None:
    """Each Start here command runs no gated phase, no phase before one it builds on, and no
    phase with or before one it Requires deployed; together the commands run every buildable phase."""
    known = {p.n for p in phases}
    needs = {p.n: p.requires for p in phases if p.requires and p.n not in gated}
    fix = "list the command's phases as '(phases <list> from §7)'"
    built: set[int] = set()
    for k in range(sh + 1, len(body)):
        l = body[k]
        if l.startswith("### "):
            break
        if any(c.group(0)[0] == "/" or BARE_RUN.search(l, 0, c.start()) or BARE_TAIL.match(l, c.end())
               for c in RETIRED.finditer(l)):
            rep.fail("build-plan", start + k + 1,
                     "Start here names /baton-runner-managed, which no longer exists; use /baton-runner")
        spans = [m.span() for m in CODE_SPAN.finditer(l)]
        cmds = [c for c in COMMAND.finditer(l) if c.group(0)[0] == "/" or BARE_RUN.search(l, 0, c.start())
                or BARE_TAIL.match(l, c.end()) or (c.group(1) or c.group(2)) in PARALLEL
                and any(a <= c.start() < b for a, b in spans) and not re.match(r"`?['’]s\b", l[c.end():])]
        names = [c.group(1) or c.group(2) for c in cmds]
        for j, c in enumerate(cmds):
            tail = l[c.end(): cmds[j + 1].start() if j + 1 < len(cmds) else len(l)]
            if {names[j], (names + [""])[j + 1]} <= PARALLEL and ";" not in tail \
                    and re.search(r"\bor\b", tail) and not PAREN_SCOPE.search(tail):
                continue  # '`Agent` ..., or `remote-session-orchestration`': one step, scoped after the second
            scope = command_scope(names[j], tail, known)
            whole, scope = scope is None, known if scope is None else scope
            line = start + k + 1
            for n in sorted(scope & gated):
                rep.fail("build-plan", line, f"Start here runs Phase {n}, which is gated on a waived question"
                         + (f" ({names[j]} without '(phases <list>)' runs every phase)" if whole else "")
                         + f"; {fix}, buildable phases only")
            for n in sorted(scope - gated):
                for d in sorted(edges.get(n, set()) - scope - built - gated):
                    rep.fail("build-plan", line, f"Start here runs Phase {n} before Phase {d}, which it builds "
                             f"on; add Phase {d} to the command's phases or run it in an earlier command")
                for d in sorted(needs.get(n, set())):
                    if d in scope:
                        rep.fail("build-plan", line,
                                 f"Start here runs Phase {d} and Phase {n} in one command, but Phase {n} "
                                 f"requires Phase {d} deployed; {fix}, ending before Phase {n}'s wave")
                    elif d not in built:
                        rep.fail("build-plan", line, f"Start here runs Phase {n} before any command runs "
                                 f"Phase {d}, which it requires deployed")
            built |= scope
    for n in sorted(set(needs) - built):
        rep.fail("build-plan", start + sh + 1, f"no Start here command runs Phase {n}, which requires Phase "
                 f"{min(needs[n])} deployed; give the step that resumes once it is live its own command "
                 f"with '(phases <list> from §7)', not 'the rest'")
    for n in sorted(known - gated - set(needs) - built):
        rep.fail("build-plan", start + sh + 1, f"no Start here command runs Phase {n}; together the "
                 f"commands' '(phases <list> from §7)' lists name every buildable phase")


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
            for cp in sorted(consume_paths(p)):
                for q in sorted(phases, key=lambda x: x.n):
                    if (q.n != p.n and wave_of.get(q.n) == wave_of[p.n]
                            and any(k in ("Create", "Modify", "Delete") and f.split(":")[0] == cp for k, f in q.files)):
                        rep.fail("build-plan", placed[p.n], f"Phase {p.n} uses `{cp}`, which Phase {q.n} "
                                 f"changes in the same wave; put Phase {q.n} in a later wave")
            for d in sorted(p.requires):
                if d not in wave_of:
                    rep.fail("build-plan", placed[p.n], f"Phase {p.n} requires Phase {d} deployed, "
                             f"but Phase {d} is in no wave")
                elif wave_of[p.n] <= wave_of[d]:
                    rep.fail("build-plan", placed[p.n], f"Phase {p.n} requires Phase {d} deployed; "
                             f"put it in a later wave than Phase {d}")
    routing = table_after("Routing")
    if routing is None:
        rep.fail("build-plan", start + 1, "Build Plan has no Routing table")
    else:
        routed = {n for _, c in routing for n in wave_numbers(c[0] if c else "")}
        for n in sorted(known - gated - routed):
            rep.fail("build-plan", start + 1, f"Phase {n} has no Routing row")
    sh = next((k for k, l in enumerate(body) if re.match(r"^###\s+Start here", l, re.IGNORECASE)), None)
    if sh is None:
        rep.fail("build-plan", start + 1, "Build Plan has no Start here")
    else:
        check_start_here(body, sh, start, phases, edges, gated, rep)
    text = "\n".join(body)
    for n in sorted(gated):
        pat = rf"Phase {n}\b[^\n]*gated on Q-\d+|gated on Q-\d+[^\n]*Phase {n}\b"
        if not re.search(pat, text, re.IGNORECASE):
            rep.review("build-plan", start + 1, f"gated Phase {n}: list it under Start here as 'gated on Q-<n>'")


MARKER_OK = re.compile(r"\[(?:constraint|gated:\s*Q-\d+|[ xX])\]")
CROSS_PHASE = re.compile(r"(?<![\w-])cross[\s_-]*phase(?![\w-])", re.IGNORECASE)


def check_markers(phases: list[Phase], rep: Report) -> None:
    """Each phase's review needs a passing test for every one of its criteria, so none may wait on a later phase."""
    for p in phases:
        picked = {ln for blk in p.blocks("Acceptance criteria") for ln, _ in blk}
        for k, (ln, t) in enumerate(p.lines):
            a = AC_DEF.match(t)
            if not a:
                continue
            picked.add(ln)
            for tag in re.findall(r"\[[^\]]*\]", a.group(1)):
                if not MARKER_OK.fullmatch(tag):
                    rep.fail("criteria", ln, f"AC-{a.group(2)}.{a.group(3)} carries '{tag}'; "
                             "the only criterion markers are [constraint] and [gated: Q-<n>]")
            indent = len(t) - len(t.lstrip())
            for nln, nxt in p.lines[k + 1:]:
                if not nxt.strip() or len(nxt) - len(nxt.lstrip()) <= indent:
                    break
                picked.add(nln)
        fenced = False
        for ln, t in p.lines:
            if FENCE.match(t):
                fenced = not fenced
            elif not fenced and ln in picked and CROSS_PHASE.search(t):
                rep.fail("criteria", ln, f"Phase {p.n} has a cross-phase criterion; move it to the phase "
                         "that makes it pass: each phase's review needs a passing test for every criterion")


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
            rep.fail("phase-shape", i + 1, f"'{lines[i].strip()[:40]}': write '### Phase <n> — <name>' "
                     "at level 3 with a whole number; "
                     "renumber the phases instead of lettering a split")
    change = find(secs, "root cause") is not None or find(secs, "current architecture") is not None
    phases = parse_phases(lines, *impl)
    if not phases:
        rep.fail("phase-shape", impl[0] + 1, "Implementation Plan has no '### Phase <n>' blocks")
    roots = [int(D_HEAD.match(l).group(1)) for l in lines if D_HEAD.match(l)]

    check_placeholders(lines, rep)
    check_ledger(lines, find(secs, "brief"), rep)
    check_phases(phases, change, rep)
    # a name kept only as a rejected alternative (`X — rejected because ...`) defines nothing
    preamble = "\n".join(l for l in lines[: impl[0]] if not REJECTED.search(l))
    check_interfaces(phases, preamble, rep)
    arch = find(secs, "architecture", "design")
    manifest = manifest_paths(lines, *arch, rep) if arch and arch != impl else []
    check_manifest(manifest + manifest_paths(lines, *impl, rep), phases, rep)
    check_trace(lines, phases, change, roots, rep)
    check_decisions(lines, rep)
    check_markers(phases, rep)
    check_secrets(lines, rep)
    edges = phase_edges(phases, preamble)
    gated = check_gating(phases, edges, rep)
    oq, bp = find(secs, "open questions"), find(secs, "build plan")
    check_placement(lines, secs, impl, oq, bp, rep)
    check_questions(lines, oq, phases, rep)
    check_build_plan(lines, bp, phases, edges, gated, rep)
    return rep


def check_placement(lines, secs, impl, oq, bp, rep: Report) -> None:
    """The checks read one section each; a second copy, or an item outside it, would go unread."""
    for words in (("implementation plan",), ("open questions",), ("build plan",)):
        hits = [s for title, s, _ in secs if all(w in title.lower() for w in words)]
        for s in hits[1:]:
            rep.fail("sections", s + 1, f"a second '{words[0].title()}' section; keep one, and put "
                     "everything it holds in the first")
    inside = lambda sec, i: sec is not None and sec[0] <= i < sec[1]
    in_fence = False
    for i, raw in enumerate(lines):
        if FENCE.match(raw):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        q = Q_ANY.match(raw)
        if q and not inside(oq, i):
            rep.fail("open-questions", i + 1, f"{q.group(1) or q.group(2)} sits outside the Open Questions section; "
                     "every question goes there, where the handoff gate reads it")
        m = re.match(r"^#{1,6}\s+Phase\s+(\d+)(?![\w.])", raw, re.IGNORECASE)
        if m and not inside(impl, i):
            rep.fail("phase-shape", i + 1, f"Phase {m.group(1)} sits outside the Implementation Plan; "
                     "every phase goes there, where the checks read it")
        h = re.match(r"^###\s+(Waves|Routing|Start here)\b", raw, re.IGNORECASE)
        if h and not inside(bp, i):
            rep.fail("build-plan", i + 1, f"'{h.group(1)}' sits outside a section titled 'Build Plan'; "
                     "title that section '## 11. Build Plan' so its checks run")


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
