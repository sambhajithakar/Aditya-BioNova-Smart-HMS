/// Nursing chart (`/ipd/...`, M9.5) for the mobile app: the medication
/// administration record (MAR) and intake / output with the daily balance.
///
/// Online only. Orders are written by doctors (web); the phone records
/// what happened to each dose. A dose record carries an `Idempotency-Key`
/// so a retry after a dropped connection replays the first record instead
/// of charting a second dose. Daily totals and balance are the server's.
library;

import 'client.dart';
import 'transport.dart';

/// Dose outcomes the server accepts.
const List<String> kMarOutcomes = ['given', 'held', 'refused', 'missed'];

/// Minimum reason length when a dose is not given (`MarAdministerIn`).
const int kMarReasonMin = 3;

/// Intake / output routes the server accepts (`IO_INTAKE` / `IO_OUTPUT`).
const Map<String, List<String>> kIoRoutes = {
  'intake': ['oral', 'iv', 'ng', 'blood', 'other'],
  'output': ['urine', 'drain', 'vomit', 'stool', 'ng_aspirate', 'other'],
};

/// Volume bounds the server accepts (ml).
const int kIoVolumeMin = 1;
const int kIoVolumeMax = 10000;

extension NursingApi on HmsClient {
  /// `GET /ipd/admissions?status=` — the ward list (needs `bed.read`).
  Future<List<Map<String, dynamic>>> ipdAdmissions({
    String status = 'admitted',
    int limit = 50,
  }) async {
    final page = await requestMap(
      'GET',
      '/ipd/admissions?status=$status&limit=$limit',
    );
    final items = page['items'];
    return items is List
        ? items.whereType<Map<String, dynamic>>().toList()
        : const [];
  }

  /// `GET /ipd/admissions/{id}/mar` — orders with their administrations.
  Future<List<Map<String, dynamic>>> marOrders(String admissionId) async =>
      _list(
        await request('GET', '/ipd/admissions/$admissionId/mar'),
        '/ipd/admissions/mar',
      );

  /// `POST /ipd/mar/{id}/administer` — returns the updated order.
  Future<Map<String, dynamic>> administerDose({
    required String orderId,
    required String outcome,
    String doseGiven = '',
    String note = '',
    required String idempotencyKey,
  }) async {
    final json = await request(
      'POST',
      '/ipd/mar/$orderId/administer',
      body: {'status': outcome, 'dose_given': doseGiven, 'note': note},
      extraHeaders: {'Idempotency-Key': idempotencyKey},
    );
    if (json is! Map<String, dynamic>) {
      throw ApiException(200, 'Unexpected response shape for administer');
    }
    return json;
  }

  /// `GET /ipd/admissions/{id}/io` — one entry per day, newest first.
  Future<List<Map<String, dynamic>>> ioDays(String admissionId) async => _list(
    await request('GET', '/ipd/admissions/$admissionId/io'),
    '/ipd/admissions/io',
  );

  /// `POST /ipd/admissions/{id}/io`.
  Future<Object?> addIo({
    required String admissionId,
    required String kind,
    required String route,
    required int volumeMl,
    String note = '',
  }) => request(
    'POST',
    '/ipd/admissions/$admissionId/io',
    body: {'kind': kind, 'route': route, 'volume_ml': volumeMl, 'note': note},
  );
}

List<Map<String, dynamic>> _list(Object? json, String path) {
  if (json is! List) {
    throw ApiException(200, 'Unexpected response shape for $path');
  }
  return json.whereType<Map<String, dynamic>>().toList();
}
