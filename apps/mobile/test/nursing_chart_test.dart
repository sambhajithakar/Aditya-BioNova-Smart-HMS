// M9.5 on Android: nursing chart — MAR "record dose" (idempotent, reason
// unless given) and intake / output with the server's daily balance.
// SYNTHETIC data only.
import 'package:aditya_bionova_mobile/auth/billing_access.dart';
import 'package:aditya_bionova_mobile/auth/clinical_access.dart';
import 'package:aditya_bionova_mobile/auth/features.dart';
import 'package:aditya_bionova_mobile/auth/roles.dart';
import 'package:aditya_bionova_mobile/auth/session.dart';
import 'package:aditya_bionova_mobile/l10n/l10n.dart';
import 'package:aditya_bionova_mobile/main.dart';
import 'package:aditya_bionova_mobile/screens/home_screen.dart';
import 'package:aditya_bionova_mobile/screens/ipd_worklist_screen.dart';
import 'package:aditya_bionova_mobile/screens/nursing_chart_screen.dart';
import 'package:aditya_bionova_mobile/store/local_store.dart';
import 'package:aditya_bionova_mobile/sync/network.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'fake_transport.dart';

const _nursePerms = [
  'bed.read',
  'nursing.read',
  'nursing.write',
  'mar.administer',
];

const _full = ClinicalAccess(
  nursingRead: true,
  nursingWrite: true,
  marAdminister: true,
  admissionsRead: true,
);

Future<AppGraph> _boot(FakeTransport t) async {
  final graph = await AppGraph.open(
    baseUrl: 'http://test',
    transportOverride: t,
    tokenStore: MemoryTokenStore(),
    store: MemoryLocalStore(),
    network: NetworkMonitor(
      const NetworkState(reachability: Reachability.online),
    ),
  );
  await graph.session.save(accessToken: 'tok', refreshToken: 'r');
  return graph;
}

Future<void> _pump(WidgetTester tester, AppGraph graph, Widget home) async {
  tester.view.physicalSize = const Size(600, 3200); // phone width (< 840 dp)
  tester.view.devicePixelRatio = 1.0;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(HmsMaterialApp(settings: graph.settings, home: home));
  await tester.pumpAndSettle();
}

Map<String, dynamic> _order(
  String id, {
  String status = 'active',
  List<Map<String, dynamic>> given = const [],
}) => {
  'id': id,
  'admission_id': 'adm-1',
  'drug_id': null,
  'drug_name': id == 'o1' ? 'Ceftriaxone' : 'Pantoprazole',
  'dose': id == 'o1' ? '1 g' : '40 mg',
  'route': 'iv',
  'frequency': id == 'o1' ? 'BD' : 'OD',
  'prn': false,
  'instructions': '',
  'start_at': '2026-12-26T08:00:00Z',
  'stop_at': status == 'active' ? null : '2026-12-27T06:00:00Z',
  'status': status,
  'stop_reason': status == 'active' ? '' : 'Course complete',
  'prescribed_by': null,
  'administrations': given,
};

final _days = [
  {
    'date': '2026-12-27',
    'intake_ml': 1500,
    'output_ml': 900,
    'balance_ml': 600,
    'by_route': {'intake:iv': 1000, 'intake:oral': 500, 'output:urine': 900},
    'entries': [
      {
        'id': 'io1',
        'kind': 'intake',
        'route': 'iv',
        'volume_ml': 1000,
        'recorded_at': '2026-12-27T06:00:00Z',
        'note': '',
        'status': 'active',
        'void_reason': '',
      },
      {
        'id': 'io2',
        'kind': 'output',
        'route': 'urine',
        'volume_ml': 300,
        'recorded_at': '2026-12-27T07:00:00Z',
        'note': '',
        'status': 'void',
        'void_reason': 'Wrong patient',
      },
    ],
  },
];

FakeTransport _server({
  int failFirstDose = 0,
  String role = 'nurse',
  List<String> perms = _nursePerms,
}) {
  var doses = 0;
  return FakeTransport((c) async {
    switch (c.route) {
      case 'GET /auth/me':
        return json({
          'role': role,
          'features': ['mobile_offline', 'ipd', 'nursing'],
          'permissions': perms,
        });
      case 'GET /ipd/admissions':
        return json({
          'items': [
            {
              'id': 'adm-1',
              'patient_full_name': 'Ramesh Jadhav',
              'patient_uhid': 'P0007',
              'status': 'admitted',
              'admitted_at': '2026-12-26T08:00:00Z',
            },
          ],
          'total': 1,
          'limit': 50,
          'offset': 0,
        });
      case 'GET /ipd/billing/admissions':
        return json([
          {
            'admission_id': 'adm-1',
            'patient_name': 'Ramesh Jadhav',
            'patient_uhid': 'P0007',
            'ward': 'General Ward',
            'bed': 'GW1-1',
            'status': 'admitted',
            'invoice_number': null,
            'balance_due': null,
          },
        ]);
      case 'GET /ipd/admissions/adm-1/mar':
        return json([
          _order(
            'o1',
            given: [
              {
                'id': 'ma1',
                'status': 'given',
                'dose_given': '1 g',
                'administered_at': '2026-12-26T20:00:00Z',
                'note': '',
                'administered_by': null,
              },
            ],
          ),
          _order('o2', status: 'stopped'),
        ]);
      case 'GET /ipd/admissions/adm-1/io':
        return json(_days);
      case 'POST /ipd/mar/o1/administer':
        doses++;
        if (doses <= failFirstDose) {
          return json({'detail': 'upstream down'}, status: 503);
        }
        return json(_order('o1'), status: 201);
      case 'POST /ipd/admissions/adm-1/io':
        return json({'id': 'io3'}, status: 201);
    }
    return json({'detail': 'no stub for ${c.route}'}, status: 404);
  });
}

Future<void> _openChart(
  WidgetTester tester,
  AppGraph graph, {
  ClinicalAccess access = _full,
}) => _pump(
  tester,
  graph,
  NursingChartScreen(graph: graph, access: access, admissionId: 'adm-1'),
);

void main() {
  test('gating: explicit permissions and the nursing feature', () {
    ClinicalAccess of(List<String>? perms, {List<String>? features}) =>
        ClinicalAccess.from(
          features: ServerFeatures(keys: features?.toSet()),
          permissions: perms == null
              ? Permissions.unknown
              : Permissions(perms.toSet()),
        );
    expect(of(null).nursingRead, isFalse);
    final nurse = of(_nursePerms);
    expect(nurse.nursingRead && nurse.nursingWrite, isTrue);
    expect(nurse.marAdminister && nurse.admissionsRead, isTrue);
    expect(of(['nursing.read']).marAdminister, isFalse);
    expect(
      of(['mar.administer']).marAdminister,
      isFalse,
      reason: 'needs nursing.read',
    );
    expect(
      of(_nursePerms, features: ['mobile_offline', 'ipd']).nursingRead,
      isFalse,
      reason: 'edition without nursing',
    );
  });

  test('dose validation: outcome chosen; reason 3+ unless given', () {
    final l = lookupAppLocalizations(const Locale('en'));
    expect(validateDose(l, null, ''), l.marChooseOutcome);
    expect(validateDose(l, 'given', ''), isNull);
    for (final s in ['held', 'refused', 'missed']) {
      expect(validateDose(l, s, 'ab'), l.marReasonRequired);
      expect(validateDose(l, s, '  ab  '), l.marReasonRequired);
      expect(validateDose(l, s, 'NPO'), isNull);
    }
  });

  testWidgets('nurse: ward list from the menu → chart', (tester) async {
    final graph = await _boot(_server());
    await _pump(tester, graph, HomeScreen(graph: graph));
    await tester.tap(find.byKey(const Key('settings-menu')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('menu-ipd-billing')), findsNothing);
    await tester.tap(find.byKey(const Key('menu-ipd-nursing')));
    await tester.pumpAndSettle();
    expect(find.text('Admitted patients'), findsOneWidget);
    await tester.tap(find.byKey(const Key('ipd-row-adm-1')));
    await tester.pumpAndSettle();
    expect(find.text('Ramesh Jadhav · P0007'), findsOneWidget);
    expect(find.text('Ceftriaxone · 1 g · IV · BD'), findsOneWidget);
    expect(find.byKey(const Key('mar-record-o1')), findsOneWidget);
    expect(find.byKey(const Key('mar-stopped-o2')), findsOneWidget);
    expect(
      find.byKey(const Key('mar-record-o2')),
      findsNothing,
      reason: 'a stopped order takes no doses',
    );
  });

  testWidgets('billing desk with nursing.read: chart button on each row', (
    tester,
  ) async {
    final graph = await _boot(_server());
    await _pump(
      tester,
      graph,
      IpdWorklistScreen(
        graph: graph,
        access: const BillingAccess(ipdBilling: true),
        clinical: _full,
      ),
    );
    await tester.tap(find.byKey(const Key('ipd-nursing-adm-1')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('mar-list')), findsOneWidget);
  });

  testWidgets('record dose: reason required unless given; nothing sent '
      'until valid', (tester) async {
    final t = _server();
    final graph = await _boot(t);
    await _openChart(tester, graph);
    await tester.tap(find.byKey(const Key('mar-record-o1')));
    await tester.pumpAndSettle();
    for (final s in ['given', 'held', 'refused', 'missed']) {
      expect(
        tester.widget<ChoiceChip>(find.byKey(Key('mar-outcome-$s'))).selected,
        isFalse,
        reason: 'no outcome is preselected',
      );
    }
    await tester.tap(find.byKey(const Key('mar-ok')));
    await tester.pumpAndSettle();
    expect(find.text('Choose what happened to the dose.'), findsOneWidget);
    await tester.tap(find.byKey(const Key('mar-outcome-held')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('mar-note')), 'ab');
    await tester.tap(find.byKey(const Key('mar-ok')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('mar-invalid')), findsOneWidget);
    expect(t.calls.where((c) => c.route.endsWith('/administer')), isEmpty);

    await tester.enterText(find.byKey(const Key('mar-note')), 'Patient NPO');
    await tester.tap(find.byKey(const Key('mar-ok')));
    await tester.pumpAndSettle();
    final call = t.calls.singleWhere(
      (c) => c.route == 'POST /ipd/mar/o1/administer',
    );
    expect(call.body, {
      'status': 'held',
      'dose_given': '',
      'note': 'Patient NPO',
    });
    expect(call.headers?['Idempotency-Key'], hasLength(36));
    expect(find.text('Dose recorded.'), findsOneWidget);
  });

  testWidgets('a lost answer: Retry resends the same record with the same '
      'key (never a second dose)', (tester) async {
    final t = _server(failFirstDose: 2);
    final graph = await _boot(t);
    await _openChart(tester, graph);
    Future<void> recordGiven() async {
      await tester.tap(find.byKey(const Key('mar-record-o1')));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const Key('mar-outcome-given')));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const Key('mar-ok')));
      await tester.pumpAndSettle();
    }

    await recordGiven();
    expect(
      find.text('Not confirmed by the server: upstream down'),
      findsOneWidget,
    );
    // Entering the same record again is the same dose: same key.
    await recordGiven();
    expect(find.byKey(const Key('mar-retry')), findsOneWidget);
    await tester.tap(find.byKey(const Key('mar-retry')));
    await tester.pumpAndSettle();
    final keys = t.calls
        .where((c) => c.route == 'POST /ipd/mar/o1/administer')
        .map((c) => c.headers?['Idempotency-Key'])
        .toList();
    expect(keys, hasLength(3));
    expect(keys.toSet(), hasLength(1));
    expect(find.text('Dose recorded.'), findsOneWidget);
    expect(find.byKey(const Key('mar-retry')), findsNothing);
  });

  testWidgets('read-only nurse: no record dose, no add entry', (tester) async {
    final graph = await _boot(_server());
    await _openChart(
      tester,
      graph,
      access: const ClinicalAccess(nursingRead: true),
    );
    expect(find.byKey(const Key('mar-record-o1')), findsNothing);
    await tester.tap(find.byKey(const Key('nursing-tab-io')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('io-add')), findsNothing);
    expect(find.text('Balance 600 ml'), findsOneWidget);
  });

  testWidgets('intake / output: server balance; entry validated and sent', (
    tester,
  ) async {
    final t = _server();
    final graph = await _boot(t);
    await _openChart(tester, graph);
    await tester.tap(find.byKey(const Key('nursing-tab-io')));
    await tester.pumpAndSettle();
    expect(find.text('Intake 1500 ml · Output 900 ml'), findsOneWidget);
    expect(
      (tester.widget(
        find.byKey(const Key('io-balance-2026-12-27')),
      ) as Text).data,
      'Balance 600 ml',
    );
    final voided = tester.widget<Text>(find.byKey(const Key('io-entry-io2')));
    expect(voided.style?.decoration, TextDecoration.lineThrough);

    await tester.tap(find.byKey(const Key('io-add')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('io-kind-output')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('io-ok')));
    await tester.pumpAndSettle();
    expect(find.text('Choose the route.'), findsOneWidget);
    await tester.tap(find.byKey(const Key('io-route-urine')));
    await tester.enterText(find.byKey(const Key('io-volume')), '0');
    await tester.tap(find.byKey(const Key('io-ok')));
    await tester.pumpAndSettle();
    expect(find.text('Enter a volume from 1 to 10000 ml.'), findsOneWidget);
    expect(t.calls.where((c) => c.method == 'POST'), isEmpty);
    await tester.enterText(find.byKey(const Key('io-volume')), '450');
    await tester.tap(find.byKey(const Key('io-ok')));
    await tester.pumpAndSettle();
    final post = t.calls.singleWhere(
      (c) => c.route == 'POST /ipd/admissions/adm-1/io',
    );
    expect(post.body, {
      'kind': 'output',
      'route': 'urine',
      'volume_ml': 450,
      'note': '',
    });
    expect(find.text('Entry recorded.'), findsOneWidget);
  });

  testWidgets('chart renders in Marathi and Hindi', (tester) async {
    final graph = await _boot(_server());
    for (final (lang, tab) in [('mr', 'औषधे (MAR)'), ('hi', 'दवाइयाँ (MAR)')]) {
      await graph.settings.setLanguage(lang);
      await _pump(
        tester,
        graph,
        NursingChartScreen(
          key: ValueKey(lang),
          graph: graph,
          access: _full,
          admissionId: 'adm-1',
        ),
      );
      expect(find.text(tab), findsOneWidget);
      expect(
        find.text('Ceftriaxone · 1 g · IV · BD'),
        findsOneWidget,
        reason: 'drug names, doses and codes are never translated',
      );
    }
  });
}
