#!/usr/bin/env python3
"""Lab analyzer simulator (synthetic data only).

Builds an HL7 v2.5.1 ORU^R01 or ASTM E1394 result message for an existing lab
order and either prints it or posts it to the HMS interface endpoint:

    python scripts/lab_analyzer_simulator.py --order <lab-order-uuid> \
        --result FBS=92 --result TSH=2.4 [--format astm] \
        [--api http://127.0.0.1:8000 --token <access token>]

The order must have a collected specimen. Imported values still need a
person to verify and release them in the HMS. Flags are left to the HMS
(computed from the organization's reference ranges) unless given as
CODE=VALUE:FLAG with FLAG one of N, L, H, LL, HH, A, AA.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
import uuid
from datetime import datetime, timezone


def parse_results(items: list[str]) -> list[tuple[str, str, str]]:
    out = []
    for item in items:
        code, _, rest = item.partition("=")
        value, _, flag = rest.partition(":")
        if not code or not value:
            raise SystemExit(f"bad --result {item!r}; use CODE=VALUE[:FLAG]")
        out.append((code.strip().upper(), value.strip(), flag.strip().upper()))
    return out


def hl7(order: str, results, control: str) -> str:
    ts = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    segs = [f"MSH|^~\\&|SIMULATOR|LAB|HMS|CLINIC|{ts}||ORU^R01|{control}|P|2.5.1",
            f"OBR|1|{order}||SIM"]
    for i, (code, value, flag) in enumerate(results, 1):
        vtype = "NM" if value.replace(".", "", 1).lstrip("-").isdigit() else "ST"
        segs.append(f"OBX|{i}|{vtype}|{code}^{code}||{value}|||{flag}|||F")
    return "\r".join(segs)


def astm(order: str, results, control: str) -> str:
    recs = [f"H|\\^&|{control}|||SIMULATOR", "P|1", f"O|1|{order}||SIM"]
    for i, (code, value, flag) in enumerate(results, 1):
        recs.append(f"R|{i}|^^^{code}|{value}|||{flag}||F")
    recs.append("L|1|N")
    return "\n".join(recs)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--order", required=True, type=uuid.UUID)
    ap.add_argument("--result", action="append", required=True)
    ap.add_argument("--format", choices=("hl7", "astm"), default="hl7")
    ap.add_argument("--control", default=None, help="message control id (default: random)")
    ap.add_argument("--api", help="HMS base URL; omit to print the message only")
    ap.add_argument("--token", help="access token of a user with lab.import")
    a = ap.parse_args(argv)
    control = a.control or f"SIM{uuid.uuid4().hex[:10].upper()}"
    build = hl7 if a.format == "hl7" else astm
    message = build(str(a.order), parse_results(a.result), control)
    if not a.api:
        print(message.replace("\r", "\n"))
        return 0
    if not a.token:
        raise SystemExit("--token is required with --api")
    req = urllib.request.Request(
        a.api.rstrip("/") + "/api/v1/lab/interface/messages", data=message.encode(),
        method="POST", headers={"Content-Type": "text/plain",
                                "Authorization": f"Bearer {a.token}"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 (operator-given URL)
            print(json.dumps(json.loads(resp.read()), indent=2))
            return 0
    except urllib.error.HTTPError as e:
        print(e.read().decode(), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
