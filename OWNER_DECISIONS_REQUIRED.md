# Owner decisions required

Nothing below has been bought, activated or published. The work that does not
depend on a decision continues meanwhile.

## A. Needed before a supervised pilot

| # | Decision | Why it matters | Default until you decide |
|---|---|---|---|
| A1 | **Hosting for private staging**: provider, Indian region, budget (about ₹3–8k/month for a small VM, managed PostgreSQL and backups) | Pilot clinics need a reachable, TLS-secured server | Local and demo only |
| A2 | **Off-site backup storage**: provider and region | Disaster recovery | The hook is ready but has no target |
| A3 | **Pilot data**: synthetic only, or consented real data at named clinics | DPDP consent, a data processing agreement, clinical responsibility | Synthetic only |
| A4 | **Bed-day charging rule** (IPD): calendar day, 24-hour block, or a check-out time cut-off; charge for the admission day and the discharge day? | IPD billing needs one rule; it is configurable, but a default is needed | Configurable; we suggest calendar days, counting the admission day and not the discharge day, pending your choice |
| A5 | **Pharmacy pricing policy**: default margin over cost, maximum discount without approval, rounding to the rupee | Pharmacy billing | Margin 0 (prices come from GRN selling price or MRP), maximum discount 0% without approval |
| A6 | **GST registration details** shown on invoices (GSTIN per branch, legal name), plus an accountant's review of the invoice format | Legally valid tax invoices | Fields exist; the print says "draft format — pending review" |
| A7 | **Test phones** for real-device QA (3–4 Android phones, about ₹30–50k) | The Android app has never run on a physical phone | Emulator only; checklist prepared |
| A8 | **Edition prices** (suggestions prepared separately) | Subscription billing | Prices stay empty; no live billing |

## B. Needed before commercial launch

| # | Decision |
|---|---|
| B1 | Razorpay account and test keys, then approval to go live |
| B2 | SMS / WhatsApp / e-mail vendor, plus DLT entity, sender ID and template registration |
| B3 | AI provider and data residency (India-hosted or on-premises), and a data processing agreement |
| B4 | Bluetooth hardware purchase, step 1 (`docs/HARDWARE_PURCHASE_RECOMMENDATION.md`, about ₹15–20k) |
| B5 | Independent security firm (penetration test, ASVS L2) |
| B6 | Regulatory reviewers: a DPDP lawyer, a CDSCO consultant, a pharmacist reviewing the dispensing registers, a pathologist reviewing the lab reference ranges |
| B7 | Android application ID (permanent once published) and the release signing key, held by you |
| B8 | ABDM sandbox registration (only if ABHA features will be sold) |
| B9 | Play Store developer account and publication |

## C. Product decisions (reversible; defaults chosen so work can continue)

| # | Question | Default used |
|---|---|---|
| C1 | May staff with a home branch see other branches? | No, except owner, admin and auditor (M9.0c) |
| C2 | Walk-in OTC pharmacy sales without patient registration? | Allowed with a customer name; scheduled drugs (H, H1, X) still need a prescription |
| C3 | Pharmacy prices include GST (MRP-inclusive) | Yes (standard Indian retail practice) |
| C4 | Pharmacist dispensing a different strength or brand | Not allowed; the drug must be on the prescription |
| C5 | Should signing a prescription require a diagnosis? | Not required (current behaviour) |
