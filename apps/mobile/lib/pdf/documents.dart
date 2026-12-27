/// PDF documents the app can print or share (package `pdf`, Apache-2.0).
///
/// * [buildRxDraftPdf] — a PREVIEW of a prescription draft written on the
///   device, watermarked on every page "DRAFT - not valid until signed
///   online" plus a banner. It is never a valid prescription.
/// * [buildSignedRxPdf] — a signed prescription, built ONLY from the
///   server's `GET /prescriptions/{id}` answer, and only when the server
///   says `status == "signed"` with a `signed_at` — never from local data.
/// * [buildReceiptPdf] — a bill/receipt built ONLY from the server's
///   `GET /billing/invoices/{id}` answer (server-computed totals and
///   payments; the device never invents an amount).
///
/// Fonts: the built-in PDF Helvetica for Latin-1, with the bundled Noto
/// Sans Devanagari as fallback so Marathi / Hindi text (a patient or clinic
/// name, a diagnosis typed in Devanagari) is printed, not replaced; see
/// `pdf_fonts.dart` for what the `pdf` package cannot shape. Text in any
/// other script is still replaced by `?` ([pdfSafe]).
library;

import 'dart:typed_data';

import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;

import 'pdf_fonts.dart';

/// The watermark every draft page carries (also asserted by tests). A
/// plain hyphen: the built-in PDF font is Latin-1 only.
const String kDraftWatermark = 'DRAFT - not valid until signed online';

class RxSignatureMissing implements Exception {
  const RxSignatureMissing();

  @override
  String toString() =>
      'The server has not signed this prescription — it cannot be printed '
      'as a signed prescription.';
}

/// Keep characters the built-in Helvetica can encode (Latin-1) and, with
/// [devanagari] (the Devanagari fallback font is loaded), the Devanagari
/// block in drawing order ([devanagariVisualOrder]); common typographic
/// punctuation is mapped to ASCII, anything else becomes '?'.
/// (The `pdf` package silently DROPS a whole text run it cannot encode.)
String pdfSafe(Object? value, {bool devanagari = false}) {
  final s = '${value ?? ''}';
  final out = StringBuffer();
  for (final r in s.runes) {
    final mapped = switch (r) {
      0x2013 || 0x2014 => '-',
      0x2018 || 0x2019 => "'",
      0x201c || 0x201d => '"',
      0x2022 => '*',
      0x20b9 => 'Rs.',
      _ => null,
    };
    if (mapped != null) {
      out.write(mapped);
    } else if ((r >= 0x20 && r <= 0x7e) || (r >= 0xa0 && r <= 0xff) || r == 0x0a) {
      out.writeCharCode(r);
    } else if (devanagari &&
        ((r >= 0x900 && r <= 0x97f) || r == 0x200c || r == 0x200d)) {
      out.writeCharCode(r);
    } else {
      out.write('?');
    }
  }
  return devanagari ? devanagariVisualOrder(out.toString()) : out.toString();
}

/// Fonts of one document: Devanagari-aware text and bold styles.
class _Style {
  _Style(this.fonts);

  final PdfFonts? fonts;

  String safe(Object? value) => pdfSafe(value, devanagari: fonts != null);

  pw.TextStyle bold(pw.TextStyle style) =>
      fonts?.boldStyle(style) ??
      style.copyWith(fontWeight: pw.FontWeight.bold);

  pw.ThemeData? get theme => fonts?.theme();
}

String _money(Object? v) {
  final n = v is num ? v : num.tryParse('$v') ?? 0;
  return 'Rs. ${n.toStringAsFixed(2)}';
}

pw.Widget _header(_Style st, String clinic, String title) => pw.Column(
      crossAxisAlignment: pw.CrossAxisAlignment.start,
      children: [
        pw.Text(st.safe(clinic),
            style: st.bold(const pw.TextStyle(fontSize: 16))),
        pw.SizedBox(height: 2),
        pw.Text(st.safe(title), style: const pw.TextStyle(fontSize: 12)),
        pw.Divider(),
      ],
    );

/// Prescription DRAFT preview from the device's draft (see library doc).
Future<Uint8List> buildRxDraftPdf({
  required Map<String, dynamic> draft,
  required String clinicName,
  String prescriber = '',
  bool compress = true,
  bool devanagari = true,
}) async {
  final st = _Style(devanagari ? await PdfFonts.load() : null);
  final doc = pw.Document(
    compress: compress,
    title: 'Prescription draft',
    creator: 'Aditya BioNova Smart HMS',
  );
  final items = (draft['items'] as List<dynamic>? ?? const [])
      .whereType<Map<dynamic, dynamic>>()
      .toList();
  doc.addPage(
    pw.MultiPage(
      pageTheme: pw.PageTheme(
        theme: st.theme,
        pageFormat: PdfPageFormat.a5,
        margin: const pw.EdgeInsets.all(24),
        buildBackground: (ctx) => pw.FullPage(
          ignoreMargins: true,
          child: pw.Center(
            child: pw.Transform.rotate(
              angle: 0.6,
              child: pw.Text(
                kDraftWatermark,
                style: st.bold(pw.TextStyle(
                    fontSize: 22, color: PdfColor.fromInt(0x33B3261E))),
              ),
            ),
          ),
        ),
      ),
      header: (ctx) => pw.Container(
        padding: const pw.EdgeInsets.all(4),
        color: PdfColor.fromInt(0xFFFDE7E9),
        child: pw.Text(kDraftWatermark,
            style: st.bold(pw.TextStyle(
                fontSize: 10, color: PdfColor.fromInt(0xFFB3261E)))),
      ),
      build: (ctx) => [
        _header(st, clinicName, 'Prescription (draft preview)'),
        pw.Text('Patient: ${st.safe(draft['patientLabel'])}'),
        if ('${draft['diagnosis'] ?? ''}'.isNotEmpty)
          pw.Text('Diagnosis: ${st.safe(draft['diagnosis'])}'),
        if (prescriber.isNotEmpty) pw.Text('Prescriber: ${st.safe(prescriber)}'),
        pw.SizedBox(height: 8),
        pw.TableHelper.fromTextArray(
          headers: const ['Medicine', 'Dose', 'Frequency', 'Days', 'Qty'],
          data: [
            for (final it in items)
              [
                st.safe(it['drug_name'] ?? it['drug_id']),
                st.safe(it['dose']),
                st.safe(it['frequency']),
                st.safe(it['duration_days']),
                st.safe(it['dispense_quantity'] ?? ''),
              ],
          ],
          cellStyle: const pw.TextStyle(fontSize: 9),
          headerStyle: st.bold(const pw.TextStyle(fontSize: 9)),
        ),
        pw.SizedBox(height: 12),
        pw.Text(
          'This preview was generated on a device and has NOT been checked '
          'or signed by the server. Dispensing is not permitted against it.',
          style: const pw.TextStyle(fontSize: 8),
        ),
      ],
    ),
  );
  return doc.save();
}

/// Signed prescription from the SERVER answer only.
Future<Uint8List> buildSignedRxPdf({
  required Map<String, dynamic> serverRx,
  required String clinicName,
  bool compress = true,
  bool devanagari = true,
}) async {
  if (serverRx['status'] != 'signed' || serverRx['signed_at'] == null) {
    throw const RxSignatureMissing();
  }
  final st = _Style(devanagari ? await PdfFonts.load() : null);
  final doc = pw.Document(compress: compress, title: 'Prescription');
  final items = (serverRx['items'] as List<dynamic>? ?? const [])
      .whereType<Map<dynamic, dynamic>>()
      .toList();
  final prescriber = serverRx['prescriber'];
  doc.addPage(
    pw.MultiPage(
      theme: st.theme,
      pageFormat: PdfPageFormat.a5,
      margin: const pw.EdgeInsets.all(24),
      build: (ctx) => [
        _header(st, clinicName, 'Prescription'),
        pw.Text('Prescription id: ${st.safe(serverRx['id'])}  '
            'version ${st.safe(serverRx['version'])}'),
        pw.Text('Signed at (server): ${st.safe(serverRx['signed_at'])}'),
        if (prescriber is Map)
          pw.Text('Prescriber: ${st.safe(prescriber['full_name'])} '
              '${st.safe(prescriber['registration_number'] ?? '')}'),
        if ('${serverRx['diagnosis_text'] ?? ''}'.isNotEmpty)
          pw.Text('Diagnosis: ${st.safe(serverRx['diagnosis_text'])}'),
        pw.SizedBox(height: 8),
        pw.TableHelper.fromTextArray(
          headers: const ['Medicine', 'Dose', 'Route', 'Frequency', 'Days'],
          data: [
            for (final it in items)
              [
                st.safe(it['drug_name'] ?? it['generic_name'] ?? it['drug_id']),
                st.safe(it['dose']),
                st.safe(it['route']),
                st.safe(it['frequency']),
                st.safe(it['duration_days']),
              ],
          ],
          cellStyle: const pw.TextStyle(fontSize: 9),
          headerStyle: st.bold(const pw.TextStyle(fontSize: 9)),
        ),
        if ('${serverRx['advice'] ?? ''}'.isNotEmpty) ...[
          pw.SizedBox(height: 8),
          pw.Text('Advice: ${st.safe(serverRx['advice'])}'),
        ],
        if ('${serverRx['follow_up'] ?? ''}'.isNotEmpty)
          pw.Text('Follow-up: ${st.safe(serverRx['follow_up'])}'),
      ],
    ),
  );
  return doc.save();
}

/// Bill / receipt from the SERVER invoice detail only.
Future<Uint8List> buildReceiptPdf({
  required Map<String, dynamic> serverInvoice,
  required String clinicName,
  bool compress = true,
  bool devanagari = true,
}) async {
  if (serverInvoice['invoice_number'] == null) {
    throw ArgumentError('Not a server invoice (no invoice_number).');
  }
  final st = _Style(devanagari ? await PdfFonts.load() : null);
  final doc = pw.Document(compress: compress, title: 'Receipt');
  final items = (serverInvoice['items'] as List<dynamic>? ?? const [])
      .whereType<Map<dynamic, dynamic>>()
      .toList();
  final payments = (serverInvoice['payments'] as List<dynamic>? ?? const [])
      .whereType<Map<dynamic, dynamic>>()
      .toList();
  doc.addPage(
    pw.MultiPage(
      theme: st.theme,
      pageFormat: PdfPageFormat.a5,
      margin: const pw.EdgeInsets.all(24),
      build: (ctx) => [
        _header(st, clinicName,
            'Invoice ${st.safe(serverInvoice['invoice_number'])} - '
            '${st.safe(serverInvoice['status'])}'),
        pw.TableHelper.fromTextArray(
          headers: const ['Item', 'Qty', 'Unit price', 'Amount'],
          data: [
            for (final it in items)
              [
                st.safe(it['description']),
                st.safe(it['quantity']),
                _money(it['unit_price']),
                _money(it['line_total'] ?? it['amount'] ??
                    ((it['quantity'] as num? ?? 0) *
                        (it['unit_price'] as num? ?? 0))),
              ],
          ],
          cellStyle: const pw.TextStyle(fontSize: 9),
          headerStyle: st.bold(const pw.TextStyle(fontSize: 9)),
        ),
        pw.SizedBox(height: 8),
        pw.Text('Subtotal: ${_money(serverInvoice['subtotal'])}'),
        pw.Text('Discount: ${_money(serverInvoice['discount'])}'),
        pw.Text('Tax: ${_money(serverInvoice['tax_total'])}'),
        pw.Text('Total: ${_money(serverInvoice['total'])}',
            style: st.bold(const pw.TextStyle())),
        pw.Text('Paid: ${_money(serverInvoice['amount_paid'])}'),
        if (payments.isNotEmpty) ...[
          pw.SizedBox(height: 8),
          pw.Text('Payments (server records):'),
          for (final p in payments)
            pw.Text('  ${st.safe(p['method'])} ${_money(p['amount'])} '
                '${st.safe(p['status'] ?? '')} ${st.safe(p['created_at'] ?? '')}'),
        ],
        pw.SizedBox(height: 12),
        pw.Text('Amounts as computed and recorded by the server.',
            style: const pw.TextStyle(fontSize: 8)),
      ],
    ),
  );
  return doc.save();
}
