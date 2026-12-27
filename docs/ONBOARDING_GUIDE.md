# Onboarding guide: first day for a new clinic or hospital

> **Release candidate for pilot use with synthetic data only.** This software is not certified for clinical or
> commercial production. Use invented patients until the production gates in `DEPLOYMENT.md` and
> `MODULE_COMPLETION_MATRIX.md` (section 20) are complete.

This guide is for the **clinic owner** (or the administrator the owner appoints). It follows the order that
works best on the first day. Day-to-day use by each role is in [USER_MANUAL.md](USER_MANUAL.md).

**Nothing is pre-priced.** Consultation fees, lab test prices, pharmacy margins, IPD room rates, tariffs and
packages are all empty until **you** enter them. The software has no built-in prices.

## 1. Account and edition

**Creating the clinic account.** The web app has no public sign-up page in this release. A new clinic account
(organisation plus owner login) is created through the API (`POST /api/v1/auth/register`, with organisation
name, a short **slug**, owner name, e-mail, password and an optional edition code). Your vendor or installer
normally does this for you. The slug (lowercase letters, digits and hyphens) becomes part of your patient
portal address (`/portal/<slug>`) and cannot be changed later from the web app.

**Edition.** Every new clinic starts on a **trial** of one edition (30 days for the public editions). The
edition decides which menus appear and the limits on staff, branches, beds, AI credits and messages:

| Edition | For | Key modules beyond OPD (patients, appointments, queue, consultation, billing) |
|---|---|---|
| BioNova Rural Clinic | Single-doctor rural clinic, Android-first | Offline Android app, SMS (mock) |
| Clinic Starter | Small clinic | + Pharmacy, inventory, expenses |
| Clinic Plus + AI | Clinic with a lab | + Laboratory, advanced reports, AI scribe/copilot, patient portal |
| Multi-Specialty Clinic | Several departments/branches | + Departments, up to 5 branches, knowledge assistant |
| Hospital Core | Hospital | + IPD, beds, nursing, emergency, insurance/TPA |
| Hospital Advanced | Larger hospital | + Operation theatre, AI forecasts/agents, FHIR export |
| Enterprise | Groups (contract) | Unlimited, custom roles, API access |

The full list of features and limits is in [COMMERCIAL_FEATURE_MATRIX.md](COMMERCIAL_FEATURE_MATRIX.md).
To change edition: **Subscription** (`/settings/subscription`) → **Compare plans** → **Request plan change**.
This opens a support ticket. Software payments (**Billing & invoices**, `/settings/billing`) run on a payment
simulator in the demo, so no money moves.

## 2. Smart Setup wizard (menu **Smart Setup**, `/setup`)

Sign in as the owner. The dashboard shows **Finish setting up your clinic** → **Start Smart Setup**. The
wizard saves your progress. You can **Skip for now** on any step and come back later.

| Step | What to enter |
|---|---|
| Clinic details | Name patients know you by, phone, address, city, clinic registration number, GSTIN (optional). Printed on prescriptions and receipts |
| Branch | Your main clinic (name and short code). Add more only if you work from several places |
| Doctors & staff | E-mail and role for each person. Each receives an invitation to set their own password |
| Language | The clinic's main language (English, मराठी, हिंदी). Everyone can still switch at the top of the screen |
| Working hours | Opening and closing time per weekday, optional lunch break, closed days. Used to suggest appointment slots and portal booking times |
| Consultation fees | Clinic consultation fee, follow-up fee, follow-up validity (days), optional per-doctor fee |
| Prescription layout | Header and footer text, paper size, labels language (including English + मराठी + हिंदी), show the doctor's registration number |
| Billing | Bill number prefix, receipt footer, accepted payment methods, show GSTIN on bills |
| Printer | The printer you will mostly use (more in **Printers**) |
| Appointments | Appointment length, patients per slot, online-booking preference |
| Your plan | Shows your edition and trial end. Nothing is charged here |

Press **Finish setup** when done. You can change all of this later.

> Note: in this release the fee saved here is **not** filled in automatically on OPD bills. Staff type the
> price on each bill line. Working hours can be edited only in Smart Setup, not on the Branches page.

## 3. Branches (menu **Branches**, `/settings/branches`)

**New branch**: name, branch code, address, phone, GSTIN (15 characters). The code cannot be changed later.
Deactivate a branch instead of deleting it. The number of active branches is limited by your edition.

## 4. Members and roles (menu **Members**, `/settings/members`)

- **Invite a member** (e-mail invitation, recommended) or **Create account** with an initial password (10+
  characters; ask the person to change it at first sign-in).
- Choose a **Role**: Administrator, Doctor, Nurse, Receptionist, Pharmacist, Lab technician, Billing staff or
  Auditor. Choose a **Branch** or **All branches**.
- Doctors and pharmacists must add their **Professional registration number** in **Security → Profile**. It
  is printed on prescriptions and certificates.
- **Organization → MFA required for roles**: we recommend requiring two-step verification for Owner,
  Administrator, Doctor and Billing. Enrol yourself first in **Security**.
- Use **Suspend** when someone leaves. **Sign out everywhere** ends their sessions on all devices.

## 5. Tariffs and price lists (all owner-configured)

| What | Where | Notes |
|---|---|---|
| OPD consultation fee | Smart Setup → Consultation fees | Reference value for staff (see the note in section 2) |
| Lab test prices, GST, panels, reference ranges | **Laboratory → Prices & ranges** (`/lab/pricing`) | A test without a price cannot be billed. Have a pathologist check the ranges |
| Pharmacy margin, maximum discount, rounding, Schedule H/H1/X rule | **Pharmacy → Pricing & products** (`/pharmacy/setup`) | Until saved: no margin, no discount |
| IPD bed-day rule, maximum discount, tariff items, room rates per ward, packages | **IPD → Tariff & rules** (`/ipd/tariff`) | No bed charge is added until the bed-day rule is saved |
| Message templates and spend cap | **Communications** | The outbox is a mock in this release: nothing is sent |

## 6. Pharmacy master data (Clinic Starter and above)

1. **Pharmacy → Pricing & products:** save the settings, then for each medicine you stock set **HSN**, **GST
   rate**, **Schedule**, **Margin**, **Reorder level** and **Barcode**.
2. **Pharmacy → Purchasing → Add supplier** (name, phone, GSTIN, drug licence number).
3. Enter opening stock as a **goods receipt (GRN)** with batch, expiry, MRP and selling price, or use
   **Receive stock** on the Stock tab.

The medicine list is a system-wide validated catalogue. You choose prices, tax and stock, but you cannot add
new medicine names yourself in this release.

## 7. Lab test catalogue (Clinic Plus + AI and above)

The test list is a system-wide validated catalogue (no free-text tests). Your job is to set **prices**, build
**panels**, and enter **reference ranges** (by sex) in **Laboratory → Prices & ranges**. You cannot add new
test codes yourself in this release.

## 8. Wards and beds (hospital editions)

**IPD → New ward** → **Add bed** for each bed. Then set the **Room tariff** for each ward in **Tariff &
rules**. The bed count is limited by your edition.

## 9. Printers and paper sizes (menu **Printers**, `/settings/printers`)

1. **Add printer**: name, paper (**A4 sheet**, **A5 sheet (half A4)**, **Thermal roll 80 mm**, **Thermal roll
   58 mm**), margins (0–50 mm), text size (0.5–2), notes, and the documents it is the default for.
2. Press **Test page** and print it on the real printer to check alignment. Adjust the margins if needed.
3. Printing goes through the browser's print window. In that window, choose the same paper size and turn off
   the browser's own headers and footers.

Real thermal printers have not been tested with this release.

## 10. Android app

- Every edition includes the offline Android app. Install and connect it as described in
  [ANDROID_INSTALL.md](ANDROID_INSTALL.md).
- Each user signs in with their own account and sets a 4–8 digit app PIN.
- The current APK is a **demo build** (debug-signed, not on the Play Store). It talks only to a demo server
  on your local Wi-Fi.
- To use Bluetooth BP monitors or pulse oximeters, register them in **Medical devices** first. No real model
  has been validated yet: use the simulator for training only.

## 11. Backups and your data

- **Server backups** are run by whoever hosts the server: `scripts/backup.sh` makes an encrypted nightly
  database dump, and `scripts/restore.sh` restores it into a new database (see the **Backups & restore**
  section of `DEPLOYMENT.md`). Ask your host to confirm that backups run nightly, are copied off-site, and
  that a restore has been tested.
- **Your own copy:** the owner can download all data from **Data & exit** → **Download export (.zip)**. It
  contains patient health information, so store it encrypted and share it only with authorised people.
- **Android phones** are not a backup. Unsynced work exists only on the phone until it syncs.

## 12. First-day checklist

| # | Task | Where | Done |
|---|---|---|---|
| 1 | Owner signs in, sets up two-step verification | Security | ☐ |
| 2 | Clinic details, GSTIN, default language | Smart Setup / Organization | ☐ |
| 3 | Main branch (and others) | Smart Setup / Branches | ☐ |
| 4 | Working hours, appointment length and slots | Smart Setup | ☐ |
| 5 | Invite staff with the correct roles | Smart Setup / Members | ☐ |
| 6 | Doctors add their registration numbers | Security → Profile | ☐ |
| 7 | MFA policy for sensitive roles | Organization | ☐ |
| 8 | Consultation fees, prescription layout, bill prefix | Smart Setup | ☐ |
| 9 | Pharmacy settings, product tax data, suppliers, opening stock | Pharmacy tabs | ☐ |
| 10 | Lab prices, panels, reference ranges | Laboratory → Prices & ranges | ☐ |
| 11 | Wards, beds, bed-day rule, tariff, room rates, packages (hospitals) | IPD | ☐ |
| 12 | Printers added and test pages printed | Printers | ☐ |
| 13 | Android app installed and tested on each phone | ANDROID_INSTALL.md | ☐ |
| 14 | Backup and restore confirmed with the host; first data export stored safely | DEPLOYMENT.md / Data & exit | ☐ |
| 15 | Dry run with invented patients: register → queue → consult → bill → print | USER_MANUAL.md | ☐ |

---

## मराठी सारांश

> ही आवृत्ती फक्त **पायलट चाचणीसाठी, काल्पनिक (synthetic) डेटासह** आहे. ती वैद्यकीय किंवा व्यावसायिक वापरासाठी प्रमाणित
> नाही. खऱ्या रुग्णांची माहिती भरू नका.

1. **खाते व आवृत्ती (Edition):** नवीन दवाखान्याचे खाते विक्रेता/इंस्टॉलर तयार करतो. प्रत्येक दवाखाना एका आवृत्तीच्या
   चाचणी कालावधीने (trial) सुरू होतो. आवृत्ती बदलायची असल्यास **सदस्यता → योजना बदलाची विनंती** वापरा.
2. **स्मार्ट सेटअप:** दवाखान्याची माहिती, शाखा, कर्मचारी, भाषा, कामाच्या वेळा, तपासणी फी, प्रिस्क्रिप्शनचा नमुना, बिलिंग,
   प्रिंटर आणि अपॉइंटमेंट या क्रमाने भरा. कोणतीही पायरी नंतर करता येते.
3. **शाखा व सदस्य:** प्रत्येक व्यक्तीला योग्य भूमिका (डॉक्टर, नर्स, रिसेप्शन, फार्मासिस्ट, लॅब, बिलिंग) द्या. डॉक्टरांनी
   **सुरक्षा → प्रोफाइल** मध्ये नोंदणी क्रमांक भरावा. महत्त्वाच्या भूमिकांसाठी दोन-टप्पी पडताळणी (MFA) अनिवार्य करा.
4. **दर व किंमती:** सॉफ्टवेअरमध्ये कोणतेही दर आधीपासून नाहीत. लॅब दर, फार्मसी मार्जिन, IPD खोली दर, दरपत्रक व पॅकेजेस
   मालकानेच भरायचे आहेत.
5. **फार्मसी व लॅब:** औषधे आणि लॅब चाचण्यांची यादी प्रणालीची आहे. तुम्ही HSN, GST, किंमत, साठा, पुरवठादार,
   पॅनेल व संदर्भ मर्यादा (reference range) भरा.
6. **प्रिंटर:** कागदाचा आकार (A4, A5, थर्मल 80/58 मिमी) निवडा आणि चाचणी पान छापून तपासा.
7. **Android अॅप:** [ANDROID_INSTALL.md](ANDROID_INSTALL.md) प्रमाणे बसवा. प्रत्येक वापरकर्ता स्वतःचा 4–8 अंकी PIN ठेवतो.
8. **बॅकअप:** सर्व्हरचा रात्रीचा एन्क्रिप्टेड बॅकअप व त्याची पुनर्स्थापना (restore) तपासून घ्या. मालक **डेटा व बाहेर पडणे**
   मधून संपूर्ण डेटाची ZIP प्रत घेऊ शकतो. ती सुरक्षित ठेवा.
