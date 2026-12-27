/// Pharmacy counter sale (walk-in, M9.1) — online only.
///
/// Search a medicine, add it with a quantity (never more than the server
/// reports in stock), choose cash / UPI / card and complete the sale. The
/// running figure on screen is only an **estimate** from the server's
/// GST-inclusive unit prices; the server allocates batches (FEFO), applies
/// any round-off, splits GST and issues the tax invoice, and the screen
/// then shows the server's invoice number and totals.
///
/// One `Idempotency-Key` per cart: a retry after a dropped connection
/// replays the same sale instead of billing twice; editing the cart makes
/// it a new sale (new key). Prescription and patient-linked dispensing
/// stay on the web pharmacy desk.
library;

import 'package:flutter/material.dart';

import '../api/pharmacy_api.dart';
import '../api/transport.dart';
import '../app_graph.dart';
import '../l10n/l10n.dart';
import '../sync/outbox.dart';
import '../util/money.dart';
import 'sync_widgets.dart';

/// Schedules the server may refuse to sell without a signed prescription.
const Set<String> kRxSchedules = {'h', 'h1', 'x'};

/// Payment methods the server accepts for a counter sale.
const List<String> kSaleMethods = ['cash', 'upi', 'card'];

class CartLine {
  CartLine({
    required this.drugId,
    required this.name,
    required this.onHand,
    required this.schedule,
    this.unitPrice,
    this.mrp,
    this.quantity = 1,
  });

  final String drugId;
  final String name;
  final int onHand;
  final String schedule;

  /// Server-resolved GST-inclusive price of the first sellable batch.
  final double? unitPrice;
  final double? mrp;
  int quantity;
}

/// Estimate shown before saving: Σ quantity × server unit price, rounded
/// down to the rupee when the server's setting says so. Null when a line
/// has no server price. Never used as the final bill.
double? estimateSale(List<CartLine> lines, {bool roundToRupee = false}) {
  if (lines.any((l) => l.unitPrice == null)) return null;
  final paise = lines.fold<int>(
    0,
    (s, l) => s + (l.quantity * l.unitPrice! * 100).round(),
  );
  final total = paise / 100;
  return roundToRupee ? total.floorToDouble() : total;
}

class PharmacySaleScreen extends StatefulWidget {
  const PharmacySaleScreen({super.key, required this.graph});

  final AppGraph graph;

  @override
  State<PharmacySaleScreen> createState() => _PharmacySaleScreenState();
}

class _PharmacySaleScreenState extends State<PharmacySaleScreen> {
  final _query = TextEditingController();
  final _customer = TextEditingController();
  List<Map<String, dynamic>> _results = const [];
  final List<CartLine> _lines = [];
  String _method = 'cash';
  bool _roundToRupee = false;
  bool _busy = false;
  String? _error;
  String? _saleKey;
  Map<String, dynamic>? _sale;

  AppGraph get graph => widget.graph;

  String? get _branchId => graph.directory.branches.isNotEmpty
      ? graph.directory.branches.first['id'] as String?
      : null;

  @override
  void initState() {
    super.initState();
    _loadSettings();
  }

  @override
  void dispose() {
    _query.dispose();
    _customer.dispose();
    super.dispose();
  }

  Future<void> _loadSettings() async {
    try {
      final s = await graph.client.pharmacySettings();
      if (mounted) setState(() => _roundToRupee = s['round_to_rupee'] == true);
    } catch (_) {
      // Offline or older server: the estimate is simply not rounded.
    }
  }

  /// Any change to the cart makes it a different sale: new key.
  void _cartChanged() => _saleKey = null;

  Future<void> _search(String q) async {
    if (q.trim().length < 2) {
      setState(() => _results = const []);
      return;
    }
    try {
      final rows = await graph.client.searchProducts(
        q.trim(),
        branchId: _branchId,
      );
      if (mounted && _query.text == q) setState(() => _results = rows);
    } catch (err) {
      if (mounted) setState(() => _error = _message(err));
    }
  }

  Future<void> _add(Map<String, dynamic> product) async {
    final l = context.l10n;
    final drugId = '${product['drug_id']}';
    final name = '${product['generic_name'] ?? ''}';
    _query.clear();
    setState(() => _results = const []);
    if (_lines.any((x) => x.drugId == drugId)) return;
    final onHand = (product['on_hand'] as num?)?.toInt() ?? 0;
    if (onHand <= 0) {
      setState(() => _error = l.phOutOfStockNamed(name));
      return;
    }
    double? price;
    double? mrp;
    var stock = onHand;
    try {
      // The product's sellable batches, with the server's unit price.
      final page = await graph.client.listBatches(drugId, branchId: _branchId);
      final items = page['items'];
      if (items is List && items.isNotEmpty && items.first is Map) {
        final batch = '${(items.first as Map)['batch_number']}';
        final found = await graph.client.lookupProduct(
          batch,
          branchId: _branchId,
        );
        final batches = found['batches'];
        if (batches is List && batches.isNotEmpty) {
          final first = batches.first as Map;
          price = (first['unit_price'] as num?)?.toDouble();
          mrp = (first['mrp'] as num?)?.toDouble();
          stock = batches.fold<int>(
            0,
            (s, b) => s + ((b as Map)['quantity_on_hand'] as num? ?? 0).toInt(),
          );
        }
      }
    } catch (_) {
      // Added unpriced: the server prices it (or refuses) at sale time.
    }
    if (!mounted) return;
    setState(() {
      _error = null;
      _cartChanged();
      _lines.add(
        CartLine(
          drugId: drugId,
          name: name,
          onHand: stock,
          schedule: '${product['schedule'] ?? 'otc'}'.toLowerCase(),
          unitPrice: price,
          mrp: mrp,
        ),
      );
    });
  }

  void _setQuantity(CartLine line, String text) {
    final q = int.tryParse(text.trim());
    if (q == null || q < 1) return;
    setState(() {
      line.quantity = q;
      _cartChanged();
    });
  }

  String _message(Object err) =>
      err is ApiException ? err.readable : context.l10n.needsConnectionTitle;

  Future<void> _submit() async {
    final l = context.l10n;
    final branchId = _branchId;
    if (_lines.isEmpty) {
      setState(() => _error = l.phEmptyCart);
      return;
    }
    if (branchId == null) {
      setState(() => _error = l.phNoBranch);
      return;
    }
    for (final line in _lines) {
      if (line.quantity > line.onHand) {
        setState(() => _error = l.phQtyExceedsStock(line.onHand, line.name));
        return;
      }
    }
    final estimate = estimateSale(_lines, roundToRupee: _roundToRupee);
    final key = _saleKey ??= Outbox.newId();
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final sale = await graph.client.createSale({
        'branch_id': branchId,
        'customer_name': _customer.text.trim(),
        'items': [
          for (final line in _lines)
            {'drug_id': line.drugId, 'quantity': line.quantity},
        ],
        'discount': 0,
        'payments': [
          if (estimate != null && estimate > 0)
            {'method': _method, 'amount': estimate},
        ],
      }, idempotencyKey: key);
      if (!mounted) return;
      setState(() {
        _sale = sale;
        _saleKey = null;
      });
    } catch (err) {
      // The key is kept: retrying the same cart replays the same sale.
      if (mounted) setState(() => _error = _message(err));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _newSale() => setState(() {
    _sale = null;
    _lines.clear();
    _customer.clear();
    _saleKey = null;
    _error = null;
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    return Scaffold(
      appBar: AppBar(title: Text(l.phSaleTitle)),
      body: _sale != null ? _receipt(context, _sale!) : _cart(context),
    );
  }

  Widget _cart(BuildContext context) {
    final l = context.l10n;
    final estimate = estimateSale(_lines, roundToRupee: _roundToRupee);
    final needsRx = _lines.any((x) => kRxSchedules.contains(x.schedule));
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        TextField(
          key: const Key('ph-search'),
          controller: _query,
          decoration: InputDecoration(
            labelText: l.phSearchProduct,
            prefixIcon: const Icon(Icons.search),
          ),
          onChanged: _search,
        ),
        for (final p in _results)
          ListTile(
            key: Key('ph-result-${p['drug_id']}'),
            title: Text('${p['generic_name'] ?? ''}'),
            subtitle: Text(
              ((p['on_hand'] as num?) ?? 0) > 0
                  ? l.phInStock(((p['on_hand'] as num?) ?? 0).toInt())
                  : l.phOutOfStock,
            ),
            trailing: const Icon(Icons.add_circle_outline),
            onTap: () => _add(p),
          ),
        const SizedBox(height: 8),
        for (final line in _lines) _lineCard(context, line),
        const SizedBox(height: 8),
        TextField(
          key: const Key('ph-customer'),
          controller: _customer,
          decoration: InputDecoration(labelText: l.phCustomerName),
        ),
        const SizedBox(height: 12),
        Text(l.phPaymentMethod, style: Theme.of(context).textTheme.labelLarge),
        Wrap(
          spacing: 8,
          children: [
            for (final m in kSaleMethods)
              ChoiceChip(
                key: Key('ph-method-$m'),
                label: Text(m.toUpperCase()),
                selected: _method == m,
                onSelected: (_) => setState(() => _method = m),
              ),
          ],
        ),
        const SizedBox(height: 12),
        Text(
          l.phEstimate(estimate == null ? '—' : rupees(estimate)),
          key: const Key('ph-estimate'),
          style: Theme.of(context).textTheme.titleMedium,
        ),
        Text(l.phEstimateNote, style: Theme.of(context).textTheme.bodySmall),
        if (needsRx)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Text(l.phNeedsRxNote, key: const Key('ph-rx-note')),
          ),
        const SizedBox(height: 12),
        OnlineOnlyButton(
          key: const Key('ph-submit'),
          network: graph.network,
          filled: true,
          icon: Icons.point_of_sale_outlined,
          label: l.phSubmitSale,
          onPressed: _busy ? null : _submit,
        ),
        if (_error != null)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Text(
              _error!,
              key: const Key('ph-error'),
              style: TextStyle(color: Theme.of(context).colorScheme.error),
            ),
          ),
      ],
    );
  }

  Widget _lineCard(BuildContext context, CartLine line) {
    final l = context.l10n;
    return Card(
      key: Key('ph-line-${line.drugId}'),
      child: Padding(
        padding: const EdgeInsets.all(8),
        child: Row(
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    line.name,
                    style: Theme.of(context).textTheme.titleSmall,
                  ),
                  Text(
                    [
                      l.phInStock(line.onHand),
                      if (line.mrp != null) l.phMrp(rupees(line.mrp)),
                      if (line.unitPrice == null) l.phNoPrice,
                    ].join(' · '),
                  ),
                ],
              ),
            ),
            SizedBox(
              width: 64,
              child: TextFormField(
                key: Key('ph-qty-${line.drugId}'),
                initialValue: '${line.quantity}',
                keyboardType: TextInputType.number,
                decoration: InputDecoration(labelText: l.phQuantity),
                onChanged: (v) => _setQuantity(line, v),
              ),
            ),
            IconButton(
              key: Key('ph-remove-${line.drugId}'),
              tooltip: l.phRemoveLine,
              icon: const Icon(Icons.delete_outline),
              onPressed: () => setState(() {
                _lines.remove(line);
                _cartChanged();
              }),
            ),
          ],
        ),
      ),
    );
  }

  Widget _receipt(BuildContext context, Map<String, dynamic> sale) {
    final l = context.l10n;
    final inv = sale['invoice'] is Map<String, dynamic>
        ? sale['invoice'] as Map<String, dynamic>
        : const <String, dynamic>{};
    final lines = sale['lines'] is List ? sale['lines'] as List : const [];
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Text(
          l.phSaleDone('${inv['invoice_number'] ?? ''}'),
          key: const Key('ph-sale-done'),
          style: Theme.of(context).textTheme.titleMedium,
        ),
        const SizedBox(height: 8),
        for (final raw in lines.whereType<Map>())
          ListTile(
            dense: true,
            title: Text('${raw['generic_name'] ?? ''}'),
            subtitle: Text(
              l.phBatch(
                '${raw['batch_number'] ?? ''}',
                '${raw['expiry_date'] ?? ''}',
              ),
            ),
            trailing: Text(
              l.phLineSummary(
                '${raw['quantity']}',
                rupees(raw['unit_price']),
                rupees(raw['line_total']),
              ),
            ),
          ),
        const Divider(),
        Text(
          l.phSaleTotal(rupees(inv['total'])),
          key: const Key('ph-sale-total'),
          style: Theme.of(context).textTheme.titleLarge,
        ),
        Text(
          l.phSaleTax(rupees(inv['tax_total'])),
          key: const Key('ph-sale-tax'),
        ),
        Text(l.phSalePaid(rupees(inv['amount_paid']))),
        const SizedBox(height: 16),
        FilledButton.icon(
          key: const Key('ph-new-sale'),
          onPressed: _newSale,
          icon: const Icon(Icons.add_shopping_cart_outlined),
          label: Text(l.phNewSale),
        ),
      ],
    );
  }
}
