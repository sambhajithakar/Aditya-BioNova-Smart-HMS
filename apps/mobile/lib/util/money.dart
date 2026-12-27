/// Rupee amounts as the server sent them, with Indian digit grouping
/// (`₹1,20,000.00`). Display only: the app never derives a final total or
/// a tax figure from these — invoices, GST and balances are the server's.
library;

import 'package:intl/intl.dart';

final NumberFormat _inr = NumberFormat.currency(
  locale: 'en_IN',
  symbol: '₹',
  decimalDigits: 2,
);

/// `₹1,200.00` for 1200; a missing / non-numeric value shows as `₹0.00`.
String rupees(Object? value) {
  final n = value is num ? value : num.tryParse('${value ?? ''}') ?? 0;
  return _inr.format(n);
}

/// A JSON number as a double (null / strings tolerated).
double asAmount(Object? value) =>
    value is num ? value.toDouble() : double.tryParse('${value ?? ''}') ?? 0;
