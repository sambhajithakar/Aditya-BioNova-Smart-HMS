// Tablet layout (≥ 840 dp): emergency board and IPD worklist show list +
// detail side by side; phones keep pushing the detail page. SYNTHETIC data.
import 'package:aditya_bionova_mobile/auth/billing_access.dart';
import 'package:aditya_bionova_mobile/auth/clinical_access.dart';
import 'package:aditya_bionova_mobile/auth/session.dart';
import 'package:aditya_bionova_mobile/main.dart';
import 'package:aditya_bionova_mobile/screens/er_board_screen.dart';
import 'package:aditya_bionova_mobile/screens/ipd_worklist_screen.dart';
import 'package:aditya_bionova_mobile/screens/master_detail.dart';
import 'package:aditya_bionova_mobile/store/local_store.dart';
import 'package:aditya_bionova_mobile/sync/network.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'fake_transport.dart';

const _phone = Size(400, 900);
const _tablet = Size(1280, 800);

Map<String, dynamic> _visit(String id, int? level) => {
  'id': id,
  'branch_id': 'b1',
  'er_number': 'ER-$id',
  'patient_id': null,
  'patient_name': '',
  'patient_uhid': '',
  'unidentified_label': 'Adult $id',
  'arrival_mode': 'walk_in',
  'arrived_at': '2026-12-27T08:00:00Z',
  'triage_level': level,
  'triaged_at': null,
  'chief_complaint': 'Complaint $id',
  'vitals': <String, dynamic>{},
  'is_mlc': false,
  'mlc_number': '',
  'police_station': '',
  'mlc_details': '',
  'status': 'waiting',
  'disposition_at': null,
  'disposition_note': '',
  'admission_id': null,
  'events': <Map<String, dynamic>>[],
};

Map<String, dynamic> _bill() => {
  'admission_id': 'adm-1',
  'patient_name': 'Ramesh Jadhav',
  'patient_uhid': 'P0007',
  'status': 'admitted',
  'configured': true,
  'bed_days': 1,
  'unpriced_wards': <String>[],
  'lines': <Map<String, dynamic>>[],
  'subtotal': 1500,
  'discount': 0,
  'tax_total': 0,
  'total': 1500,
  'deposits': 0,
  'balance': 1500,
  'settled': false,
  'invoice_id': null,
  'invoice_number': null,
  'amount_paid': 0,
  'balance_due': 0,
};

FakeTransport _server() => FakeTransport((c) async {
  switch (c.route) {
    case 'GET /er/board':
      return json([_visit('v1', 1), _visit('v2', null)]);
    case 'GET /er/visits/v1':
      return json(_visit('v1', 1));
    case 'GET /er/visits/v2':
      return json(_visit('v2', null));
    case 'POST /er/visits/v2/notes':
      return json(_visit('v2', null));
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
    case 'GET /ipd/admissions':
      return json({
        'items': [
          {
            'id': 'adm-1',
            'patient_full_name': 'Ramesh Jadhav',
            'patient_uhid': 'P0007',
            'status': 'admitted',
          },
        ],
        'total': 1,
      });
    case 'GET /ipd/admissions/adm-1/bill':
      return json(_bill());
    case 'GET /ipd/admissions/adm-1/mar':
      return json(<Map<String, dynamic>>[]);
    case 'GET /ipd/admissions/adm-1/io':
      return json(<Map<String, dynamic>>[]);
  }
  return json({'detail': 'no stub for ${c.route}'}, status: 404);
});

Future<(AppGraph, FakeTransport)> _boot() async {
  final t = _server();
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
  return (graph, t);
}

Future<void> _pump(
  WidgetTester tester,
  Size size,
  AppGraph graph,
  Widget w,
) async {
  tester.view.physicalSize = size;
  tester.view.devicePixelRatio = 1.0;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(HmsMaterialApp(settings: graph.settings, home: w));
  await tester.pumpAndSettle();
}

const _er = ClinicalAccess(erRead: true, erRegister: true, erManage: true);
const _nursing = ClinicalAccess(nursingRead: true, admissionsRead: true);

bool _selected(WidgetTester tester, String key) =>
    tester.widget<ListTile>(find.byKey(Key(key))).selected;

void main() {
  test('breakpoint is 840 dp', () {
    expect(isWideLayout(const BoxConstraints(maxWidth: 839)), isFalse);
    expect(isWideLayout(const BoxConstraints(maxWidth: 840)), isTrue);
  });

  group('emergency board', () {
    testWidgets('phone: a visit opens as its own page', (tester) async {
      final (graph, _) = await _boot();
      await _pump(
        tester,
        _phone,
        graph,
        ErBoardScreen(graph: graph, access: _er),
      );
      expect(find.byKey(const Key('master-detail')), findsNothing);
      await tester.tap(find.byKey(const Key('er-row-v2')));
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('er-visit')), findsOneWidget);
      expect(
        find.byKey(const Key('er-board-list')),
        findsNothing,
        reason: 'the board is covered by the pushed page',
      );
      expect(find.byType(BackButton), findsOneWidget);
    });

    testWidgets('tablet: board and visit side by side', (tester) async {
      final (graph, t) = await _boot();
      await _pump(
        tester,
        _tablet,
        graph,
        ErBoardScreen(graph: graph, access: _er),
      );
      expect(find.byKey(const Key('master-detail')), findsOneWidget);
      expect(find.byKey(const Key('detail-placeholder')), findsOneWidget);

      await tester.tap(find.byKey(const Key('er-row-v2')));
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('er-board-list')), findsOneWidget);
      expect(find.byKey(const Key('er-visit')), findsOneWidget);
      expect(find.byType(BackButton), findsNothing, reason: 'no page pushed');
      expect(_selected(tester, 'er-row-v2'), isTrue);
      expect(_selected(tester, 'er-row-v1'), isFalse);

      // a note saved in the pane reloads the board
      final boards = t.calls.where((c) => c.route == 'GET /er/board').length;
      await tester.tap(find.byKey(const Key('er-note')));
      await tester.pumpAndSettle();
      await tester.enterText(find.byKey(const Key('er-note-text')), 'Seen');
      await tester.tap(find.byKey(const Key('er-note-ok')));
      await tester.pumpAndSettle();
      expect(
        t.calls.where((c) => c.route == 'GET /er/board').length,
        boards + 1,
      );

      await tester.tap(find.byKey(const Key('er-row-v1')));
      await tester.pumpAndSettle();
      expect(t.calls.last.route, 'GET /er/visits/v1');
      expect(find.text('Triage level 1'), findsWidgets);
      expect(_selected(tester, 'er-row-v1'), isTrue);
    });
  });

  group('IPD worklist', () {
    Widget billing(AppGraph graph) => IpdWorklistScreen(
      graph: graph,
      access: const BillingAccess(ipdBilling: true),
      clinical: _nursing,
    );

    testWidgets('phone: the running bill opens as its own page', (
      tester,
    ) async {
      final (graph, _) = await _boot();
      await _pump(tester, _phone, graph, billing(graph));
      expect(find.byKey(const Key('master-detail')), findsNothing);
      await tester.tap(find.byKey(const Key('ipd-row-adm-1')));
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('ipd-subtotal')), findsOneWidget);
      expect(find.byKey(const Key('ipd-filter-admitted')), findsNothing);
      expect(find.byType(BackButton), findsOneWidget);
    });

    testWidgets('tablet: bill or nursing chart next to the list', (
      tester,
    ) async {
      final (graph, _) = await _boot();
      await _pump(tester, _tablet, graph, billing(graph));
      expect(find.byKey(const Key('detail-placeholder')), findsOneWidget);
      await tester.tap(find.byKey(const Key('ipd-row-adm-1')));
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('ipd-subtotal')), findsOneWidget);
      expect(find.byKey(const Key('ipd-filter-admitted')), findsOneWidget);
      expect(find.byType(BackButton), findsNothing);
      expect(_selected(tester, 'ipd-row-adm-1'), isTrue);

      await tester.tap(find.byKey(const Key('ipd-nursing-adm-1')));
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('mar-empty')), findsOneWidget);
      expect(find.byKey(const Key('ipd-subtotal')), findsNothing);
      expect(find.byKey(const Key('ipd-filter-admitted')), findsOneWidget);
    });

    testWidgets('tablet: nursing ward list opens the chart in the pane', (
      tester,
    ) async {
      final (graph, _) = await _boot();
      await _pump(
        tester,
        _tablet,
        graph,
        IpdWorklistScreen(
          graph: graph,
          access: BillingAccess.none,
          clinical: _nursing,
        ),
      );
      await tester.tap(find.byKey(const Key('ipd-row-adm-1')));
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('master-detail')), findsOneWidget);
      expect(find.byKey(const Key('mar-empty')), findsOneWidget);
      expect(find.text('Admitted patients'), findsOneWidget);
    });
  });
}
