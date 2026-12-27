/// Emergency department (`/er/*`, M9.4) for the mobile app.
///
/// Online only. The board order (most urgent first) is the server's; the
/// phone never re-sorts it. Triage levels are chosen by staff — the app
/// never proposes one. Registering an arrival carries an
/// `Idempotency-Key`, so a retry after a dropped connection can never
/// create a second visit.
library;

import 'client.dart';
import 'transport.dart';

/// Arrival modes the server accepts (`ER_ARRIVAL`).
const List<String> kErArrivalModes = [
  'walk_in',
  'ambulance',
  'referred',
  'police',
  'other',
];

/// Triage levels (1 = most urgent).
const List<int> kErTriageLevels = [1, 2, 3, 4, 5];

/// Optional triage vitals with the ranges the server validates
/// (`schemas_hospital.Vitals`); `temp_c` is the only decimal.
const Map<String, (num, num)> kErVitalRanges = {
  'bp_systolic': (30, 300),
  'bp_diastolic': (10, 200),
  'pulse': (10, 300),
  'spo2': (30, 100),
  'temp_c': (25, 45),
  'resp_rate': (2, 80),
  'gcs': (3, 15),
  'pain': (0, 10),
  'glucose_mg_dl': (10, 1500),
};

extension EmergencyApi on HmsClient {
  /// `GET /er/board` — open visits in the server's urgency order.
  Future<List<Map<String, dynamic>>> erBoard({String? branchId}) async {
    final json = await request(
      'GET',
      branchId == null ? '/er/board' : '/er/board?branch_id=$branchId',
    );
    if (json is! List) {
      throw ApiException(200, 'Unexpected response shape for /er/board');
    }
    return json.whereType<Map<String, dynamic>>().toList();
  }

  /// `GET /er/visits/{id}` — the visit with its event timeline.
  Future<Map<String, dynamic>> erVisit(String visitId) =>
      requestMap('GET', '/er/visits/$visitId');

  /// `POST /er/visits` — register an arrival (identified or not).
  Future<Map<String, dynamic>> registerErVisit({
    required String branchId,
    String? patientId,
    String unidentifiedLabel = '',
    required String arrivalMode,
    required String chiefComplaint,
    required String idempotencyKey,
  }) => _map(
    request(
      'POST',
      '/er/visits',
      body: {
        'branch_id': branchId,
        'patient_id': ?patientId,
        if (patientId == null) 'unidentified_label': unidentifiedLabel,
        'arrival_mode': arrivalMode,
        'chief_complaint': chiefComplaint,
      },
      extraHeaders: {'Idempotency-Key': idempotencyKey},
    ),
    '/er/visits',
  );

  /// `POST /er/visits/{id}/triage` — the level the staff member chose.
  Future<Map<String, dynamic>> triageErVisit(
    String visitId, {
    required int level,
    Map<String, num> vitals = const {},
    String note = '',
  }) => _map(
    request(
      'POST',
      '/er/visits/$visitId/triage',
      body: {'level': level, 'vitals': vitals, 'note': note},
    ),
    '/er/visits/triage',
  );

  /// `POST /er/visits/{id}/notes`.
  Future<Map<String, dynamic>> addErNote(String visitId, String text) => _map(
    request('POST', '/er/visits/$visitId/notes', body: {'text': text}),
    '/er/visits/notes',
  );
}

Future<Map<String, dynamic>> _map(Future<Object?> call, String path) async {
  final json = await call;
  if (json is! Map<String, dynamic>) {
    throw ApiException(200, 'Unexpected response shape for $path');
  }
  return json;
}
