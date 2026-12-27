// M9.4 on Android: emergency board, arrival registration, triage, notes.
// Online-only screens; the board order and every value are the server's,
// and the app never proposes a triage level. SYNTHETIC data only.
import 'package:aditya_bionova_mobile/auth/clinical_access.dart';
import 'package:aditya_bionova_mobile/auth/features.dart';
import 'package:aditya_bionova_mobile/auth/roles.dart';
import 'package:aditya_bionova_mobile/auth/session.dart';
import 'package:aditya_bionova_mobile/main.dart';
import 'package:aditya_bionova_mobile/screens/er_board_screen.dart';
import 'package:aditya_bionova_mobile/screens/er_visit_screen.dart';
import 'package:aditya_bionova_mobile/screens/er_widgets.dart';
import 'package:aditya_bionova_mobile/screens/home_screen.dart';
import 'package:aditya_bionova_mobile/store/local_store.dart';
import 'package:aditya_bionova_mobile/sync/network.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'fake_transport.dart';

const _nursePerms = ['er.read', 'er.register', 'er.manage', 'patient.read'];

const _allAccess = ClinicalAccess(
  erRead: true,
  erRegister: true,
  erManage: true,
);

Future<AppGraph> _boot(FakeTransport t) async {
  final graph = await AppGraph.open(
    baseUrl: 'http://test',
    transportOverride: t,
    tokenStore: MemoryTokenStore(),
    store: MemoryLocalStore({
      'directory': {
        'patients': [
          {'id': 'p1', 'uhid': 'P0001', 'full_name': 'Aarti Patil'},
          {'id': 'loc-1', 'uhid': '', 'full_name': 'Asha Local', 'local': true},
        ],
        'branches': [
          {'id': 'b1', 'name': 'Main', 'code': 'MAIN'},
        ],
      },
    }),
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

Map<String, dynamic> _visit(
  String id, {
  int? level,
  String status = 'waiting',
  String? patientId,
  String name = '',
  String label = '',
  String complaint = 'Chest pain',
  List<Map<String, dynamic>> events = const [],
  Map<String, dynamic> vitals = const {},
}) => {
  'id': id,
  'branch_id': 'b1',
  'er_number': 'ER-$id',
  'patient_id': patientId,
  'patient_name': name,
  'patient_uhid': patientId == null ? '' : 'P0001',
  'unidentified_label': label,
  'arrival_mode': 'ambulance',
  'arrived_at': '2026-12-27T08:00:00Z',
  'triage_level': level,
  'triaged_at': null,
  'chief_complaint': complaint,
  'vitals': vitals,
  'is_mlc': false,
  'mlc_number': '',
  'police_station': '',
  'mlc_details': '',
  'status': status,
  'disposition_at': null,
  'disposition_note': '',
  'admission_id': null,
  'events': events,
};

/// The order the SERVER returns (urgent first; untriaged after 1–2).
final _board = [
  _visit('v1', level: 1, patientId: 'p1', name: 'Aarti Patil'),
  _visit('v2', label: 'Unknown male, about 40'),
  _visit('v3', level: 3, label: 'Child, about 6', complaint: 'Fever'),
  _visit('v5', level: 5, label: 'Adult female', complaint: 'Sprain'),
];

FakeTransport _server({
  int failFirstRegister = 0,
  String role = 'nurse',
  List<String> perms = _nursePerms,
  List<String> features = const ['mobile_offline', 'emergency'],
}) {
  var registers = 0;
  return FakeTransport((c) async {
    switch (c.route) {
      case 'GET /auth/me':
        return json({'role': role, 'features': features, 'permissions': perms});
      case 'GET /er/board':
        return json(_board);
      case 'GET /patients':
        return json({
          'items': [
            {'id': 'p9', 'uhid': 'P0009', 'full_name': 'Sunil Kale'},
          ],
          'total': 1,
        });
      case 'POST /er/visits':
        registers++;
        if (registers <= failFirstRegister) {
          return json({'detail': 'upstream down'}, status: 503);
        }
        return json(_visit('v9', label: 'x'), status: 201);
      case 'GET /er/visits/v2':
        return json(
          _visit(
            'v2',
            label: 'Unknown male, about 40',
            events: [
              {
                'id': 'e1',
                'kind': 'status',
                'text': 'arrived (ambulance)',
                'created_by': null,
                'created_at': '2026-12-27T08:00:00Z',
              },
            ],
          ),
        );
      case 'POST /er/visits/v2/triage':
        return json(
          _visit(
            'v2',
            level: 2,
            label: 'Unknown male, about 40',
            vitals: {'pulse': 110},
          ),
        );
      case 'POST /er/visits/v2/notes':
        return json(_visit('v2', label: 'Unknown male, about 40'));
    }
    return json({'detail': 'no stub for ${c.route}'}, status: 404);
  });
}

void main() {
  group('gating', () {
    ClinicalAccess of(List<String>? perms, {List<String>? features}) =>
        ClinicalAccess.from(
          features: ServerFeatures(keys: features?.toSet()),
          permissions: perms == null
              ? Permissions.unknown
              : Permissions(perms.toSet()),
        );

    test('needs explicit permissions, the feature and the mobile app', () {
      expect(of(null).erRead, isFalse, reason: 'older server: never shown');
      final nurse = of(_nursePerms);
      expect(nurse.erRead && nurse.erRegister && nurse.erManage, isTrue);
      final desk = of(['er.read', 'er.register']);
      expect(desk.erRegister, isTrue);
      expect(desk.erManage, isFalse);
      expect(of(['er.register']).erRegister, isFalse, reason: 'needs er.read');
      expect(
        of(_nursePerms, features: ['mobile_offline', 'ipd']).erRead,
        isFalse,
        reason: 'edition without emergency',
      );
      expect(of(_nursePerms, features: ['emergency']).erRead, isFalse);
    });

    testWidgets('menu entry only with feature and er.read', (tester) async {
      final graph = await _boot(_server());
      await _pump(tester, graph, HomeScreen(graph: graph));
      await tester.tap(find.byKey(const Key('settings-menu')));
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('menu-emergency')), findsOneWidget);
      await tester.tap(find.byKey(const Key('menu-emergency')));
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('er-board-list')), findsOneWidget);
    });

    testWidgets('no emergency feature: no menu entry', (tester) async {
      final graph = await _boot(
        _server(features: const ['mobile_offline', 'ipd']),
      );
      await _pump(tester, graph, HomeScreen(graph: graph));
      await tester.tap(find.byKey(const Key('settings-menu')));
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('menu-emergency')), findsNothing);
    });
  });

  test('triage colours: 1 red … 5 blue, untriaged grey', () {
    expect(triageColor(1), const Color(0xFFC62828));
    expect(triageColor(2), const Color(0xFFEF6C00));
    expect(triageColor(3), const Color(0xFFF9A825));
    expect(triageColor(4), const Color(0xFF2E7D32));
    expect(triageColor(5), const Color(0xFF1565C0));
    expect(triageColor(null), const Color(0xFF757575));
  });

  testWidgets('board keeps the server order and colours each badge', (
    tester,
  ) async {
    final graph = await _boot(_server());
    await _pump(tester, graph, ErBoardScreen(graph: graph, access: _allAccess));
    final ys = [
      for (final id in ['v1', 'v2', 'v3', 'v5'])
        tester.getTopLeft(find.byKey(Key('er-row-$id'))).dy,
    ];
    expect([...ys]..sort(), ys, reason: 'rendered exactly in server order');
    Color colourOf(String id) {
      final box = tester.widget<Container>(
        find.descendant(
          of: find.byKey(Key('er-badge-$id')),
          matching: find.byType(Container),
        ),
      );
      return (box.decoration! as BoxDecoration).color!;
    }

    expect(colourOf('v1'), triageColor(1));
    expect(colourOf('v2'), triageColor(null));
    expect(colourOf('v3'), triageColor(3));
    expect(colourOf('v5'), triageColor(5));
    expect(find.text('ER-v1 · Aarti Patil · P0001'), findsOneWidget);
    expect(
      find.text('ER-v2 · Unidentified: Unknown male, about 40'),
      findsOneWidget,
    );
  });

  testWidgets('without er.register / er.manage the actions are hidden', (
    tester,
  ) async {
    final graph = await _boot(_server());
    await _pump(
      tester,
      graph,
      ErBoardScreen(graph: graph, access: const ClinicalAccess(erRead: true)),
    );
    expect(find.byKey(const Key('er-register')), findsNothing);
    await tester.tap(find.byKey(const Key('er-row-v2')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('er-visit')), findsOneWidget);
    expect(find.text('arrived (ambulance)'), findsOneWidget);
    expect(find.byKey(const Key('er-triage')), findsNothing);
    expect(find.byKey(const Key('er-note')), findsNothing);
  });

  group('register an arrival', () {
    testWidgets('unidentified: validated, then sent with an Idempotency-Key; '
        'a retry reuses the key', (tester) async {
      final t = _server(failFirstRegister: 1);
      final graph = await _boot(t);
      await _pump(
        tester,
        graph,
        ErBoardScreen(graph: graph, access: _allAccess),
      );
      await tester.tap(find.byKey(const Key('er-register')));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const Key('er-mode-unidentified')));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const Key('er-submit')));
      await tester.pumpAndSettle();
      expect(find.text('Describe the unidentified patient.'), findsOneWidget);
      await tester.enterText(
        find.byKey(const Key('er-unidentified')),
        'Unknown female, about 30',
      );
      await tester.tap(find.byKey(const Key('er-submit')));
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('er-form-error')), findsOneWidget);
      expect(t.calls.where((c) => c.route == 'POST /er/visits'), isEmpty);

      await tester.tap(find.byKey(const Key('er-arrival-police')));
      await tester.enterText(
        find.byKey(const Key('er-complaint')),
        'Road traffic injury',
      );
      await tester.tap(find.byKey(const Key('er-submit')));
      await tester.pumpAndSettle();
      expect(find.text('upstream down'), findsOneWidget);
      await tester.tap(find.byKey(const Key('er-submit')));
      await tester.pumpAndSettle();

      final posts = t.calls.where((c) => c.route == 'POST /er/visits').toList();
      expect(posts, hasLength(2));
      final key = posts.first.headers?['Idempotency-Key'];
      expect(key, hasLength(36));
      expect(posts.last.headers?['Idempotency-Key'], key);
      expect(posts.last.body, {
        'branch_id': 'b1',
        'unidentified_label': 'Unknown female, about 30',
        'arrival_mode': 'police',
        'chief_complaint': 'Road traffic injury',
      });
      // back on the board, which was reloaded
      expect(find.text('Arrival registered · ER-v9'), findsOneWidget);
      expect(find.byKey(const Key('er-board-list')), findsOneWidget);
    });

    testWidgets('identified: server search, pick, send patient_id only', (
      tester,
    ) async {
      final t = _server();
      final graph = await _boot(t);
      await _pump(
        tester,
        graph,
        ErBoardScreen(graph: graph, access: _allAccess),
      );
      await tester.tap(find.byKey(const Key('er-register')));
      await tester.pumpAndSettle();
      await tester.enterText(find.byKey(const Key('er-patient-search')), 'as');
      await tester.pumpAndSettle();
      expect(
        find.byKey(const Key('er-patient-loc-1')),
        findsNothing,
        reason: 'a registration not synced yet has no server id',
      );
      await tester.enterText(find.byKey(const Key('er-patient-search')), 'su');
      await tester.tap(find.byKey(const Key('er-patient-search-server')));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const Key('er-patient-p9')));
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('er-patient-selected')), findsOneWidget);
      await tester.enterText(find.byKey(const Key('er-complaint')), 'Fall');
      await tester.tap(find.byKey(const Key('er-submit')));
      await tester.pumpAndSettle();
      final post = t.calls.singleWhere((c) => c.route == 'POST /er/visits');
      expect(post.body, {
        'branch_id': 'b1',
        'patient_id': 'p9',
        'arrival_mode': 'walk_in',
        'chief_complaint': 'Fall',
      });
    });
  });

  group('visit', () {
    Future<FakeTransport> openVisit(WidgetTester tester) async {
      final t = _server();
      final graph = await _boot(t);
      await _pump(
        tester,
        graph,
        ErVisitScreen(graph: graph, access: _allAccess, visitId: 'v2'),
      );
      return t;
    }

    testWidgets('triage: no level is preselected; staff must choose', (
      tester,
    ) async {
      final t = await openVisit(tester);
      expect(find.text('Not triaged yet'), findsWidgets);
      await tester.tap(find.byKey(const Key('er-triage')));
      await tester.pumpAndSettle();
      for (final n in [1, 2, 3, 4, 5]) {
        final chip = tester.widget<ChoiceChip>(find.byKey(Key('er-level-$n')));
        expect(
          chip.selected,
          isFalse,
          reason: 'level $n must not be suggested',
        );
      }
      await tester.tap(find.byKey(const Key('er-triage-ok')));
      await tester.pumpAndSettle();
      expect(find.text('Choose a triage level.'), findsOneWidget);

      await tester.tap(find.byKey(const Key('er-level-2')));
      await tester.enterText(find.byKey(const Key('er-vital-spo2')), '120');
      await tester.tap(find.byKey(const Key('er-triage-ok')));
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('er-triage-invalid')), findsOneWidget);
      expect(t.calls.where((c) => c.route.endsWith('/triage')), isEmpty);

      await tester.enterText(find.byKey(const Key('er-vital-spo2')), '');
      await tester.enterText(find.byKey(const Key('er-vital-pulse')), '110');
      await tester.enterText(find.byKey(const Key('er-vital-temp_c')), '38.5');
      await tester.tap(find.byKey(const Key('er-triage-ok')));
      await tester.pumpAndSettle();
      final call = t.calls.singleWhere(
        (c) => c.route == 'POST /er/visits/v2/triage',
      );
      expect(call.body, {
        'level': 2,
        'vitals': {'pulse': 110, 'temp_c': 38.5},
        'note': '',
      });
      expect(find.text('Triage recorded.'), findsOneWidget);
      expect(find.text('Triage level 2'), findsOneWidget);
    });

    testWidgets('note needs 2+ characters', (tester) async {
      final t = await openVisit(tester);
      await tester.tap(find.byKey(const Key('er-note')));
      await tester.pumpAndSettle();
      await tester.enterText(find.byKey(const Key('er-note-text')), 'a');
      await tester.tap(find.byKey(const Key('er-note-ok')));
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('er-note-invalid')), findsOneWidget);
      await tester.enterText(
        find.byKey(const Key('er-note-text')),
        'Oxygen started',
      );
      await tester.tap(find.byKey(const Key('er-note-ok')));
      await tester.pumpAndSettle();
      final call = t.calls.singleWhere(
        (c) => c.route == 'POST /er/visits/v2/notes',
      );
      expect(call.body, {'text': 'Oxygen started'});
      expect(find.text('Note added.'), findsOneWidget);
    });

    testWidgets('renders in Marathi and Hindi', (tester) async {
      final graph = await _boot(_server());
      for (final (lang, title) in [
        ('mr', 'आपत्कालीन विभाग'),
        ('hi', 'आपातकालीन विभाग'),
      ]) {
        await graph.settings.setLanguage(lang);
        await _pump(
          tester,
          graph,
          ErBoardScreen(key: ValueKey(lang), graph: graph, access: _allAccess),
        );
        expect(find.text(title), findsOneWidget);
      }
    });
  });
}
