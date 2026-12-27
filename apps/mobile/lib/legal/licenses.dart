// Open-source licence notices (M8.1 L2).
//
// Flutter's build collects every Dart package's LICENSE into NOTICES, which
// showLicensePage lists. Two components shipped in the APK are NOT in that
// file and are registered here:
// * Google ML Kit barcode scanning — native Android library pulled in by
//   mobile_scanner; proprietary, free, governed by the ML Kit terms;
// * the Material Icons font bundled by `uses-material-design: true`, which
//   Flutter distributes under CC BY 4.0 (attribution required);
// * Noto Sans Devanagari (PDF printing), SIL OFL 1.1 — the full licence
//   text ships next to the font (assets/fonts/OFL.txt) and, identical (a
//   test compares them), as [notoDevanagariOfl] for this screen.
// See LICENSES.md for the full bill of materials.
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';

const String appDisplayName = 'Aditya BioNova Smart HMS';

const String mlKitNotice =
    'This app uses Google ML Kit barcode scanning '
    '(com.google.mlkit:barcode-scanning 17.3.0, through the mobile_scanner '
    'plugin) to read QR codes and medicine barcodes. Scanning runs on the '
    'device; no image is sent to Google by this app.\n\n'
    'ML Kit is provided by Google LLC under the ML Kit Terms of Service '
    '(https://developers.google.com/ml-kit/terms) and the Google APIs Terms '
    'of Service (https://developers.google.com/terms). It is not open-source '
    'software.';

const String materialIconsNotice =
    'Material Icons font (MaterialIcons-Regular.otf) © Google LLC.\n\n'
    'Licensed under the Creative Commons Attribution 4.0 International '
    'License (CC BY 4.0): https://creativecommons.org/licenses/by/4.0/\n\n'
    'Distributed unmodified with the Flutter SDK.';

/// Native Android libraries linked by flutter_reactive_ble (M8.2). Flutter's
/// NOTICES lists only Dart packages, so these are registered here.
const List<(String, String)> nativeBleLibraries = [
  ('RxAndroidBle 1.16.0 (com.polidea.rxandroidble2)', 'Apache License 2.0'),
  ('RxJava 2 / RxKotlin 2.4.0 / RxAndroid 2.1.1 (io.reactivex.rxjava2)',
      'Apache License 2.0'),
  ('Protocol Buffers Java Lite 3.25.3 (com.google.protobuf)',
      'BSD 3-Clause License, Copyright 2008 Google Inc.'),
  ('Kotlin standard library (org.jetbrains.kotlin)', 'Apache License 2.0'),
  // linked by the workmanager plugin (background sync)
  ('AndroidX WorkManager 2.11.2 (androidx.work)', 'Apache License 2.0'),
];

const String apache2Notice =
    'Licensed under the Apache License, Version 2.0 (the "License"); you may '
    'not use this file except in compliance with the License. You may obtain '
    'a copy of the License at https://www.apache.org/licenses/LICENSE-2.0\n\n'
    'Unless required by applicable law or agreed to in writing, software '
    'distributed under the License is distributed on an "AS IS" BASIS, '
    'WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.';

/// SIL Open Font License 1.1 of the bundled Noto Sans Devanagari, verbatim
/// from assets/fonts/OFL.txt.
const String notoDevanagariOfl = r'''
Copyright 2022 The Noto Project Authors (https://github.com/notofonts/devanagari)

This Font Software is licensed under the SIL Open Font License, Version 1.1.
This license is copied below, and is also available with a FAQ at:
https://scripts.sil.org/OFL


-----------------------------------------------------------
SIL OPEN FONT LICENSE Version 1.1 - 26 February 2007
-----------------------------------------------------------

PREAMBLE
The goals of the Open Font License (OFL) are to stimulate worldwide
development of collaborative font projects, to support the font creation
efforts of academic and linguistic communities, and to provide a free and
open framework in which fonts may be shared and improved in partnership
with others.

The OFL allows the licensed fonts to be used, studied, modified and
redistributed freely as long as they are not sold by themselves. The
fonts, including any derivative works, can be bundled, embedded, 
redistributed and/or sold with any software provided that any reserved
names are not used by derivative works. The fonts and derivatives,
however, cannot be released under any other type of license. The
requirement for fonts to remain under this license does not apply
to any document created using the fonts or their derivatives.

DEFINITIONS
"Font Software" refers to the set of files released by the Copyright
Holder(s) under this license and clearly marked as such. This may
include source files, build scripts and documentation.

"Reserved Font Name" refers to any names specified as such after the
copyright statement(s).

"Original Version" refers to the collection of Font Software components as
distributed by the Copyright Holder(s).

"Modified Version" refers to any derivative made by adding to, deleting,
or substituting -- in part or in whole -- any of the components of the
Original Version, by changing formats or by porting the Font Software to a
new environment.

"Author" refers to any designer, engineer, programmer, technical
writer or other person who contributed to the Font Software.

PERMISSION & CONDITIONS
Permission is hereby granted, free of charge, to any person obtaining
a copy of the Font Software, to use, study, copy, merge, embed, modify,
redistribute, and sell modified and unmodified copies of the Font
Software, subject to the following conditions:

1) Neither the Font Software nor any of its individual components,
in Original or Modified Versions, may be sold by itself.

2) Original or Modified Versions of the Font Software may be bundled,
redistributed and/or sold with any software, provided that each copy
contains the above copyright notice and this license. These can be
included either as stand-alone text files, human-readable headers or
in the appropriate machine-readable metadata fields within text or
binary files as long as those fields can be easily viewed by the user.

3) No Modified Version of the Font Software may use the Reserved Font
Name(s) unless explicit written permission is granted by the corresponding
Copyright Holder. This restriction only applies to the primary font name as
presented to the users.

4) The name(s) of the Copyright Holder(s) or the Author(s) of the Font
Software shall not be used to promote, endorse or advertise any
Modified Version, except to acknowledge the contribution(s) of the
Copyright Holder(s) and the Author(s) or with their explicit written
permission.

5) The Font Software, modified or unmodified, in part or in whole,
must be distributed entirely under this license, and must not be
distributed under any other license. The requirement for fonts to
remain under this license does not apply to any document created
using the Font Software.

TERMINATION
This license becomes null and void if any of the above conditions are
not met.

DISCLAIMER
THE FONT SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO ANY WARRANTIES OF
MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT
OF COPYRIGHT, PATENT, TRADEMARK, OR OTHER RIGHT. IN NO EVENT SHALL THE
COPYRIGHT HOLDER BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY,
INCLUDING ANY GENERAL, SPECIAL, INDIRECT, INCIDENTAL, OR CONSEQUENTIAL
DAMAGES, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING
FROM, OUT OF THE USE OR INABILITY TO USE THE FONT SOFTWARE OR FROM
OTHER DEALINGS IN THE FONT SOFTWARE.
''';

bool _registered = false;

/// Adds the notices Flutter does not collect itself. Idempotent.
void registerAdditionalLicenses() {
  if (_registered) return;
  _registered = true;
  LicenseRegistry.addLicense(() async* {
    yield const LicenseEntryWithLineBreaks(
        <String>['Google ML Kit (barcode scanning)'], mlKitNotice);
    yield const LicenseEntryWithLineBreaks(
        <String>['Material Icons font'], materialIconsNotice);
    for (final (name, licence) in nativeBleLibraries) {
      yield LicenseEntryWithLineBreaks(<String>[name],
          licence.startsWith('Apache') ? '$licence\n\n$apache2Notice' : licence);
    }
    yield const LicenseEntryWithLineBreaks(
        <String>['Noto Sans Devanagari (font, PDF printing)'],
        notoDevanagariOfl);
  });
}

void openLicences(BuildContext context, {String? version}) {
  registerAdditionalLicenses();
  showLicensePage(
    context: context,
    applicationName: appDisplayName,
    applicationVersion: version,
    applicationLegalese: '© Aditya BioNova. Proprietary software.\n'
        'The open-source and third-party components listed here remain '
        'under their own licences.',
  );
}
