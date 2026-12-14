"""Deterministic SMS grammar (description.md §9).

Design rules
------------
* No LLM / fuzzy guessing on the critical path: a message either matches the
  grammar exactly (after normalisation) or is rejected with HELP text.
* Forgiving normalisation: case, punctuation (``av:12``), glued tokens
  (``AV12``), filler words (``AV 12 vials``), aliases (``ASV``, ``antivenom``,
  ``एभी``) and Devanagari numerals (``१२``).
* Aliases are replaced per *token*, never as substrings, so a lot number such
  as ``ASV2311`` is not corrupted.
* Every reply fits one SMS segment where possible (see :func:`sms_segments`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from enum import Enum

from .domain import month_end

DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

# token -> canonical command keyword
ALIASES: dict[str, str] = {
    "ASV": "AV",
    "ANTIVENOM": "AV",
    "ANTIVENIN": "AV",
    "एभी": "AV",
    "बिष": "AV",
    "विष": "AV",
    "RECEIVED": "RECV",
    "RCV": "RECV",
    "प्राप्त": "RECV",
    "USE": "USED",
    "प्रयोग": "USED",
    "STOCK": "STATUS",
    "सर्प": "SNAKE",
    "साँप": "SNAKE",
    "सहयोग": "HELP",
    "EXPIRY": "EXP",
    "Y": "YES",
    "N": "NO",
}

FILLER = {"VIAL", "VIALS", "PCS", "NOS", "UNITS", "भायल"}

MAX_QTY = 9999


class Command(str, Enum):
    AV = "AV"          # absolute count
    RECV = "RECV"      # received a batch
    USED = "USED"      # vials administered
    OUT = "OUT"        # transfer out
    TEMP = "TEMP"      # cold-chain check
    NEED = "NEED"      # emergency request
    STATUS = "STATUS"
    UNDO = "UNDO"
    SNAKE = "SNAKE"    # public locator
    HELP = "HELP"
    YES = "YES"        # confirm a pending implausible value
    NO = "NO"
    OK = "OK"          # confirm a transfer: "OK 4821"


@dataclass(frozen=True)
class Parsed:
    command: Command
    qty: int | None = None
    product: str | None = None
    lot: str | None = None
    expiry: date | None = None     # last day of the MMYY month
    target: str | None = None      # facility code for OUT
    temp_ok: bool | None = None
    place: str | None = None       # SNAKE <place>
    code: str | None = None        # OK <code>


@dataclass(frozen=True)
class ParseError:
    reason: str
    raw: str

    @property
    def reply(self) -> str:
        return f"Bish: could not read '{self.raw[:40]}'. {self.reason} Send HELP for commands."


HELP_TEXT = (
    "Bish: AV 12 | RECV 40 LOT EXP MMYY | USED 4 | OUT 10 TO FAC | "
    "TEMP OK/FAIL | NEED 20 | STATUS | UNDO | SNAKE place"
)

_PRODUCT_RE = re.compile(r"^[A-Z]{2,5}$")
_LOT_RE = re.compile(r"^[A-Z0-9][A-Z0-9-]{0,19}$")
_FAC_RE = re.compile(r"^[A-Z0-9][A-Z0-9-]{1,15}$")
_GLUED_RE = re.compile(r"^([A-Z]+)(\d+)$")


def normalise_tokens(text: str) -> list[str]:
    t = text.translate(DEVANAGARI_DIGITS).upper()
    t = re.sub(r"[:;,=#./]+", " ", t)
    tokens = t.split()
    if tokens:
        # "AV12" -> "AV", "12" (only for the leading command token)
        m = _GLUED_RE.match(tokens[0])
        if m and ALIASES.get(m.group(1), m.group(1)) in Command.__members__:
            tokens = [m.group(1), m.group(2), *tokens[1:]]
    out = []
    for i, tok in enumerate(tokens):
        if tok in FILLER:
            continue
        # aliases only apply to the command keyword and the EXP marker, never to lots
        if i == 0 or tok in ("EXPIRY",):
            tok = ALIASES.get(tok, tok)
        out.append(tok)
    return out


def _qty(tok: str | None) -> int | None:
    if tok is None or not tok.isdigit():
        return None
    v = int(tok)
    return v if 0 <= v <= MAX_QTY else None


def _mmyy(tok: str) -> date | None:
    if not re.fullmatch(r"\d{4}", tok):
        return None
    mm, yy = int(tok[:2]), int(tok[2:])
    if not 1 <= mm <= 12:
        return None
    return month_end(date(2000 + yy, mm, 1))


def parse(text: str) -> Parsed | ParseError:
    raw = text.strip()
    toks = normalise_tokens(raw)
    if not toks:
        return ParseError("Empty message.", raw)
    head, args = toks[0], toks[1:]
    if head not in Command.__members__:
        return ParseError(f"Unknown command '{head}'.", raw)
    cmd = Command(head)

    if cmd in (Command.STATUS, Command.UNDO, Command.HELP, Command.YES, Command.NO):
        if args:
            return ParseError(f"{cmd.value} takes no extra words.", raw)
        return Parsed(cmd)

    if cmd is Command.SNAKE:
        # keep the place name in its original script/case
        m = re.match(r"^\s*\S+\s+(.+?)\s*$", raw)
        if not m:
            return ParseError("Send SNAKE followed by your village or town.", raw)
        return Parsed(cmd, place=m.group(1))

    if cmd is Command.OK:
        if len(args) == 1 and args[0].isdigit():
            return Parsed(cmd, code=args[0])
        return ParseError("Send OK followed by the 4-digit code.", raw)

    if cmd is Command.TEMP:
        if args == ["OK"]:
            return Parsed(cmd, temp_ok=True)
        if args in (["FAIL"], ["BAD"]):
            return Parsed(cmd, temp_ok=False)
        return ParseError("Send TEMP OK or TEMP FAIL.", raw)

    qty = _qty(args[0]) if args else None
    if qty is None:
        return ParseError(f"{cmd.value} needs a number, e.g. {cmd.value} 12.", raw)
    rest = args[1:]

    if cmd in (Command.AV, Command.NEED):
        if not rest:
            return Parsed(cmd, qty=qty)
        if len(rest) == 1 and _PRODUCT_RE.match(rest[0]):
            return Parsed(cmd, qty=qty, product=rest[0])
        return ParseError(f"Use {cmd.value} <number> [product code].", raw)

    if cmd is Command.USED:
        if not rest:
            return Parsed(cmd, qty=qty)
        if len(rest) == 1 and _LOT_RE.match(rest[0]):
            return Parsed(cmd, qty=qty, lot=rest[0])
        return ParseError("Use USED <number> [lot].", raw)

    if cmd is Command.RECV:
        # RECV <qty> <LOT> EXP <MMYY> [PROD]
        if len(rest) in (3, 4) and rest[1] == "EXP" and _LOT_RE.match(rest[0]):
            exp = _mmyy(rest[2])
            if exp is None:
                return ParseError("Expiry must be MMYY, e.g. EXP 0927.", raw)
            prod = rest[3] if len(rest) == 4 else None
            if prod is not None and not _PRODUCT_RE.match(prod):
                return ParseError("Unknown product code.", raw)
            return Parsed(cmd, qty=qty, lot=rest[0], expiry=exp, product=prod)
        return ParseError("Use RECV <number> <lot> EXP <MMYY>.", raw)

    if cmd is Command.OUT:
        if len(rest) == 2 and rest[0] == "TO" and _FAC_RE.match(rest[1]):
            return Parsed(cmd, qty=qty, target=rest[1])
        return ParseError("Use OUT <number> TO <facility code>.", raw)

    return ParseError("Unsupported command.", raw)  # pragma: no cover


# ---------------------------------------------------------------- plausibility

DEFAULT_PLAUSIBLE_CAP = 200


def needs_confirmation(qty: int, historical_max: int | None, cap: int = DEFAULT_PLAUSIBLE_CAP) -> bool:
    """Ask "reply YES to confirm" for implausible numbers.

    With history: more than 2x the facility's historical max.
    Without history (new facility): above a fixed national cap.
    """
    limit = 2 * historical_max if historical_max else cap
    return qty > max(limit, 1)


def confirmation_prompt(qty: int) -> str:
    return f"Bish: you sent {qty}. Reply YES to confirm or send the correct number."


# ---------------------------------------------------------------- SMS length

_GSM7 = set(
    "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?"
    "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà"
)


def sms_segments(text: str) -> int:
    """Number of SMS segments (GSM-7: 160/153, UCS-2 e.g. Devanagari: 70/67)."""
    if all(c in _GSM7 for c in text):
        single, multi = 160, 153
    else:
        single, multi = 70, 67
    n = len(text)
    return 1 if n <= single else -(-n // multi)


def fit_one_segment(text: str) -> str:
    if sms_segments(text) == 1:
        return text
    limit = 160 if all(c in _GSM7 for c in text) else 70
    return text[: limit - 1] + "…" if limit == 70 else text[: limit - 3] + "..."
