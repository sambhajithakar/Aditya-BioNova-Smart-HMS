# Laboratory analyzer interface (M9.3)

**Status:** specification-level implementation, tested with the bundled simulator and
unit tests. It has **not** been tested against a physical analyzer or a vendor
middleware. Do not claim compatibility with any analyzer model until it has been
verified on site.

## Endpoint

`POST /api/v1/lab/interface/messages`

- Body: one message as `text/plain` (up to 200 kB).
- Permission: `lab.import` (lab technicians, owners, admins).
- Response `201`: `{order_id, imported, message_control_id, order_status}`.
- Response `422`: the message is rejected as a whole. Nothing is imported. The
  `detail` field says why.
- A connector (middleware, serial-to-TCP bridge) posts each message it receives. A
  message re-sent with the same control id replays the first answer; it is not
  imported twice.

## What happens to the values

- Values enter the normal workflow: **imported → verified → released**. The person
  who verifies must differ from the person who imported (four-eyes).
- Nothing is released to the patient record automatically.
- Flags: the HMS computes a flag from the organization's reference ranges (sex and
  age specific, with critical limits). A computed flag can raise the severity the
  analyzer sent; it never lowers it.
- Critical results appear on the critical-results list until someone records who
  was told (`POST /api/v1/lab/results/{id}/acknowledge`).

## HL7 v2.x ORU^R01 (subset read)

| Segment / field | Meaning |
|---|---|
| MSH-9 | must be `ORU^R01` |
| MSH-10 | message control id (makes re-sends idempotent) |
| OBR-2 | placer order number = the HMS **lab order id** (UUID); one OBR per message |
| OBX-3.1 | test code = the HMS catalogue code (e.g. `FBS`, `TSH`, `CREAT`) |
| OBX-5 | value; numeric values are stored as numbers, others as text |
| OBX-8 | abnormal flag: `N`, `L`, `H`, `LL`, `HH`, `<`, `>`, `A`, `AA` |
| OBX-11 | `F`, `C` or `P` are read; other statuses (e.g. `D` deleted) are skipped |

Example:

```
MSH|^~\&|ANALYZER|LAB|HMS|CLINIC|20261227101500||ORU^R01|MSG0001|P|2.5.1
OBR|1|<lab-order-uuid>||PANEL
OBX|1|NM|FBS^Fasting Blood Sugar||92|mg/dL|70-100|N|||F
```

## ASTM E1394 / CLSI LIS2-A2 (subset read)

| Record / field | Meaning |
|---|---|
| H-2 | delimiter definition (`\^&`); H-3 = message control id |
| O-3 | specimen id = the HMS **lab order id** (UUID); one O record per message |
| R-3 | universal test id `^^^CODE` (HMS catalogue code) |
| R-4 | value |
| R-7 | abnormal flag (same codes as HL7) |

Frame numbers at the start of a record (`1H|…`) are tolerated. Low-level framing
(ENQ/ACK, STX/ETX, checksums) belongs to the connector, not to this endpoint.

## Simulator

`scripts/lab_analyzer_simulator.py` builds either format for an existing order and
prints it, or posts it with an access token:

```bash
python scripts/lab_analyzer_simulator.py --order <uuid> --result FBS=92 --result TSH=2.4
python scripts/lab_analyzer_simulator.py --order <uuid> --result CREAT=1.0 --format astm \
    --api http://127.0.0.1:8000 --token <access-token>
```

## Not covered yet

- Query/download of worklists to the analyzer (HL7 ORM/OML, ASTM Q records).
- HL7 ACK messages (the HTTP status code is the acknowledgement).
- Mapping tables for analyzer-specific test codes (the analyzer must send HMS codes,
  or the connector maps them).
- Sending results out to other systems (FHIR export is part of M9.10).
