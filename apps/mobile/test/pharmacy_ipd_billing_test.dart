// M9.1 / M9.2 on Android: pharmacy counter sale and IPD billing desk.
// Online-only screens; every total shown is the server's. SYNTHETIC data.
import 'package:aditya_bionova_mobile/auth/billing_access.dart';
import 'package:aditya_bionova_mobile/auth/features.dart';
import 'package:aditya_bionova_mobile/auth/roles.dart';
import 'package:aditya_bionova_mobile/auth/session.dart';
import 'package:aditya_bionova_mobile/main.dart';
import 'package:aditya_bionova_mobile/screens/home_screen.dart';
import 'package:aditya_bionova_mobile/screens/ipd_bill_screen.dart';
import 'package:aditya_bionova_mobile/screens/pharmacy_sale_screen.dart';
import 'package:aditya_bionova_mobile/store/local_store.dart';
import 'package:aditya_bionova_mobile/sync/network.dart';
import 'package:aditya_bionova_mobile/util/money.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'fake_transport.dart';

const _pharmacyPerms = ['pharmacy.read', 'pharmacy.sell', 'patient.read'];
const _ipdPerms = ['ipd.billing', 'ipd.charge', 'patient.read'];

Map<String, dynamic> _me({
  String role = 'pharmacist',
  List<String> perms = _pharmacyPerms,
  List<String> features = const ['mobile_offline', 'pharmacy', 'ipd'],
}) => {'role': role, 'features': features, 'permissions': perms};

Future<AppGraph> _boot(FakeTransport t) async {
  final graph = await AppGraph.open(
    baseUrl: 'http://test',
    transportOverride: t,
    tokenStore: MemoryTokenStore(),
    store: MemoryLocalStore({
      'directory': {
        'patients': [
          {'id': 'p1', 'uhid': 'P0001', 'full_name': 'Aarti Patil'},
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
  tester.view.physicalSize = const Size(1080, 3200);
  tester.view.devicePixelRatio = 1.0;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(HmsMaterialApp(settings: graph.settings, home: home));
  await tester.pumpAndSettle();
}

Future<void> _openMenu(WidgetTester tester) async {
  await tester.tap(find.byKey(const Key('settings-menu')));
  await tester.pumpAndSettle();
}

// --- synthetic server payloads ---------------------------------------------
final _product = {
  'drug_id': 'd1',
  'generic_name': 'Paracetamol 500 mg',
  'schedule': 'otc',
  'on_hand': 40,
};

final _lookup = {
  'product': _product,
  'matched_batch_id': 'bt1',
  'batches': [
    {
      'batch_id': 'bt1',
      'branch_id': 'b1',
      'batch_number': 'SYN-001',
      'expiry_date': '2027-10-31',
      'quantity_on_hand': 40,
      'mrp': 30.0,
      'selling_price': 0.0,
      'unit_price': 25.0,
    },
  ],
};

Map<String, dynamic> _saleOut() => {
  'invoice': {
    'id': 'inv-1',
    'invoice_number': 'PH-2026-00042',
    'status': 'paid',
    'subtotal': 1071.43,
    'discount': 0,
    'tax_total': 128.57,
    'total': 1200.0,
    'amount_paid': 1200.0,
    'credited_total': 0,
  },
  'lines': [
    {
      'generic_name': 'Paracetamol 500 mg',
      'batch_number': 'SYN-001',
      'expiry_date': '2027-10-31',
      'quantity': 48,
      'unit_price': 25.0,
      'line_total': 1200.0,
    },
  ],
  'gst_summary': [],
};

Map<String, dynamic> _bill({bool settled = false}) => {
  'admission_id': 'adm-1',
  'patient_name': 'Ramesh Jadhav',
  'patient_uhid': 'P0007',
  'status': 'admitted',
  'configured': true,
  'bed_days': 3,
  'unpriced_wards': <String>[],
  'lines': [
    {
      'key': 'room-1',
      'category': 'room',
      'description': 'General ward bed-day',
      'quantity': 3,
      'unit_rate': 1500,
      'gst_rate': 0,
      'amount': 4500,
      'tax': 0,
      'charge_id': null,
    },
    {
      'key': 'chg-1',
      'category': 'doctor_visit',
      'description': 'Consultant visit',
      'quantity': 2,
      'unit_rate': 800,
      'gst_rate': 0,
      'amount': 1600,
      'tax': 0,
      'charge_id': 'chg-1',
    },
    {
      'key': 'chg-2',
      'category': 'procedure',
      'description': 'Dressing',
      'quantity': 1,
      'unit_rate': 500,
      'gst_rate': 18,
      'amount': 500,
      'tax': 90,
      'charge_id': 'chg-2',
    },
  ],
  'subtotal': 6600,
  'discount': 0,
  'tax_total': 90,
  'total': 6690,
  'deposits': 5000,
  'balance': 1690,
  'settled': settled,
  'invoice_id': settled ? 'inv-9' : null,
  'invoice_number': settled ? 'IP-2026-0009' : null,
  'amount_paid': settled ? 6690 : 0,
  'balance_due': 0,
};

void main() {
  test('rupees use Indian digit grouping', () {
    expect(rupees(1200), '₹1,200.00');
    expect(rupees(125000.5), '₹1,25,000.50');
    expect(rupees(null), '₹0.00');
  });

  test('sale estimate: server unit prices only, optional round-down', () {
    final lines = [
      CartLine(
        drugId: 'd1',
        name: 'A',
        onHand: 9,
        schedule: 'otc',
        unitPrice: 2.24,
      )..quantity = 3,
    ];
    expect(estimateSale(lines), 6.72);
    expect(estimateSale(lines, roundToRupee: true), 6.0);
    expect(
      estimateSale([
        CartLine(drugId: 'd2', name: 'B', onHand: 1, schedule: 'otc'),
      ]),
      isNull,
      reason: 'no server price: no estimate',
    );
  });

  group('permission gating', () {
    test('desks need explicitly reported permissions and the feature', () {
      BillingAccess of(List<String>? perms, {List<String>? features}) =>
          BillingAccess.from(
            features: ServerFeatures(keys: features?.toSet()),
            permissions: perms == null
                ? Permissions.unknown
                : Permissions(perms.toSet()),
          );
      final unknown = of(null);
      expect(unknown.any, isFalse, reason: 'older server: never shown');
      final pharmacist = of(_pharmacyPerms);
      expect(pharmacist.pharmacySale, isTrue);
      expect(pharmacist.pharmacySales, isTrue);
      expect(pharmacist.ipdBilling, isFalse);
      final billing = of(['ipd.billing']);
      expect(billing.ipdBilling, isTrue);
      expect(billing.ipdCharge, isFalse, reason: 'charges need ipd.charge');
      expect(
        of(_ipdPerms, features: ['mobile_offline', 'pharmacy']).ipdBilling,
        isFalse,
        reason: 'edition without IPD',
      );
      expect(
        of(_pharmacyPerms, features: ['pharmacy']).any,
        isFalse,
        reason: 'mobile app not enabled',
      );
      expect(of(['pharmacy.read']).pharmacySale, isFalse);
    });

    testWidgets('menu shows only the desks the server allows', (tester) async {
      final graph = await _boot(
        FakeTransport.routes({'GET /auth/me': json(_me())}),
      );
      await _pump(tester, graph, HomeScreen(graph: graph));
      await _openMenu(tester);
      expect(find.byKey(const Key('menu-pharmacy-sale')), findsOneWidget);
      expect(find.byKey(const Key('menu-pharmacy-sales')), findsOneWidget);
      expect(find.byKey(const Key('menu-ipd-billing')), findsNothing);
    });

    testWidgets('no billing permissions: no billing entries', (tester) async {
      final graph = await _boot(
        FakeTransport.routes({
          'GET /auth/me': json(
            _me(role: 'receptionist', perms: ['patient.read', 'queue.read']),
          ),
        }),
      );
      await _pump(tester, graph, HomeScreen(graph: graph));
      await _openMenu(tester);
      expect(find.byKey(const Key('menu-pharmacy-sale')), findsNothing);
      expect(find.byKey(const Key('menu-pharmacy-sales')), findsNothing);
      expect(find.byKey(const Key('menu-ipd-billing')), findsNothing);
    });
  });

  group('pharmacy counter sale', () {
    testWidgets('submit sends an Idempotency-Key and shows the server total', (
      tester,
    ) async {
      final t = FakeTransport(
        (c) async => switch (c.route) {
          'GET /auth/me' => json(_me()),
          'GET /pharmacy/settings' => json({'round_to_rupee': false}),
          'GET /pharmacy/products' => json([_product]),
          'GET /pharmacy/stock/batches' => json({
            'items': [
              {'batch_number': 'SYN-001'},
            ],
            'total': 1,
            'limit': 1,
            'offset': 0,
          }),
          'GET /pharmacy/lookup' => json(_lookup),
          'POST /pharmacy/sales' => json(_saleOut(), status: 201),
          _ => json({'detail': 'no stub for ${c.route}'}, status: 404),
        },
      );
      final graph = await _boot(t);
      await _pump(tester, graph, HomeScreen(graph: graph));
      await _openMenu(tester);
      await tester.tap(find.byKey(const Key('menu-pharmacy-sale')));
      await tester.pumpAndSettle();

      await tester.enterText(find.byKey(const Key('ph-search')), 'para');
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const Key('ph-result-d1')));
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('ph-line-d1')), findsOneWidget);
      expect(find.textContaining('MRP ₹30.00'), findsOneWidget);

      // more than in stock is refused on the phone, before any request
      await tester.enterText(find.byKey(const Key('ph-qty-d1')), '41');
      await tester.tap(find.byKey(const Key('ph-submit')));
      await tester.pumpAndSettle();
      expect(
        find.text('Only 40 in stock for Paracetamol 500 mg.'),
        findsOneWidget,
      );
      expect(t.calls.where((c) => c.route == 'POST /pharmacy/sales'), isEmpty);

      await tester.enterText(find.byKey(const Key('ph-qty-d1')), '40');
      await tester.pumpAndSettle();
      expect(find.text('Estimate: ₹1,000.00'), findsOneWidget);
      await tester.tap(find.byKey(const Key('ph-method-upi')));
      await tester.tap(find.byKey(const Key('ph-submit')));
      await tester.pumpAndSettle();

      final sale = t.calls.singleWhere(
        (c) => c.route == 'POST /pharmacy/sales',
      );
      final key = sale.headers?['Idempotency-Key'];
      expect(key, isNotNull);
      expect(key, hasLength(36));
      expect(sale.body!['branch_id'], 'b1');
      expect(sale.body!['items'], [
        {'drug_id': 'd1', 'quantity': 40},
      ]);
      expect(sale.body!['payments'], [
        {'method': 'upi', 'amount': 1000.0},
      ]);
      // the receipt shows the SERVER's figures, not the estimate
      expect(find.text('Sale saved · Invoice PH-2026-00042'), findsOneWidget);
      expect(find.text('Total ₹1,200.00'), findsOneWidget);
      expect(find.text('GST included ₹128.57'), findsOneWidget);
    });

    testWidgets('a failed sale keeps its key; retry replays the same sale', (
      tester,
    ) async {
      var attempts = 0;
      final t = FakeTransport((c) async {
        switch (c.route) {
          case 'GET /pharmacy/settings':
            return json({'round_to_rupee': true});
          case 'GET /pharmacy/products':
            return json([_product]);
          case 'GET /pharmacy/stock/batches':
            return json({'items': [], 'total': 0, 'limit': 1, 'offset': 0});
          case 'POST /pharmacy/sales':
            attempts++;
            return attempts == 1
                ? json({'detail': 'upstream down'}, status: 503)
                : json(_saleOut(), status: 201);
        }
        return json({'detail': 'no stub'}, status: 404);
      });
      final graph = await _boot(t);
      await _pump(tester, graph, PharmacySaleScreen(graph: graph));
      await tester.enterText(find.byKey(const Key('ph-search')), 'para');
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const Key('ph-result-d1')));
      await tester.pumpAndSettle();
      expect(
        find.text('Estimate: —'),
        findsOneWidget,
        reason: 'no batch price from the server',
      );
      await tester.tap(find.byKey(const Key('ph-submit')));
      await tester.pumpAndSettle();
      expect(find.text('upstream down'), findsOneWidget);
      await tester.tap(find.byKey(const Key('ph-submit')));
      await tester.pumpAndSettle();
      final keys = t.calls
          .where((c) => c.route == 'POST /pharmacy/sales')
          .map((c) => c.headers?['Idempotency-Key'])
          .toList();
      expect(keys, hasLength(2));
      expect(keys.first, keys.last);
      expect(find.text('Total ₹1,200.00'), findsOneWidget);
    });
  });

  group('IPD running bill', () {
    FakeTransport ipd({bool settled = false, List<RecordedCall>? log}) =>
        FakeTransport((c) async {
          switch (c.route) {
            case 'GET /auth/me':
              return json(_me(role: 'billing', perms: _ipdPerms));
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
            case 'GET /ipd/admissions/adm-1/bill':
              return json(_bill(settled: settled));
            case 'GET /ipd/tariff':
              return json([
                {
                  'id': 't-room',
                  'name': 'General bed',
                  'category': 'room',
                  'unit': 'day',
                  'rate': 1500,
                  'is_active': true,
                },
                {
                  'id': 't-visit',
                  'name': 'Consultant visit',
                  'category': 'doctor_visit',
                  'unit': 'visit',
                  'rate': 800,
                  'is_active': true,
                },
              ]);
            case 'POST /ipd/admissions/adm-1/charges':
              return json({'id': 'chg-3'}, status: 201);
            case 'POST /ipd/charges/chg-1/void':
              return json({'id': 'chg-1', 'status': 'void'});
            case 'POST /ipd/admissions/adm-1/deposits':
              return json({
                'id': 'dep-1',
                'receipt_number': 'ADV-0003',
              }, status: 201);
          }
          return json({'detail': 'no stub for ${c.route}'}, status: 404);
        });

    testWidgets('worklist → bill: categories, server totals and balance', (
      tester,
    ) async {
      final t = ipd();
      final graph = await _boot(t);
      await _pump(tester, graph, HomeScreen(graph: graph));
      await _openMenu(tester);
      await tester.tap(find.byKey(const Key('menu-ipd-billing')));
      await tester.pumpAndSettle();
      expect(
        t.calls.last.path,
        '/ipd/billing/admissions?status=admitted&limit=50',
      );
      await tester.tap(find.byKey(const Key('ipd-row-adm-1')));
      await tester.pumpAndSettle();

      expect(find.byKey(const Key('ipd-cat-room')), findsOneWidget);
      expect(find.byKey(const Key('ipd-cat-doctor_visit')), findsOneWidget);
      expect(find.byKey(const Key('ipd-cat-procedure')), findsOneWidget);
      expect(find.text('Doctor visits'), findsOneWidget);
      String value(String key) =>
          (tester.widget(find.byKey(Key(key))) as Text).data!;
      expect(value('ipd-subtotal'), '₹6,600.00');
      expect(value('ipd-gst'), '₹90.00');
      expect(value('ipd-total'), '₹6,690.00');
      expect(value('ipd-advance'), '₹5,000.00');
      expect(value('ipd-balance'), '₹1,690.00');
      expect(find.byKey(const Key('ipd-settle-note')), findsOneWidget);
      // room days are computed by the server: not voidable
      expect(find.byKey(const Key('ipd-void-chg-1')), findsOneWidget);
      expect(find.byKey(const Key('ipd-line-room-1')), findsOneWidget);
    });

    testWidgets('void requires a reason before anything is sent', (
      tester,
    ) async {
      final t = ipd();
      final graph = await _boot(t);
      await _pump(
        tester,
        graph,
        IpdBillScreen(
          graph: graph,
          access: const BillingAccess(ipdBilling: true, ipdCharge: true),
          admissionId: 'adm-1',
        ),
      );
      await tester.tap(find.byKey(const Key('ipd-void-chg-1')));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const Key('ipd-void-ok')));
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('ipd-void-invalid')), findsOneWidget);
      await tester.enterText(find.byKey(const Key('ipd-void-reason')), 'ab');
      await tester.tap(find.byKey(const Key('ipd-void-ok')));
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('ipd-void-invalid')), findsOneWidget);
      expect(t.calls.where((c) => c.route.contains('/void')), isEmpty);

      await tester.enterText(
        find.byKey(const Key('ipd-void-reason')),
        'Posted to wrong patient',
      );
      await tester.tap(find.byKey(const Key('ipd-void-ok')));
      await tester.pumpAndSettle();
      final call = t.calls.singleWhere(
        (c) => c.route == 'POST /ipd/charges/chg-1/void',
      );
      expect(call.body, {'reason': 'Posted to wrong patient'});
      expect(find.text('Charge voided.'), findsOneWidget);
    });

    testWidgets('post a tariff charge and take an advance (idempotent)', (
      tester,
    ) async {
      final t = ipd();
      final graph = await _boot(t);
      await _pump(
        tester,
        graph,
        IpdBillScreen(
          graph: graph,
          access: const BillingAccess(ipdBilling: true, ipdCharge: true),
          admissionId: 'adm-1',
        ),
      );
      await tester.tap(find.byKey(const Key('ipd-post-charge')));
      await tester.pumpAndSettle();
      expect(
        find.textContaining('General bed'),
        findsNothing,
        reason: 'room days are not posted by hand',
      );
      await tester.enterText(find.byKey(const Key('ipd-charge-qty')), '2');
      await tester.tap(find.byKey(const Key('ipd-charge-ok')));
      await tester.pumpAndSettle();
      final charge = t.calls.singleWhere(
        (c) => c.route == 'POST /ipd/admissions/adm-1/charges',
      );
      expect(charge.body, {'tariff_item_id': 't-visit', 'quantity': 2});
      expect(charge.headers?['Idempotency-Key'], isNotNull);
      expect(find.text('Charge posted.'), findsOneWidget);

      await tester.tap(find.byKey(const Key('ipd-take-advance')));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const Key('ipd-advance-ok')));
      await tester.pumpAndSettle();
      expect(find.text('Enter an amount greater than zero.'), findsOneWidget);
      await tester.enterText(
        find.byKey(const Key('ipd-advance-amount')),
        '2000',
      );
      await tester.tap(find.byKey(const Key('ipd-advance-ok')));
      await tester.pumpAndSettle();
      final dep = t.calls.singleWhere(
        (c) => c.route == 'POST /ipd/admissions/adm-1/deposits',
      );
      expect(dep.body, {'amount': 2000.0, 'method': 'cash', 'reference': ''});
      expect(dep.headers?['Idempotency-Key'], isNotNull);
      expect(find.text('Advance received · Receipt ADV-0003'), findsOneWidget);
    });

    testWidgets(
      'without ipd.charge: no post / void; settled bill is read-only',
      (tester) async {
        final graph = await _boot(ipd(settled: true));
        await _pump(
          tester,
          graph,
          IpdBillScreen(
            graph: graph,
            access: const BillingAccess(ipdBilling: true),
            admissionId: 'adm-1',
          ),
        );
        expect(find.byKey(const Key('ipd-post-charge')), findsNothing);
        expect(find.byKey(const Key('ipd-void-chg-1')), findsNothing);
        expect(find.byKey(const Key('ipd-take-advance')), findsNothing);
        expect(find.text('Settled · Invoice IP-2026-0009'), findsOneWidget);
      },
    );

    testWidgets('running bill renders in Hindi and Marathi', (tester) async {
      final graph = await _boot(ipd());
      for (final (lang, cat, total) in [
        ('hi', 'डॉक्टर विज़िट', 'कुल'),
        ('mr', 'डॉक्टर भेटी', 'एकूण'),
      ]) {
        await graph.settings.setLanguage(lang);
        await _pump(
          tester,
          graph,
          IpdBillScreen(
            key: ValueKey(lang),
            graph: graph,
            access: const BillingAccess(ipdBilling: true),
            admissionId: 'adm-1',
          ),
        );
        expect(find.text(cat), findsOneWidget);
        expect(find.text(total), findsOneWidget);
        expect(
          find.text('₹6,690.00'),
          findsOneWidget,
          reason: 'amounts keep en-IN digits in every language',
        );
      }
    });

    test('lines are grouped in display order; unknown categories → other', () {
      final groups = groupBillLines([
        {'category': 'lab'},
        {'category': 'room'},
        {'category': 'mystery'},
        {'category': 'lab'},
      ]);
      expect(groups.map((g) => g.key), ['room', 'lab', 'other']);
      expect(groups[1].value, hasLength(2));
    });
  });
}
