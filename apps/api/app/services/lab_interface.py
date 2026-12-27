"""M9.3 analyzer interface: a small, strict reader for result messages.

Two formats are accepted, both as plain text:

* HL7 v2.x ``ORU^R01``: ``MSH`` … ``OBR`` (OBR-2 = our lab order id) …
  ``OBX`` (OBX-3 = test code, OBX-5 = value, OBX-8 = abnormal flag).
* ASTM E1394 / LIS2-A2 records: ``H`` … ``O`` (O-3 = our lab order id) …
  ``R`` (R-3 = ``^^^code``, R-4 = value, R-7 = abnormal flag).

Only results are read; nothing here changes an order. Imported values go
through the normal import → verify → release workflow, with a person
verifying every value. This is a specification-level implementation tested
with the bundled simulator, not a certified driver for any analyzer model.
"""
from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field

FLAG_MAP = {"": "normal", "N": "normal", "L": "low", "H": "high", "LL": "critical",
            "HH": "critical", "<": "low", ">": "high", "A": "abnormal", "AA": "critical"}


class InterfaceError(ValueError):
    pass


@dataclass
class ParsedResult:
    code: str
    value_text: str
    value_numeric: float | None
    flag: str


@dataclass
class ParsedMessage:
    control_id: str
    order_id: uuid.UUID
    results: list[ParsedResult] = field(default_factory=list)


def _num(v: str) -> float | None:
    try:
        return float(v) if re.fullmatch(r"[+-]?\d+(\.\d+)?", v.strip()) else None
    except ValueError:
        return None


def _uuid(v: str) -> uuid.UUID:
    try:
        return uuid.UUID(v.strip())
    except ValueError:
        raise InterfaceError(f"order identifier is not a lab order id: {v[:40]!r}")


def _result(code: str, value: str, flag: str) -> ParsedResult:
    code = code.strip()
    if not code:
        raise InterfaceError("result without a test code")
    flag = flag.strip().upper()
    if flag not in FLAG_MAP:
        raise InterfaceError(f"unknown abnormal flag {flag!r}")
    num = _num(value)
    return ParsedResult(code=code, value_text="" if num is not None else value.strip()[:200],
                        value_numeric=num, flag=FLAG_MAP[flag])


def _field(f: list[str], i: int) -> str:
    return f[i] if len(f) > i else ""


def _segments(text: str) -> list[str]:
    return [s for s in re.split(r"\r\n|\r|\n", text.strip()) if s.strip()]


def parse_hl7(text: str) -> ParsedMessage:
    segs = _segments(text)
    if not segs or not segs[0].startswith("MSH"):
        raise InterfaceError("HL7 message must start with MSH")
    fs = segs[0][3]
    comp = segs[0][4] if len(segs[0]) > 4 else "^"
    msh = segs[0].split(fs)
    # MSH-1 is the separator itself, so MSH-n is msh[n-1]
    msg_type = msh[8] if len(msh) > 8 else ""
    if not msg_type.startswith(f"ORU{comp}R01"):
        raise InterfaceError(f"only ORU^R01 is accepted (got {msg_type!r})")
    control = msh[9] if len(msh) > 9 else ""
    order_id = None
    results: list[ParsedResult] = []
    for seg in segs[1:]:
        f = seg.split(fs)
        if f[0] == "OBR":
            if order_id is not None:
                raise InterfaceError("one OBR (one lab order) per message")
            placer = f[2].split(comp)[0] if len(f) > 2 else ""
            order_id = _uuid(placer)
        elif f[0] == "OBX":
            if order_id is None:
                raise InterfaceError("OBX before OBR")
            status = _field(f, 11).strip().upper()
            if status and status not in ("F", "C", "P"):
                continue  # deleted / cancelled observations are ignored
            results.append(_result(_field(f, 3).split(comp)[0], _field(f, 5), _field(f, 8)))
    if order_id is None:
        raise InterfaceError("no OBR segment")
    if not results:
        raise InterfaceError("no OBX results")
    return ParsedMessage(control_id=control[:60], order_id=order_id, results=results)


def parse_astm(text: str) -> ParsedMessage:
    recs = _segments(text)
    # tolerate frame numbers like "1H|..."
    recs = [re.sub(r"^\d(?=[A-Z]\|)", "", r) for r in recs]
    if not recs or not recs[0].startswith("H|"):
        raise InterfaceError("ASTM message must start with an H record")
    # H|\^&|<control id>|… : H-2 defines repeat, component and escape delimiters
    comp = recs[0][3] if len(recs[0]) > 3 and recs[0][3] != "|" else "^"
    head = recs[0].split("|")
    control = head[2] if len(head) > 2 else ""
    order_id = None
    results: list[ParsedResult] = []
    for rec in recs[1:]:
        f = rec.split("|")
        if f[0] == "O":
            if order_id is not None:
                raise InterfaceError("one O record (one lab order) per message")
            order_id = _uuid(_field(f, 2).split(comp)[0] or _field(f, 3).split(comp)[0])
        elif f[0] == "R":
            if order_id is None:
                raise InterfaceError("R record before O record")
            code = [c for c in _field(f, 2).split(comp) if c][:1]
            results.append(_result(code[0] if code else "", _field(f, 3), _field(f, 6)))
    if order_id is None:
        raise InterfaceError("no O record")
    if not results:
        raise InterfaceError("no R records")
    return ParsedMessage(control_id=control[:60], order_id=order_id, results=results)


def parse_message(text: str) -> ParsedMessage:
    body = text.lstrip()
    if body.startswith("MSH"):
        return parse_hl7(body)
    if re.match(r"^\d?H\|", body):
        return parse_astm(body)
    raise InterfaceError("unrecognised message: expected HL7 (MSH) or ASTM (H|)")
