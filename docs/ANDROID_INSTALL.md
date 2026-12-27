# Installing the Android demo app

> **Demo build, synthetic data only.** The APK described here (`aditya-bionova-hms-LAN-DEMO.apk`) is a **LAN
> demo build**. It is **signed with the Android debug certificate** and is **not published on the Google Play
> Store**. It is for evaluation and pilot training only. Do not distribute it, and never enter real patient
> data. This release is not certified for clinical or commercial production use, and has not yet been checked
> on a range of real phones (see `docs/ANDROID_BUILD.md`, section 4).

## 1. Before you start

- An Android phone with Android 8 or newer (the build allows Android 7.0, API 24, but has not been checked on
  it), with about 200 MB free.
- The demo server running on a computer on the **same Wi-Fi** (see [DEMO.md](DEMO.md), section 2). Its start
  script prints the address for the phone, for example `Android demo app: server address 192.168.1.20:8000`.
- The APK file (about 77 MB) and its SHA-256 checksum, both supplied with the demo. The APK is not stored in
  the repository.

## 2. Install the APK

1. Copy `aditya-bionova-hms-LAN-DEMO.apk` to the phone by USB, by e-mail to yourself, or through Google Drive.
2. Check that the file's SHA-256 matches the value you were given.
3. Open the file on the phone. Android asks you to **allow installs from this source** (Files, Chrome, Drive,
   and so on). Allow it for this install. On older phones the setting is **Settings → Security → Unknown
   sources**.
4. Google Play Protect may warn that the app is from an unknown developer. This is expected for a
   debug-signed demo. Choose **Install anyway**.
5. Afterwards you can switch "install unknown apps" off again for that source.

The app appears on the home screen as **Aditya BioNova HMS**. Every screen shows a red strip saying **DEMO ·
synthetic data only**.

## 3. Connect to the demo server

On first start the app opens the **Demo server** screen.

1. In **Server address**, type the address printed by the demo script, for example `192.168.1.20:8000`.
   - If you type no port, `:8000` is added (`192.168.1.20` becomes `http://192.168.1.20:8000`).
   - Plain `http://` is accepted **only** for private network addresses (`10.x.x.x`, `172.16–31.x.x`,
     `192.168.x.x`, or a `.local` name). Any other host must use `https://`.
2. Tap **Connect**. The app checks the server before saving it:
   - "No server answered at …": check that the demo is running, that phone and computer are on the same
     Wi-Fi, and that the computer's firewall allows port 8000 (on Windows, allow Docker Desktop for *Private*
     networks).
   - "… is not an Aditya BioNova HMS demo server": wrong address or port.
   - "That server reports a production environment": the demo app never connects to a production server.
3. The address is kept in the phone's secure storage.

**Changing the server later:** on the sign-in screen tap **Change demo server**. This **deletes the app's local
data** on the phone, because that data belonged to the previous server. Sync first.

(Ordinary, non-demo builds have no such screen: their server address is fixed when the app is built and they
use HTTPS only.)

## 4. First sign-in

1. Enter **Email** and **Password** (and the clinic slug if the app asks for one). The demo accounts are
   listed in [DEMO.md](DEMO.md), section 4. All demo accounts share the password given there.
2. If two-step verification is on for your role, enter the 6-digit code from your authenticator app, or a
   recovery code.
3. **Set an app PIN** of 4 to 8 digits. You need it to open the app, even with no network. After too many wrong
   PINs you must sign in online again. Work saved on the phone is kept.
4. The tabs you see depend on your role:

| Role | Tabs |
|---|---|
| Doctor | Queue · Consult · Rx · Patients · Sync |
| Receptionist, nurse, billing, others | Queue · Register · Appointments · Billing · Sync |
| Owner, admin | Overview · Queue · Register · Rx · Billing · Sync |
| Pharmacist | Stock · Patients · Sync |

The ⋮ menu also has **Rural clinic mode** (large buttons, bigger text, four steps: Register → Queue → Fast Rx →
Bill), reports, **Pharmacy counter sale**, **Pharmacy sales**, **IPD billing**, **Medical devices** and
**Open-source licences**, each only if your role and edition allow it. The language button (文A) switches
between English, मराठी and हिंदी.

## 5. Offline mode and sync

The status chip in the top bar shows **Online**, **Offline**, **Pending sync**, **Syncing**, **Conflict** or
**Action required**.

**Works offline** (saved on the phone, encrypted, sent later): patient registration, queue entries,
appointment drafts, consultation note drafts, prescription **drafts**, bill **drafts**, and stock-count drafts
(stock counts are never sent automatically).

**Needs a connection:** signing a prescription, taking a payment, completing a consultation, posting a stock
adjustment, printing a signed Rx or receipt, and reports. These buttons show "Needs connection" while offline.
Refunds, discharge and lab result release are not offered in the app.

**How sync works:**
- The app syncs when you save something, when the app is opened or unlocked, at sign-in, when the network
  returns, and when you tap **Sync now** in the **Sync** tab (Sync centre). It does **not** sync in the
  background while the app is closed.
- Each item is sent with a unique key, so it is never applied twice, even after a retry or a crash.
- Every item is checked again by the server. A possible **duplicate patient** or a changed record becomes a
  **Conflict**. You then choose explicitly (keep mine, use the server record, merge by review, or discard).
  Nothing is overwritten silently.
- An item the server refuses, or that has failed 10 times, becomes **Action required**: **Retry now** or
  discard it.
- **Clear cached patient data** in the Sync centre removes downloaded patients but keeps unsynced
  registrations.

**Before signing out**, sync. If changes have not reached the server, the app warns you, and signing out
deletes them. If an administrator signs the phone out remotely, unsynced work is locked away on the phone and
released only when the same user signs in again.

## 5a. Hospital screens and background sync (release candidate)

- **Emergency board** (staff with emergency access, hospital editions): lists arrivals in the server's
  order, with coloured triage badges. **Register arrival** covers identified and unidentified patients.
  On a visit, staff choose triage level 1–5 themselves; nothing is suggested.
- **Nursing chart** (from the IPD worklist): record each medication dose as given, held, refused or
  missed. Every status except "given" needs a reason. Add intake and output entries and see the daily
  balance. A retried save never records a dose or an entry twice.
- **Tablets** (screens 840 dp and wider): the emergency board and the IPD worklist show the selected item
  beside the list.
- **Background sync:** while you are signed in and changes are waiting, the phone tries to send them about
  every 15 minutes when it has a network connection, even with the app closed. It stops when the queue is
  empty, when you sign out, or when the device is revoked. *Not yet verified on a real phone.*
- **"Still processing"** means the server is busy with the same item; the app retries by itself.
- **PDFs** print Marathi and Hindi text using the bundled Noto Sans Devanagari font. Joined letters
  (conjuncts) print in their separated form, for example क्ष as क् + ष.

## 6. Medical devices and the simulator

The demo APK includes a Bluetooth **device simulator** (a simulated BP monitor and pulse oximeter, with
scenarios such as normal, high and irregular, and no clock).

1. ⋮ → **Medical devices** → **Pair** the simulated device (it must also be registered on the web under
   **Settings → Medical devices**; the demo data already has two).
2. **Consult** → the patient's draft → **Measure with device** → **Start measurement** → **Save for clinician
   review**.
3. The reading is **not part of the record** until a clinician accepts it (on the web Consultation page or
   **Review device readings** in the app). Accepting needs the "this reading belongs to this patient" tick.
   Rejecting needs a reason.

Simulated readings are synthetic and marked **SIMULATED**. **No real device model has been validated.** The
code for real Bluetooth devices exists but has not been tested with hardware. Bluetooth (and, on Android 11
and older, location) permission is asked for only when you open the device screens. Camera permission is
asked for only when you scan a barcode or QR code.

## 7. Uninstall

1. Sync first, or accept that unsynced work on this phone will be lost.
2. Long-press the **Aditya BioNova HMS** icon → **Uninstall** (or **Settings → Apps → Aditya BioNova HMS →
   Uninstall**).

Uninstalling deletes everything the app stored on the phone. Data already on the server is not affected. If
the app shows **Offline data could not be unlocked** (for example after moving to a new phone), first try
**Try again**. If that keeps failing, **Reset local data** deletes the local data only.

---

## मराठी सारांश

> हे **डेमो APK** आहे: Android debug प्रमाणपत्राने स्वाक्षरी केलेले, **Google Play Store वर प्रकाशित नाही**. फक्त चाचणी व
> प्रशिक्षणासाठी, काल्पनिक डेटासह वापरा. खऱ्या रुग्णांची माहिती भरू नका.

1. **बसवणे:** APK फोनवर कॉपी करा, SHA-256 तपासा, फाइल उघडा आणि "या स्रोतातून इंस्टॉल करण्यास परवानगी द्या" (Unknown
   sources) निवडा. Play Protect चा इशारा आल्यास **Install anyway** निवडा.
2. **सर्व्हर पत्ता:** फोन व संगणक एकाच Wi-Fi वर असावेत. **Demo server** स्क्रीनवर डेमो स्क्रिप्टने दाखवलेला पत्ता (उदा.
   `192.168.1.20:8000`) टाइप करून **Connect** दाबा. फक्त खाजगी नेटवर्क पत्त्यांसाठी `http://` चालतो. सर्व्हर बदलल्यास
   फोनवरील स्थानिक डेटा पुसला जातो.
3. **पहिले लॉगिन:** ई-मेल व पासवर्डने लॉगिन करा आणि 4–8 अंकी PIN ठेवा. भूमिकेनुसार टॅब दिसतात. 文A बटणाने मराठी/हिंदी
   निवडा.
4. **ऑफलाइन:** नोंदणी, रांग, अपॉइंटमेंट, प्रिस्क्रिप्शनचा मसुदा आणि बिलाचा मसुदा ऑफलाइन जतन होतात. नेटवर्क परतल्यावर
   किंवा **Sync now** दाबल्यावर ते सर्व्हरवर जातात. प्रिस्क्रिप्शनवर स्वाक्षरी व पेमेंटसाठी नेटवर्क आवश्यक आहे. Conflict
   आल्यास तुम्हीच निर्णय घ्यायचा असतो.
5. **उपकरणे:** डेमोमध्ये फक्त **सिम्युलेटर** आहे. कोणतेही खरे उपकरण प्रमाणित नाही. प्रत्येक रीडिंग डॉक्टर/नर्सने स्वीकारल्याशिवाय
   नोंदीत जात नाही.
6. **काढून टाकणे:** आधी Sync करा, मग आयकॉनवर दाबून ठेवा → **Uninstall**. फोनवरील सर्व स्थानिक डेटा जातो. सर्व्हरवरील
   डेटा सुरक्षित राहतो.
