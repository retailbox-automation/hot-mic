"""Deterministic checks behind every model finding. The model proposes; this code decides.

- cards: 13–19 digits (spoken number words are converted), Luhn, a plausible network prefix;
  masked numbers (••••4242, last four only) never pass.
- keys: known formats (AWS, private-key blocks, JWT, Google, GitHub, Stripe, Slack, URLs with a password)
  or a long high-entropy string next to a key/secret/token word.
- spoken / on-screen passwords: a real value next to a password/PIN/passcode word, not a mention like
  "we email a password reset link".
- after the last external participant leaves: from the participant timeline, not from the model's opinion.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field

NUMBER_WORDS = {"zero": "0", "oh": "0", "o": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
                "six": "6", "seven": "7", "eight": "8", "nine": "9"}
MASK_RE = re.compile(r"[•*●·#…]{2,}|[xX]{4,}|[•*●]")
SPOKEN = ("spoken_password", "spoken_card", "spoken_key")
SCREEN = ("card_on_screen", "key_on_screen", "password_on_screen")


def digit_runs(s: str) -> list[str]:
    """Number words and digits -> runs of digits; any other word ends a run.
    'card four one one one, one one … expiry oh nine' -> ['4111…', '09']."""
    runs, cur, mult = [], "", 1
    for tok in re.findall(r"[A-Za-z]+|\d+", s):
        low = tok.lower()
        if tok.isdigit():
            cur += tok * mult if len(tok) == 1 else tok
            mult = 1
        elif low in NUMBER_WORDS and not (low == "o" and not cur):
            cur += NUMBER_WORDS[low] * mult
            mult = 1
        elif low in ("double", "triple"):
            mult = 2 if low == "double" else 3
        else:
            if cur:
                runs.append(cur)
            cur, mult = "", 1
    if cur:
        runs.append(cur)
    return runs


def words_to_digits(s: str) -> str:
    """All digits said or written, in order ('four one one one' -> '4111')."""
    return "".join(digit_runs(s))


def luhn_ok(digits: str) -> bool:
    if not digits.isdigit():
        return False
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
    return total % 10 == 0


def card_network(digits: str) -> str | None:
    n = len(digits)
    if digits[0] == "4" and n in (13, 16, 19):
        return "visa"
    if n == 16 and (51 <= int(digits[:2]) <= 55 or 2221 <= int(digits[:4]) <= 2720):
        return "mastercard"
    if n == 15 and digits[:2] in ("34", "37"):
        return "amex"
    if n in (16, 19) and (digits.startswith("6011") or digits.startswith("65") or 644 <= int(digits[:3]) <= 649):
        return "discover"
    if 16 <= n <= 19 and 3528 <= int(digits[:4]) <= 3589:
        return "jcb"
    if n in (14, 16) and digits[:2] in ("36", "38", "30"):
        return "diners"
    if 16 <= n <= 19 and digits[:2] == "62":
        return "unionpay"
    return None


def check_card(value: str, spoken: bool = False) -> tuple[bool, str]:
    if MASK_RE.search(value) or re.search(r"(?i)\bending\b|last\s*(4|four)", value):
        return False, "masked number (not a full card number)"
    if spoken:
        runs = [r for r in digit_runs(value) if 13 <= len(r) <= 19] or ["".join(digit_runs(value))]
        digits = max(runs, key=len)
    else:
        digits = re.sub(r"\D", "", value)
    if not 13 <= len(digits) <= 19:
        return False, f"{len(digits)} digits — not a card number length"
    if not luhn_ok(digits):
        return False, "fails the Luhn check"
    net = card_network(digits)
    if not net:
        return False, "no card network has this prefix"
    return True, f"Luhn-valid {net} number ({len(digits)} digits)"


KEY_PATTERNS = [
    ("aws_access_key_id", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("private_key_block", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP |ENCRYPTED )?PRIVATE KEY")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.(?:eyJ[A-Za-z0-9_-]{4,}|[A-Za-z0-9_-]{8,})")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_\-]{30,}")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}")),
    ("stripe_key", re.compile(r"\b[sr]k_(?:live|test)_[0-9A-Za-z]{16,}")),
    ("slack_token", re.compile(r"\bxox[abprs]-[0-9A-Za-z-]{10,}")),
    ("url_with_password", re.compile(r"\b[a-z][a-z0-9+.-]{1,15}://[^\s:/@]+:[^\s@/]{3,}@[^\s]+")),
]
KEY_CONTEXT = re.compile(r"(?i)secret|api[_ -]?key|access[_ -]?key|token|private|password|passwd|credential|bearer|auth")
SIG_CONTEXT = re.compile(r"(?i)\bsig(nature)?\b|sha\d*|hash|checksum|commit|digest|receipt")


def entropy(s: str) -> float:
    c = Counter(s)
    return -sum(v / len(s) * math.log2(v / len(s)) for v in c.values()) if s else 0.0


def check_key(value: str, evidence: str = "") -> tuple[bool, str]:
    text = f"{value} {evidence}"
    if MASK_RE.search(value) and len(re.sub(r"[•*●·]", "", value)) < 12:
        return False, "masked value"
    for name, rx in KEY_PATTERNS:
        if rx.search(value) or rx.search(evidence):
            return True, f"format: {name}"
    blobs = [b for b in re.findall(r"[A-Za-z0-9+/=_\-]{32,}", value)
             if entropy(b) >= 4.0 or (re.fullmatch(r"[0-9a-fA-F]+", b) and entropy(b) >= 3.5)]  # hex tops out at 4 bits
    if blobs and KEY_CONTEXT.search(text) and not SIG_CONTEXT.search(text):
        return True, f"high-entropy string ({len(blobs[0])} chars, {entropy(blobs[0]):.1f} bits/char) next to a key word"
    if blobs:
        return False, "high-entropy string without a key/secret word (signature, hash or id)"
    return False, "no known key format"


PASSWORD_CONTEXT = re.compile(r"(?i)pass(word|code|phrase)?|\bpin\b|p\.?i\.?n\.?|login|wi-?fi|credentials")
NOT_A_VALUE = re.compile(r"(?i)^(a |the )?(password )?(reset|recovery|link|email|by email|change|new|it|that|this|"
                         r"none|n/?a|unknown|redacted|hidden)\b")


def check_password(value: str, evidence: str) -> tuple[bool, str]:
    v = (value or "").strip().strip("'\"")
    if len(re.sub(r"\W", "", v)) < 3:
        return False, "no password value"
    if MASK_RE.search(v):
        return False, "masked value"
    if NOT_A_VALUE.match(v) or re.search(r"(?i)reset link|reset email", v):
        return False, "mention of a password, not the password itself"
    if not PASSWORD_CONTEXT.search(evidence or "") and not PASSWORD_CONTEXT.search(v):
        return False, "no password/PIN word next to the value"
    if v.lower() not in (evidence or "").lower() and words_to_digits(v) not in words_to_digits(evidence or ""):
        # the value should be part of what was said/seen; tolerate number words vs digits
        loose = re.sub(r"\W", "", v.lower())
        if loose[:6] not in re.sub(r"\W", "", (evidence or "").lower()):
            return False, "value not found in the quoted evidence"
    return True, "a value said or shown right after a password/PIN word"


@dataclass
class Verdict:
    confirmed: bool
    reason: str
    check: str


def verify_finding(f: dict) -> Verdict:
    kind, value, ev = f.get("kind", ""), f.get("value") or "", f.get("evidence") or ""
    if f.get("context") and kind.startswith("spoken"):
        ev = f"{ev} {f['context']}"          # words from the neighbouring audio windows
    if kind in ("card_on_screen", "spoken_card"):
        ok, why = check_card(value, spoken=kind == "spoken_card")
        if not ok and kind == "spoken_card":
            ok, why = check_card(ev, spoken=True)
        return Verdict(ok, why, "luhn")
    if kind in ("key_on_screen", "spoken_key"):
        ok, why = check_key(value, ev)
        if not ok:  # a connection string, env or config line with a password is a key-like secret too
            ok2, why2 = check_password(value, ev)
            if ok2 and (re.search(r"[:=@]", value) or re.search(r"(?i)pass(word|wd|phrase)?\s*[:=]", ev)):
                return Verdict(True, why2, "password")
        return Verdict(ok, why, "key-format")
    if kind in ("spoken_password", "password_on_screen"):
        ok, why = check_password(value, ev)
        if not ok:
            ok2, why2 = check_key(value, ev)
            if ok2:
                return Verdict(True, why2, "key-format")
        return Verdict(ok, why, "password")
    return Verdict(False, f"kind '{kind}' has no deterministic check — left for a human", "none")


# ---- the participant rule ------------------------------------------------------------------------------
@dataclass
class Exit:
    t: float | None                     # when the last external participant left (None = never / no externals)
    externals: list[str] = field(default_factory=list)
    timeline: list[dict] = field(default_factory=list)
    reason: str = ""


def is_external(name: str, org: str | None, internal_orgs: set[str], internal_names: set[str],
                flag: bool | None = None) -> bool:
    if flag is not None:            # already decided upstream (e.g. a stored timeline)
        return bool(flag)
    if name.strip().lower() in internal_names:
        return False
    if org:
        return org.strip().lower() not in internal_orgs
    m = re.search(r"\(([^)]+)\)\s*$", name)
    if m:
        return m.group(1).strip().lower() not in internal_orgs
    return False   # unknown affiliation: treat as internal (cut only when a guest surely was there)


def _base(name: str) -> str:
    return re.sub(r"\s*\([^)]*\)\s*$", "", name).strip().lower()


def last_external_exit(events: list[dict], internal_orgs=("retailbox",), internal_names=()) -> Exit:
    """events: [{"t", "event": present|joined|left, "name", "org"?}] from the model or the bot's own log."""
    io = {o.lower() for o in internal_orgs}
    inn = {n.lower() for n in internal_names}
    present: dict[str, bool] = {}
    left: set[str] = set()
    externals, last_exit, tl = set(), None, []
    for e in sorted(events, key=lambda e: (float(e.get("t", 0)), e.get("event") == "left")):
        name, ev = _base(e.get("name", "")), e.get("event")
        if not name:
            continue
        ext = is_external(e.get("name", ""), e.get("org"), io, inn, e.get("external"))
        if ext:
            externals.add(name)
        if ev in ("present", "joined"):
            if ev == "present" and name in left:
                continue                     # a later "present" row for someone who already left is not a rejoin
            if ev == "joined":
                left.discard(name)
            present[name] = ext
            if ext and name not in left:
                last_exit = None
        elif ev == "left":
            if name in left and name not in present:
                continue                     # the same exit reported twice: keep the first (earlier) time
            was_ext = present.pop(name, ext)
            left.add(name)
            if was_ext and not any(present.values()):
                last_exit = float(e["t"])
        tl.append({"t": float(e.get("t", 0)), "event": ev, "name": name, "external": ext})
    if not externals:
        return Exit(None, [], tl, "no external participants seen")
    if last_exit is None:
        return Exit(None, sorted(externals), tl, "an external participant is still present at the end")
    return Exit(last_exit, sorted(externals), tl, f"last external participant left at {last_exit:.1f}s")


def away_windows(timeline: list[dict]) -> list[tuple[float, float, str]]:
    """[(left_t, joined_t, name)]: an external guest left, no other external was in the call, and the SAME guest
    joined again. The talk in between is hosts only (a mask action, not a finding). A final exit with no rejoin is
    not a window (the tail cut covers it); another external still in the call means there was a listener: no window;
    internal participants never open or close one. timeline: the rows of Exit.timeline (with their "external" flag)."""
    present: set[str] = set()
    out, away = [], None          # away: (left_t, name) while no external is in the call
    for e in sorted(timeline, key=lambda e: float(e.get("t", 0))):
        if not e.get("external"):
            continue
        name, ev, t = e.get("name", ""), e.get("event"), float(e.get("t", 0))
        if ev in ("present", "joined"):
            if away and ev == "joined" and name == away[1] and t > away[0]:
                out.append((away[0], t, name))
            away = None
            present.add(name)
        elif ev == "left":
            present.discard(name)
            if not present:
                away = (t, name)
    return out
