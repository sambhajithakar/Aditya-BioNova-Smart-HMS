// Marathi / Hindi text in printed PDFs: the bundled Noto Sans Devanagari
// (SIL OFL 1.1) is embedded as a fallback font. SYNTHETIC data only.
import 'dart:convert';
import 'dart:io';

import 'package:aditya_bionova_mobile/pdf/documents.dart';
import 'package:aditya_bionova_mobile/pdf/pdf_fonts.dart';
import 'package:flutter_test/flutter_test.dart';

String _text(List<int> bytes) => latin1.decode(bytes, allowInvalid: true);

Map<String, dynamic> _invoice() => {
  'invoice_number': 'INV-0001',
  'status': 'paid',
  'subtotal': 200,
  'discount': 0,
  'tax_total': 0,
  'total': 200,
  'amount_paid': 200,
  'items': [
    {'description': 'तपासणी शुल्क', 'quantity': 1, 'unit_price': 200},
  ],
  'payments': <Map<String, dynamic>>[],
};

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('font assets and their licence are bundled', () {
    for (final f in [kDevanagariRegularAsset, kDevanagariBoldAsset]) {
      final bytes = File(f).readAsBytesSync();
      // TrueType outlines (glyf), which the `pdf` package can embed
      expect(bytes.sublist(0, 4), [0, 1, 0, 0], reason: f);
    }
    final ofl = File(kDevanagariLicenceAsset).readAsStringSync();
    expect(ofl, contains('SIL OPEN FONT LICENSE Version 1.1'));
    expect(ofl, contains('Noto Project Authors'));
    final pubspec = File('pubspec.yaml').readAsStringSync();
    for (final f in [
      kDevanagariRegularAsset,
      kDevanagariBoldAsset,
      kDevanagariLicenceAsset,
    ]) {
      expect(pubspec, contains('- $f'));
    }
  });

  test('fonts load from the bundle', () async {
    expect(await PdfFonts.load(), isNotNull);
  });

  test('pdfSafe keeps Devanagari when the font is there, else ?', () {
    expect(pdfSafe('आदित्य Clinic'), '?????? Clinic');
    expect(pdfSafe('राम Clinic', devanagari: true), 'राम Clinic');
    // in drawing order
    expect(pdfSafe('आदित्य', devanagari: true), 'आिदत्य');
    expect(pdfSafe('ரமேஷ் राम', devanagari: true), '????? राम');
    expect(pdfSafe('Rs \u20b9 – ok', devanagari: true), 'Rs Rs. - ok');
  });

  test('short-i sign is moved in front of its consonant cluster', () {
    expect(devanagariVisualOrder('कि'), 'िक');
    expect(devanagariVisualOrder('दिन'), 'िदन');
    expect(devanagariVisualOrder('स्थिती'), 'िस्थती');
    expect(devanagariVisualOrder('प्रिया'), 'िप्रया');
    expect(devanagariVisualOrder('ज़िला'), 'िज़ला', reason: 'nukta');
    expect(devanagariVisualOrder('आदित्य'), 'आिदत्य');
    expect(devanagariVisualOrder('राम'), 'राम');
    expect(devanagariVisualOrder('ि'), 'ि', reason: 'no consonant: kept');
    expect(devanagariVisualOrder('Ramesh'), 'Ramesh');
  });

  test(
    'receipt with a Marathi clinic name embeds the Devanagari font',
    () async {
      final bytes = await buildReceiptPdf(
        serverInvoice: _invoice(),
        clinicName: 'आदित्य बायोनोव्हा रुग्णालय',
        compress: false,
      );
      final s = _text(bytes);
      expect(s, contains('INV-0001'));
      expect(
        s,
        contains('NotoSansDevanagari-Bold'),
        reason: 'clinic name is bold',
      );
      expect(
        s,
        contains('NotoSansDevanagari-Regular'),
        reason: 'item description',
      );
      expect(s, contains('/FontFile2'), reason: 'TrueType embedded');
      expect(s, isNot(contains('(??????')));
    },
  );

  test('Latin-only documents do not embed the font', () async {
    final bytes = await buildSignedRxPdf(
      serverRx: {
        'id': 'srv-rx',
        'status': 'signed',
        'signed_at': '2026-10-20T10:00:00Z',
        'version': 1,
        'diagnosis_text': 'Fever',
        'items': [
          {
            'drug_name': 'Paracetamol',
            'dose': '500 mg',
            'route': 'oral',
            'frequency': 'TDS',
            'duration_days': 3,
          },
        ],
      },
      clinicName: 'Demo Clinic',
      compress: false,
    );
    expect(_text(bytes), contains('Paracetamol'));
    expect(_text(bytes), isNot(contains('NotoSansDevanagari')));
  });

  test('Hindi diagnosis on a draft preview keeps the watermark', () async {
    final bytes = await buildRxDraftPdf(
      draft: {
        'patientLabel': 'P0001 रमेश जाधव',
        'diagnosis': 'बुखार',
        'items': <Map<String, dynamic>>[],
      },
      clinicName: 'Demo Clinic',
      compress: false,
    );
    final s = _text(bytes);
    for (final word in kDraftWatermark.split(' ')) {
      expect(s, contains('($word)'), reason: word);
    }
    expect(s, contains('NotoSansDevanagari-Regular'));
  });
}
