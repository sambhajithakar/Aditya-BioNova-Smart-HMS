/// Devanagari for printed PDFs (Marathi / Hindi patient names, clinic
/// names, diagnoses, advice).
///
/// The base font stays the built-in PDF Helvetica (Latin-1); Noto Sans
/// Devanagari (SIL OFL 1.1, bundled under `assets/fonts/`) is a FALLBACK
/// font, so only the Devanagari characters use it and the `pdf` package
/// embeds just the glyphs a document uses.
///
/// Limitation: the `pdf` package draws glyphs from the font's character
/// map only — it has no OpenType shaping (GSUB / GPOS). Every Devanagari
/// letter, vowel sign and mark is drawn, but conjuncts appear in their
/// explicit halant form (क्ष as क् + ष, र्क without the reph) and marks
/// are not repositioned. The one reordering that changes how a word reads,
/// the short-i sign (ि), is done here: it is moved in front of its
/// consonant cluster ([devanagariVisualOrder]).
library;

import 'package:flutter/services.dart' show rootBundle;
import 'package:pdf/widgets.dart' as pw;

const String kDevanagariRegularAsset =
    'assets/fonts/NotoSansDevanagari-Regular.ttf';
const String kDevanagariBoldAsset = 'assets/fonts/NotoSansDevanagari-Bold.ttf';
const String kDevanagariLicenceAsset = 'assets/fonts/OFL.txt';

class PdfFonts {
  PdfFonts({required this.regular, required this.bold});

  final pw.Font regular;
  final pw.Font bold;

  static Future<PdfFonts?>? _cached;

  /// The bundled fonts, loaded once. Null when the assets cannot be read
  /// (the documents then fall back to Latin-1 with '?', as before).
  static Future<PdfFonts?> load() => _cached ??= _load();

  static Future<PdfFonts?> _load() async {
    try {
      final r = await rootBundle.load(kDevanagariRegularAsset);
      final b = await rootBundle.load(kDevanagariBoldAsset);
      return PdfFonts(regular: pw.Font.ttf(r), bold: pw.Font.ttf(b));
    } catch (_) {
      _cached = null; // try again next time
      return null;
    }
  }

  /// Page theme: Helvetica, Devanagari as fallback.
  pw.ThemeData theme() => pw.ThemeData.withFont(
    base: pw.Font.helvetica(),
    bold: pw.Font.helveticaBold(),
    fontFallback: [regular],
  );

  /// A bold style whose Devanagari is bold too (a fallback list is per
  /// style; merged styles put this one first).
  pw.TextStyle boldStyle(pw.TextStyle style) =>
      style.copyWith(fontWeight: pw.FontWeight.bold, fontFallback: [bold]);
}

bool _isConsonant(int r) =>
    (r >= 0x915 && r <= 0x939) ||
    (r >= 0x958 && r <= 0x95f) ||
    (r >= 0x978 && r <= 0x97f);

const int _nukta = 0x93c;
const int _virama = 0x94d;
const int _iSign = 0x93f;

/// Moves each short-i vowel sign (U+093F) in front of the consonant
/// cluster it follows (कि → िक, स्थि → िस्थ), the order in which a renderer
/// without OpenType shaping must draw it. Everything else is unchanged.
String devanagariVisualOrder(String text) {
  if (!text.runes.contains(_iSign)) return text;
  final runes = text.runes.toList();
  for (var i = 0; i < runes.length; i++) {
    if (runes[i] != _iSign) continue;
    var j = i - 1;
    if (j >= 0 && runes[j] == _nukta) j--;
    if (j < 0 || !_isConsonant(runes[j])) continue;
    // extend back over "consonant (nukta) virama" pairs of the cluster
    while (true) {
      final v = j - 1;
      if (v < 0 || runes[v] != _virama) break;
      var c = v - 1;
      if (c >= 0 && runes[c] == _nukta) c--;
      if (c < 0 || !_isConsonant(runes[c])) break;
      j = c;
    }
    runes.removeAt(i);
    runes.insert(j, _iSign);
  }
  return String.fromCharCodes(runes);
}
