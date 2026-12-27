/// IPD (in-patient) billing (`/ipd/*`, M9.2) for the mobile app.
///
/// Online only. The running bill — bed-days, lines, GST, advance and
/// balance — is computed by the server on every read; the phone only
/// displays it. Charges and advances carry an `Idempotency-Key`.
/// Settlement (final invoice) stays on the web billing desk.
library;

import 'client.dart';
import 'transport.dart';

/// Worklist filters the server accepts.
const List<String> kIpdWorklistFilters = ['admitted', 'to_settle', 'settled'];

/// Advance payment methods the server accepts.
const List<String> kIpdDepositMethods = ['cash', 'upi', 'card'];

extension IpdBillingApi on HmsClient {
  /// `GET /ipd/billing/admissions?status=`.
  Future<List<Map<String, dynamic>>> ipdWorklist(
    String status, {
    int limit = 50,
  }) async {
    final json = await request(
      'GET',
      '/ipd/billing/admissions?status=$status&limit=$limit',
    );
    if (json is! List) {
      throw ApiException(200, 'Unexpected response shape for worklist');
    }
    return json.whereType<Map<String, dynamic>>().toList();
  }

  /// `GET /ipd/admissions/{id}/bill` — the running bill.
  Future<Map<String, dynamic>> ipdBill(String admissionId) =>
      requestMap('GET', '/ipd/admissions/$admissionId/bill');

  /// `GET /ipd/tariff` — active tariff items.
  Future<List<Map<String, dynamic>>> ipdTariff() async {
    final json = await request('GET', '/ipd/tariff');
    if (json is! List) {
      throw ApiException(200, 'Unexpected response shape for /ipd/tariff');
    }
    return json.whereType<Map<String, dynamic>>().toList();
  }

  /// `POST /ipd/admissions/{id}/charges` from a tariff item.
  Future<Object?> postIpdCharge({
    required String admissionId,
    required String tariffItemId,
    required num quantity,
    String note = '',
    required String idempotencyKey,
  }) => request(
    'POST',
    '/ipd/admissions/$admissionId/charges',
    body: {
      'tariff_item_id': tariffItemId,
      'quantity': quantity,
      if (note.isNotEmpty) 'note': note,
    },
    extraHeaders: {'Idempotency-Key': idempotencyKey},
  );

  /// `POST /ipd/charges/{id}/void` — a reason (3+ characters) is required.
  Future<Object?> voidIpdCharge(String chargeId, String reason) =>
      request('POST', '/ipd/charges/$chargeId/void', body: {'reason': reason});

  /// `POST /ipd/admissions/{id}/deposits` — an advance.
  Future<Map<String, dynamic>> takeIpdDeposit({
    required String admissionId,
    required double amount,
    required String method,
    String reference = '',
    required String idempotencyKey,
  }) async {
    final json = await request(
      'POST',
      '/ipd/admissions/$admissionId/deposits',
      body: {'amount': amount, 'method': method, 'reference': reference},
      extraHeaders: {'Idempotency-Key': idempotencyKey},
    );
    return json is Map<String, dynamic> ? json : const {};
  }
}
