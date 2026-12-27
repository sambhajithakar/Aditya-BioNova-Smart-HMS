# User manual: Aditya BioNova Smart HMS

> **Release candidate for pilot use only.** This software is a release candidate for supervised pilots with
> **synthetic (invented) data**. It is **not certified** for clinical or commercial production use. It has not
> had clinical, legal, accounting or regulatory sign-off, no medical device has been validated with it, and no
> payment gateway, SMS, e-mail or WhatsApp provider is connected (messages go to a mock outbox; payments are
> *recorded* only). Do not enter real patient data until the owner has completed the production gates in
> `MODULE_COMPLETION_MATRIX.md` (section 20) and `DEPLOYMENT.md`.

This manual describes the **web application** (any browser) and, where it differs, the **Android app**. Every
screen described here exists in the code. Menu names are given in English; the same menus exist in मराठी and
हिंदी.

Related guides: [ONBOARDING_GUIDE.md](ONBOARDING_GUIDE.md) (first-day setup for owners),
[ANDROID_INSTALL.md](ANDROID_INSTALL.md) (phone app), [DEMO.md](DEMO.md) (running the demo),
[MODULE_STATUS.md](MODULE_STATUS.md) (what is real and what is simulated).

---

## Contents

1. [Signing in, roles and languages](#1-signing-in-roles-and-languages)
2. [Receptionist](#2-receptionist)
3. [Doctor](#3-doctor)
4. [Nurse](#4-nurse)
5. [Pharmacist](#5-pharmacist)
6. [Lab technician](#6-lab-technician)
7. [Billing and accounts](#7-billing-and-accounts)
8. [Admin and owner](#8-admin-and-owner)
9. [Hospital modules: IPD, emergency, OT, TPA, ambulance](#9-hospital-modules)
10. [Documents, certificates and printing](#10-documents-certificates-and-printing)
11. [Medical devices](#11-medical-devices)
12. [AI features](#12-ai-features)
13. [Patient portal](#13-patient-portal)
14. [Reports](#14-reports)
15. [Troubleshooting](#15-troubleshooting)

---

## 1. Signing in, roles and languages

### Signing in (web)

1. Open the clinic's web address. You are sent to the **Sign in** page.
2. Enter **Email** and **Password**. **Clinic slug (optional)** is needed only if your e-mail belongs to more
   than one clinic. The page then says "Multiple clinics match this account — enter the clinic slug."
3. If two-step verification is on for your role, enter the 6-digit code from your authenticator app, or a
   recovery code (like `abcd-1234`).
4. Forgot your password? Use **Forgot password?** on the sign-in page. A reset link is sent by e-mail. In the
   demo, links appear in the mock outbox, not a real inbox.
5. New staff receive an **invitation** link. It opens **Accept invitation**, where you create a new account or
   sign in with an existing one.

Passwords must be 10 to 200 characters. Repeated wrong attempts lock the account for a while ("Too many
attempts. Try again later.").

### Your own security settings

Go to **Security** (last item in the menu, path `/settings/security`). There you can:

- set up **Two-step verification** (scan the authenticator URI or type the secret key, then enter the current
  code). Save the **recovery codes**: each works once and is shown only once.
- enter your **Professional registration number** (for example `MMC 2014/05/1234`) under **Profile**. Doctors
  must do this: it is printed on prescriptions and certificates.
- **Change password**. Other sessions are signed out.
- see **Active sessions**, revoke one, or **Sign out all other sessions**.

### Roles

Each account has one role per clinic. The menu shows only what your role is allowed to do **and** what your
clinic's edition includes. A menu entry you cannot see is either not permitted for your role or not in your
plan. Ask the owner or admin.

| Role | Typical work |
|---|---|
| Owner | Everything, including subscription, data export and closing the account |
| Administrator | Branches, members, settings, all modules |
| Doctor | Consultations, prescriptions, diagnoses, signing documents, ER/OT, MAR orders, device-reading review, Scribe |
| Nurse | Vitals, nursing chart, MAR doses, ICU flowsheet, ER triage, OT checklist, device capture and review, ambulance |
| Receptionist | Patients, appointments, queue, QR check-in, ER arrival registration, IPD billing desk, lab bills, TPA, ambulance |
| Pharmacist | Stock, purchasing and goods receipt, dispensing, pharmacy sales and returns |
| Lab technician | Lab orders, specimens, results, critical results, lab reports |
| Billing staff | OPD invoices and payments, pharmacy sales, lab bills, IPD billing and reports, TPA |
| Auditor | Read-only access plus the audit log and reports |
| Support (no patient data) | Vendor support role; never sees identifiable data |

Every action is checked again by the server. Hiding a button on screen is only a convenience.

### Changing language

- **Web:** the buttons **English / मराठी / हिंदी** are at the top of every page, including the sign-in page
  and the patient portal. The choice is remembered in this browser.
- **Android:** tap the language button (文A) in the top bar.
- The owner sets the clinic's **Default language** in **Organization**.

### Offline behaviour

- **Web:** the web app does not save work offline. When the connection drops a red offline banner appears and
  actions such as taking a payment are disabled until it returns.
- **Android:** registrations, queue entries, prescription drafts, appointment drafts and bill drafts can be
  saved offline and are synced later. Signing a prescription, taking a payment and closing a consultation need
  a connection. See [ANDROID_INSTALL.md](ANDROID_INSTALL.md).

---

## 2. Receptionist

### Register a patient (menu **Patients**, `/patients`)

1. Search first, using **Search name, phone or UHID**, to avoid duplicates.
2. Fill **Full name**, **Gender**, **Phone**, and optionally **Date of birth**, **Blood group**, **Address**
   and **Allergies**.
3. Press **Register patient**. A notice shows the new **UHID**.
4. If the system finds a possible duplicate, it lists **Existing matches**. Check them with the patient. Only
   if the person really is new, press **Yes, register as new patient**.

*Safety:* always record known **allergies**. They drive the allergy warning when a doctor signs a
prescription.

### Appointments (menu **Appointments**, `/appointments`)

1. Pick the patient, the **Branch**, the **Date** and the start time, and enter a **Reason**.
2. Press **New appointment**. Free slots are suggested from the branch's working hours (set in Smart Setup).
   Double booking is refused.
3. To cancel, use **Cancel** on the appointment row.
4. **Check-in QR** on a row opens a page where you **Create check-in QR**, then **Print** or **Share** a slip
   for the patient. **Make a new code** cancels the old one. The QR holds only a random code: no name, phone
   number or medical details.

### OPD queue (menu **Queue**, `/queue`)

1. Choose the **Branch**, pick the patient, set **Priority** (Normal or Urgent) and press **Add to queue**.
   The patient gets a **Token** number.
2. Move each token through **Call**, then **Start** (in consultation), then **Complete**, or **Skip** if the
   patient is absent.

### QR check-in (menu **QR check-in**, `/checkin`)

1. **Scan with camera**, or type the 26-character **Check-in code** and press **Look up**.
2. **Confirm the patient**: ask the patient to say their name before you press **Confirm check-in**. The queue
   token is shown. Give this number to the patient.
3. **Start kiosk mode** turns a reception screen into a self check-in kiosk. It shows only token numbers,
   never names. **Exit kiosk mode** returns to normal. Use the kiosk only on a device that staff can see,
   signed in with a reception account.

### Waiting-room display (TV screen)

On the **Queue** page press **Open waiting-room display**. A full-screen page (`/queue/display?branch=…`)
shows **Now serving** and **Waiting** tokens with the doctor's name and the patient's **initials only**. It
refreshes every 10 seconds. Open it on a TV or monitor signed in with a staff account, and do not leave that
computer unattended.

### Follow-ups (menu **Follow-ups**, `/follow-ups`)

The worklist shows follow-ups planned by clinicians (due today, overdue and so on) and **Missed appointments
(last 7 days)**. You can **Link appointment**, **Send reminder** or **Send 'we missed you'**. Reminders go to
the mock outbox in this release: nothing is really sent. Follow-up labels are administrative ("Review visit")
and must never contain a diagnosis or medicine name.

---

## 3. Doctor

### Consultation (menu **Consultation**, `/consultation`)

1. Open an existing consultation from **Open consultations**, or pick a patient (or their queue **Token**),
   enter the **Chief complaint** and press **Start consultation**.
2. **Vitals:** enter BP systolic/diastolic, pulse, temperature (°C), SpO₂, weight and blood glucose, then
   press **Record vitals**. Out-of-range values are rejected.
3. **Device readings to review:** readings from a Bluetooth device (or the simulator) appear here, marked
   **SIMULATED** when they come from the simulator. See [section 11](#11-medical-devices).
4. **Diagnosis:** enter a **Code** and **Description**, then **Add diagnosis**.
5. **Prescribe:** search a medicine (**Search medicine**) or tap a quick suggestion. For each medicine enter
   **Dose** (for example "1 tablet"), **Route**, **Frequency**, **Days**, **Quantity (as written)**, **Units
   to dispense** and **Instructions**. Add **Advice** and a follow-up if needed.
6. Press **Sign prescription**. If the patient has a recorded allergy, a **Safety check** appears. You must
   tick "I have reviewed and accept the allergy warning" to sign.
7. **Print Rx** opens a printable prescription with your name and registration number.
8. **Close consultation** when done. A closed consultation is read-only.

*Safety:*
- Signing is refused if any medicine lacks dose, route, frequency or days.
- A signed prescription cannot be edited. Use **Amend** with a **Reason for amendment**. The old version is
  kept as **Superseded**.
- Set your registration number in **Security → Profile** before you sign.

### Lab orders

Order tests from **Laboratory** → **New lab order** (see section 6). Tests come from the system's validated
test list: free-text tests are not possible.

### Clinical documents

Certificates, referral letters and discharge summaries are written in **Clinical documents** and signed by a
doctor (see section 10).

### Hospital work

Doctors also write MAR orders, record ER triage and dispositions, and run OT cases (section 9), and they can
use the **Scribe** (section 12).

---

## 4. Nurse

- **Vitals** in the consultation (section 3, step 2).
- **IPD nursing notes:** **IPD** → an admitted patient → **Nursing** → choose a **Type**, write the **Note**,
  optionally pulse, temperature and SpO₂ → **Add record**. Notes are append-only.
- **Nursing chart** (`/ipd/nursing`): see section 9.2 for the MAR, intake and output, care plans and the ICU
  flowsheet.
- **Emergency** triage and notes (section 9.4), **OT** checklist phases (section 9.5), **Ambulance** trips
  (section 9.7).
- **Medical devices:** capture readings on the Android app and review them (section 11).
- **Critical lab results:** record who was told (section 6).

---

## 5. Pharmacist

Menu **Pharmacy** (`/pharmacy`) has tabs: **Stock & dispensing**, **New sale**, **Sales**, **Purchasing**,
**Reports**, **Pricing & products**. The tabs you see depend on your permissions. The Pharmacy module is not
part of the Rural Clinic edition.

### Stock and dispensing (tab **Stock & dispensing**)

- **Stock alerts:** **Expiring ≤ 90 days**, **Expired**, **Low stock**.
- **Receive stock:** a quick receipt of one batch (drug, branch, batch no., expiry, quantity, unit cost,
  supplier). For purchases from a supplier, use a goods receipt (GRN) under **Purchasing** instead.
- **Signed prescriptions** → choose one → **Dispense**. Stock is taken earliest-expiry-first (FEFO) and never
  below zero. You cannot dispense more than was prescribed.
- **Stock batches** and **Stock movements** show the append-only stock ledger.

### Purchasing (tab **Purchasing**)

1. **Suppliers:** **Add supplier** with name, phone, GSTIN and drug licence number.
2. **New purchase order:** add lines (medicine, qty, rate excluding GST, GST rate) → **Create purchase order**
   → **Mark ordered** when sent (or **Cancel**).
3. **Receive goods (GRN):** choose **Against purchase order** (or **No purchase order**), enter the **Supplier
   invoice no.**, and for each line enter batch no., expiry, qty, free qty, **MRP** and **Selling price** (0 =
   from MRP or margin), and barcode → **Save goods receipt**. This creates the stock batches.

### Counter sale (tab **New sale**)

1. Choose the **Customer**: **Walk-in customer** (enter a name), or **Registered patient** with an optional
   **Signed prescription**.
2. Add medicines by **Scan a barcode or type a batch number** → **Find**, or **Search medicines** → **Add
   medicine**. Batches are chosen earliest expiry first.
3. Medicines marked **Needs a prescription (Schedule H/H1/X)** can be sold only against a signed prescription,
   if this rule is switched on in **Pricing & products**.
4. Enter a **Discount (₹)** if allowed. A discount above the clinic's limit needs approval permission.
5. **Add payment** (cash, UPI, card; split payments are allowed). A walk-in sale must be paid in full.
6. **Save bill**. Then **Print tax invoice (A4)** or **Print receipt (80 mm)**.

"Not priced" means the item has no selling price, MRP or margin yet. Fix it in **Pricing & products** or at
goods receipt.

### Returns and cancellation (tab **Sales**)

Open a bill from the **Pharmacy sales** list. To return, enter **Return qty** per line, tick **Back to stock**
if the medicine is fit for resale, give a **Reason** (3+ characters) and press **Create credit note**. The
refund is shown. **Cancel the whole bill** reverses the entire sale.

### Pricing & products (tab **Pricing & products**)

Set **Default margin over cost (%)**, **Maximum discount without approval (%)**, rounding, and whether a
prescription is required for Schedule H, H1 and X. Until these are saved, neutral defaults apply (no margin,
no discount). Per medicine you can set **HSN**, **GST rate**, **Schedule**, **Margin**, **Reorder level** and
**Barcode**.

*Safety:* the selling price is capped at MRP. The **Schedule H1 register** in Reports is a **draft format**: a
qualified reviewer must confirm it before you rely on it as the statutory register.

---

## 6. Lab technician

Menu **Laboratory** (`/lab`) has tabs: **Orders & results**, **Critical results**, **Prices & ranges**, **Lab
reports**. The Laboratory module is part of Clinic Plus + AI and higher editions.

### Orders and results

1. **New lab order:** patient, branch, **Priority** (Routine/Urgent), tests and **Clinical notes**.
2. Open the order → **Collect specimen** (with **Barcode**), or **Reject specimen** with a **Reason**.
3. **Import results:** enter each **Value**. The **Flag** is computed against the reference range.
4. **Verify**, then **Release**. Only released results reach the doctor's print, the report PDF and the
   patient portal.
5. A released result can be corrected only with **Amend** and a **Reason for amendment**. The history is kept.
6. **Cancel order** if the test is no longer needed.

### Lab billing

On an order, the lab **Billing** panel shows the price preview. **Bill this order** creates the lab invoice.
Payment is then collected in **Billing**. If tests are "not priced", set prices first in **Prices & ranges**.
**Print report** prints released results only.

### Critical results

The **Critical results** tab lists critical values until someone records **Told to (name, how)** and presses
**Record acknowledgement**. No SMS is sent: tell the doctor yourself and record it.

### Prices & ranges

There are no built-in prices. A test without a price cannot be billed. Set **Price** and **GST %** per test,
build **Panels (packages)**, and add **Reference ranges** by sex (Any, Male, Female). The test list itself is
a system-wide validated catalogue: clinics cannot add new tests.

*Safety:* the ranges you enter drive the flags. They must be checked by a pathologist before clinical use.

---

## 7. Billing and accounts

### OPD invoices (menu **Billing**, `/billing`)

1. Pick the patient → **New invoice**.
2. Add lines: **Type** (consultation, procedure, pharmacy, laboratory, other), **Description**, **Qty**,
   **Unit price**, **Tax %**. Add a **Discount** if needed. Totals and GST are computed by the server.
3. **Issue** the invoice. A draft can be **Void**ed.
4. **Take payment**: **Amount** and **Method** (Cash, UPI, Card). Partial payments are allowed. Over-payment
   is refused.
5. **Print receipt.**
6. **Refund:** amount and a reason of 3+ characters.
7. **Ledger** shows every charge, payment and refund.

The consultation fee saved in Smart Setup is **not** filled in on the bill automatically in this release.
Enter the price on the line yourself.

*Safety:* payments are **recorded only**. No payment gateway is connected: collect the money at the counter.
Credit notes for OPD invoices are not yet available.

### Pharmacy, lab and IPD billing

- Pharmacy sales: section 5.
- Lab invoices: section 6.
- IPD running bill, advances and final bill: section 9.3.
- **Insurance / TPA** claim tracking: section 9.6.

### Expenses and inventory

- **Expenses** (`/expenses`): **Record expense** with category, amount, date, reference and description. View
  the **Summary** by period and category. A wrong entry is **Void**ed with a reason.
- **Inventory** (`/inventory`, general non-drug items): **New item** with unit and reorder level. Record
  **Receive**, **Issue**, **Adjustment** or **Write-off** movements.

---

## 8. Admin and owner

| Menu | Path | What it does |
|---|---|---|
| Smart Setup | `/setup` | Step-by-step wizard: clinic details, branch, staff, language, working hours, fees, prescription layout, billing, printer, appointments, plan |
| Members | `/settings/members` | **Invite a member** (e-mail invitation) or **Create account** with an initial password. Set role and branch. **Suspend**, **Reactivate**, **Sign out everywhere**. Revoke pending invitations |
| Organization | `/settings/organization` | Name, contact, GSTIN, PIN code, **Default language**, **Letterhead note**, and **MFA required for roles** |
| Branches | `/settings/branches` | **New branch** (name, code, address, phone, GSTIN). The branch code cannot be changed later. Deactivate or activate |
| Printers | `/settings/printers` | Printer profiles (A4, A5, thermal 80 mm, thermal 58 mm), margins, text size, default per document, **Test page** |
| Medical devices | `/settings/devices` | Register or retire Bluetooth devices (section 11) |
| Subscription | `/settings/subscription` | Current edition, trial, usage and limits, compare plans, **Request plan change** |
| Billing & invoices | `/settings/billing` | Software (SaaS) billing: pay for the edition or AI credit packs. In the demo this is a **payment simulator**: no money moves |
| Support | `/support` | Raise and track support tickets |
| Audit log | `/settings/audit` | Every action, including reads of patient data, filterable by action |
| Data & exit | `/settings/data` | Owner only: **Download export (.zip)** of all data; **Request offboarding** (closing the account) |
| Communications | `/communications` | Message templates, patient consent, quiet hours, spend cap, usage. **Mock outbox: not sent** |

*Safety:*
- Members in roles selected under **MFA required for roles** must set up two-step verification before they can
  use the system. Enrol yourself first if you select your own role.
- The data export contains patient health information. Store it securely. Every export is recorded in the
  audit log.
- Offboarding deletes data after the retention period. Export first.
- The dashboard shows a **Set up your organization** checklist until setup is complete.

---

## 9. Hospital modules

These menus appear only in the Hospital Core, Hospital Advanced and Enterprise editions (OT: Hospital Advanced
and Enterprise).

### 9.1 IPD: wards, beds, admission and discharge (menu **Inpatient (IPD)**, `/ipd`)

Tabs: **Wards & admissions**, **Nursing chart**, **Billing desk**, **Tariff & rules**, **Reports**.

1. **New ward** (name, type, branch), then **Add bed** with a **Label**. The bed board shows Available,
   Occupied, Maintenance and Blocked beds.
2. **Admit patient:** choose the patient, a free bed and the **Admission reason** → **Admit**.
3. **Transfer:** choose **Transfer to** (a free bed) and a **Reason**.
4. **Discharge:** choose the **Outcome** (Recovered, Improved, Referred, Left against advice, Death,
   Transferred out) and write the **Discharge summary**. Settle the bill at the billing desk (9.3).

### 9.2 Nursing chart, MAR and ICU flowsheet (`/ipd/nursing`)

Choose the **Admitted patient**, then:

- **Medication administration record (MAR):** a doctor adds orders with **Add order** (medicine, dose, route,
  frequency, PRN, instructions). Nurses **Record** each dose as given, held, refused or missed. A reason is
  needed if the dose was not given. Orders can only be stopped (**Stop order**, with a reason), never edited.
- **Intake and output:** **Add entry** (type, volume in ml, note). The balance is shown. A wrong entry is
  voided with a reason.
- **Care plans:** goal, interventions, evaluation → **Save evaluation** or **Resolve**.
- **ICU flowsheet:** hourly rows with vitals, MAP, CVP, urine/h, ventilator settings (**Vent mode**, FiO₂,
  PEEP, tidal volume, rate) and infusions → **Add row**. Rows are permanent. A wrong row is voided with a
  reason.

*Safety:* the software records what staff decide. It does not calculate doses or raise clinical alerts on
these charts.

### 9.3 IPD running bill, deposits and final bill

**Billing desk** (`/ipd/billing`) lists stays and **Discounts waiting for approval**. **Open bill** shows the
stay:

- **Running bill**: bed days (from the owner's bed-day rule), posted charges, package, tax and balance.
- **Post a charge**: **From the tariff** or an **Ad-hoc line**. Also **Post a lab order** and **Post a ward
  dispense**. Items already on the bill are skipped.
- **Package**: **Apply package** or **Remove package**.
- **Advances**: **Take advance** (method, reference) and **Refund advance**. Each advance gives a **Receipt**.
- **Discounts**: **Request discount** with a reason. Approval is by a permitted role, up to the owner's limit.
- **Discharge settlement**: the advance is applied first. Optionally **Pay now**, then **Settle and issue the
  final bill**. An excess advance is refunded the way it was paid (cash first). A balance left now stays due
  and is collected later from Billing.
- **Credit note (correction)** after settlement. Settled bills never change.
- **Print final bill.**

If the page says the owner has not set the bed-day rule, no bed charge is added until **Tariff & rules** is
saved.

**Tariff & rules** (`/ipd/tariff`): no prices are built in. The owner sets the **Bed-day rule** (calendar day
or every 24 hours, grace hours, discharge day), the **Highest discount allowed**, **Tariff items** (code,
name, category, unit, rate, GST, SAC), **Room categories** (daily bed rate per ward) and **Packages**.

*Safety:* "Recorded only: no payment gateway is connected. Collect the money at the counter." The final-bill
format awaits an accountant's review.

### 9.4 Emergency (menu **Emergency**, `/er`)

1. **Register arrival:** a registered patient, or **Or describe an unidentified patient**. Choose the
   **Arrival** mode and enter the **Chief complaint**.
2. The **Emergency board** sorts the most urgent first. Open a visit → **Record triage** (level 1
   Resuscitation to 5 Non-urgent, vitals, GCS, pain).
3. **Add note**. **Link registered patient** once an unidentified patient is identified.
4. **Record medico-legal case (MLC)** with MLC number, police station and details. An MLC cannot be un-marked.
5. **Disposition** (admitted, discharged, referred out, LAMA, expired) → **Close visit**.
6. **MLC register**: a list of MLCs by date range.

*Safety:* "Triage level and every decision are recorded by staff; the software does not triage."

### 9.5 Operation theatre (menu **Operation theatre**, `/ot`)

1. **Add theatre** (code, name, branch).
2. **Book a case:** theatre, patient, procedure, surgeon, anaesthetist, anaesthesia, start and end. Double
   booking is refused.
3. **WHO surgical safety checklist:** confirm every item in each phase → **Record this phase**.
4. **Start case** (only after sign in and time out). **Complete case** (only after sign out and the operative
   note). **Cancel case** needs a reason.
5. **Theatre notes:** **Save note (cannot be edited)**.

### 9.6 Insurance and TPA claims (menu **Insurance / TPA**, `/tpa`)

Tracking only: no insurer or TPA portal is connected.

1. **Add payer** (name, type, contact).
2. **Add policy** for a patient (policy number, member ID, sum insured, valid to).
3. **Open claim for admission**, then record each step as it happens: estimate, **Pre-auth approved**,
   **Claimed**, **Settled**, any **Deduction**, with amounts and notes.
4. Money received is entered in Billing as usual.

### 9.7 Ambulance (menu **Ambulance**, `/ambulance`)

1. **Add vehicle** (number, type, driver, driver phone).
2. **Request a trip:** trip type, caller and phone, pick-up location, destination, patient if known.
3. Move the trip through **Dispatch**, **At scene** and **Complete** (odometer, notes), or **Cancel** it.

There is no GPS tracking.

---

## 10. Documents, certificates and printing

### Clinical documents (menu **Clinical documents**, `/documents`)

1. Choose the patient. For a discharge summary, also choose the **Admission**.
2. Choose the **Document** type: Discharge summary, Sick-leave certificate, Fitness certificate or Referral
   letter → **New draft**.
3. Fill the fields → **Save draft**. Drafts print with "DRAFT — NOT VALID".
4. A doctor presses **Sign document** with their **Medical registration number**. A signed document cannot be
   edited. It can only be voided (**Void document**, with a reason; it then prints as "VOID").
5. **Print / save PDF.**

### Printing

All printing uses the browser's print window. The software cannot see your printers.

| What | Where |
|---|---|
| Prescription | Consultation → **Print Rx** |
| OPD receipt | Billing → **Print receipt** |
| Pharmacy tax invoice / receipt | Pharmacy sale → **Print tax invoice (A4)** / **Print receipt (80 mm)** |
| Lab report | Lab order or Critical results → **Print report** (released results only) |
| IPD final bill | IPD bill → **Print final bill** |
| Certificates, letters, summaries | Clinical documents → **Print / save PDF** |
| Check-in slip | Appointments → **Check-in QR** → **Print** |
| Test page | Printers → **Test page** |

Set up paper sizes in **Printers** (section 8). Print the test page once on real paper to check the alignment.
Real thermal printers have not yet been tested with this release.

---

## 11. Medical devices

**Settings → Medical devices** (`/settings/devices`) lists the Bluetooth BP monitors and pulse oximeters the
clinic allows. **Register device**: type, name, Bluetooth address (`AA:BB:CC:DD:EE:FF`, or `SIM-XXXXXXXX` for
the simulator) and model. **Retire** removes a device from use.

**Important:**
- **No device model has been validated on real hardware.** The demo uses the **simulator** only, and its
  readings are synthetic and marked **SIMULATED**.
- Readings are captured on the **Android app** (Consult → *Measure with device*) and are **not part of the
  record** until a clinician accepts them.
- **Clinician review is mandatory.** In **Consultation → Device readings to review**:
  - **Accept into vitals** needs the tick "This reading belongs to *patient* and was measured just now".
  - **Reject** needs a reason.
  - Check flags such as a clock warning before you accept.

---

## 12. AI features

AI features are **assistive only**. No hosted language model or speech recognition is connected in this
release. The engines are rule-based or mock engines.

### Scribe (menu **Scribe**, `/ai/scribe`; doctors, Clinic Plus + AI and higher)

1. A consultation must already be open (start it on the Consultation page).
2. Choose the **Consent notice language**, tick that the patient (or guardian) has given verbal consent, and
   press **Start scribe session**.
3. **Type or paste** the transcript (English, मराठी or हिंदी). Speech recognition is not available, and no
   audio is recorded or stored.
4. **Create draft**. The draft is marked **DRAFT — review and edit before accepting**. "Medications discussed"
   are quoted for checking only. They are **not a prescription**.
5. Edit the note, tick **I have reviewed and edited this note**, then **Accept into consultation note**, or
   **Discard**.

**The clinician is responsible for the final note.** The scribe does not diagnose or prescribe.

### Scan paper document (menu **Scan paper document**, `/ai/ocr`; Multi-Specialty Clinic, Hospital Advanced, Enterprise)

Turns a photo or scan of a paper document (an outside lab report, a referral letter, an old prescription)
into text in the patient's record.

1. The owner or admin switches the feature on the first time (**Switch it on**).
2. Pick the patient, type a title (for example "Outside lab report") and tick the languages on the page
   (English, मराठी, हिन्दी).
3. Choose the photo or scan (PNG or JPEG, up to 6 MB). On a phone browser this can open the camera.
4. Press **Read text**. The text is read on the hospital's own server; the image is not stored.
5. Check **every line** against the paper. Words the engine was unsure of are highlighted. A warning appears
   when the confidence is low. Correct the text in the box.
6. Tick **I compared this text with the paper document and corrected it**, then **Accept into the patient's
   record**. Alternatively, type a reason and **Discard**.

**Safety:** OCR makes mistakes, especially with Devanagari conjuncts, stamps, poor light and handwriting
(handwriting is not supported). Numbers such as lab values and doses must be checked against the paper.
The text is never turned into lab results or prescriptions automatically.

### Other AI menus

- **Copilot** (`/copilot`): answers questions about the clinic's own figures, using rule-based report
  functions, and shows "How this was computed". The owner or admin must first press **Switch on the Copilot**.
  It gives operational information only, never clinical advice.
- **Forecasts** (`/ai/forecasts`), **Knowledge** (`/ai/knowledge`, keyword search with citations), **AI
  proposals** (`/ai/agents`, suggestions that a person approves). These appear only in editions that include
  them.

---

## 13. Patient portal

Editions: Clinic Plus + AI and higher.

- Address: `/portal/<clinic-slug>` (for example `/portal/sunrise-demo`). Give patients this link.
- **Sign in:** the patient enters the **Mobile number** registered at the clinic → **Send code** → enters the
  **6-digit code** → **Sign in**. In this release the code goes to the mock outbox. In the demo, staff can see
  it in **Members → Demo outbox**.
- **Book an appointment:** choose the branch and date, pick a free time, and enter an optional reason →
  **Book**. Booking follows the working hours and slot limits. A patient can hold at most 3 open bookings.
  Bookings can be cancelled.
- The patient sees their signed prescriptions, **released** lab results, signed documents and bills. Online
  payment is not available: patients pay at the billing desk.
- Only the patient's own records are shown, and every access is logged.

---

## 14. Reports

| Report | Where |
|---|---|
| Operational summary (IPD occupancy, billing revenue and refunds, expenses by category, inventory below reorder level) | **Reports** (`/reports`) |
| Doctor performance & profit (consultations, waits, collections, pharmacy cost of goods, net profit) | **Reports → Doctor performance & profit report** (`/reports/advanced`; editions with advanced analytics, needs finance permission) |
| Pharmacy sales, GST and HSN summaries, profit by medicine, purchases, stock alerts, H1 register (draft) | **Pharmacy → Reports** |
| Lab analytics (orders, turnaround, critical results, revenue) | **Laboratory → Lab reports** |
| IPD billed, collected, outstanding, advances, open stays | **IPD → Reports** |
| ER MLC register | **Emergency → MLC register** |

The IPD, lab and pharmacy reports are marked as **drafts for your accountant or in-charge to review**. They
are not statutory returns.

---

## 15. Troubleshooting

| Message or problem | What to do |
|---|---|
| "Your role does not have access to this page." | Ask the owner or admin to change your role |
| A menu is missing | Not in your role or edition. Check **Subscription → Features included** |
| Red offline banner (web) | Wait for the connection. Nothing is saved offline on the web |
| "Not priced" (pharmacy, lab) | Set prices in **Pricing & products** or **Prices & ranges** |
| No bed charge on an IPD bill | The owner must save the **Bed-day rule** in **Tariff & rules** |
| No free slots shown | Set working hours in **Smart Setup** |
| Printout misaligned | Adjust margins in **Printers**, then print the **Test page** |
| Reset or invitation e-mail not received | In this release messages go to the mock outbox. Admins can see it in **Members** (development builds) |
