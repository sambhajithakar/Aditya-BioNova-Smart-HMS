/// Pharmacy sales list + invoice detail (online only, server figures).
///
/// Returns and cancellations need the batch-level return form and stay on
/// the web pharmacy desk.
library;

import 'package:flutter/material.dart';

import '../api/pharmacy_api.dart';
import '../api/transport.dart';
import '../app_graph.dart';
import '../l10n/l10n.dart';
import '../util/money.dart';
import 'sync_widgets.dart';

class PharmacySalesScreen extends StatefulWidget {
  const PharmacySalesScreen({super.key, required this.graph});

  final AppGraph graph;

  @override
  State<PharmacySalesScreen> createState() => _PharmacySalesScreenState();
}

class _PharmacySalesScreenState extends State<PharmacySalesScreen> {
  List<Map<String, dynamic>>? _rows;
  bool _offline = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final page = await widget.graph.client.listSales();
      final items = page['items'];
      if (!mounted) return;
      setState(() {
        _rows = items is List
            ? items.whereType<Map<String, dynamic>>().toList()
            : const [];
        _offline = false;
        _error = null;
      });
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.readable);
    } catch (_) {
      if (mounted) setState(() => _offline = true);
    }
  }

  Future<void> _open(Map<String, dynamic> row) async {
    final l = context.l10n;
    Map<String, dynamic> sale;
    try {
      sale = await widget.graph.client.getSale('${row['id']}');
    } catch (err) {
      if (mounted) {
        setState(
          () => _error = err is ApiException
              ? err.readable
              : l.needsConnectionTitle,
        );
      }
      return;
    }
    if (!mounted) return;
    final inv = sale['invoice'] is Map ? sale['invoice'] as Map : const {};
    final lines = sale['lines'] is List ? sale['lines'] as List : const [];
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      builder: (ctx) => SafeArea(
        child: ListView(
          key: const Key('ph-sale-detail'),
          shrinkWrap: true,
          padding: const EdgeInsets.all(16),
          children: [
            Text(
              '${inv['invoice_number'] ?? ''}',
              style: Theme.of(ctx).textTheme.titleMedium,
            ),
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
              style: Theme.of(ctx).textTheme.titleMedium,
            ),
            Text(l.phSaleTax(rupees(inv['tax_total']))),
            Text(l.phSalePaid(rupees(inv['amount_paid']))),
            if (asAmount(inv['credited_total']) > 0)
              Text(l.phCredited(rupees(inv['credited_total']))),
            const SizedBox(height: 8),
            Text(l.phReturnsOnWeb, style: Theme.of(ctx).textTheme.bodySmall),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final rows = _rows;
    return Scaffold(
      appBar: AppBar(
        title: Text(l.phSalesTitle),
        actions: [
          IconButton(
            key: const Key('ph-sales-refresh'),
            tooltip: l.refresh,
            onPressed: _load,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: _offline
          ? ListView(children: [NeedsConnectionPanel(onRetry: _load)])
          : rows == null
          ? Center(
              child: _error == null
                  ? const CircularProgressIndicator()
                  : Text(_error!, key: const Key('ph-sales-error')),
            )
          : rows.isEmpty
          ? Center(child: Text(l.phSalesEmpty))
          : ListView.builder(
              itemCount: rows.length,
              itemBuilder: (_, i) {
                final r = rows[i];
                final customer = '${r['customer'] ?? ''}'.trim();
                return ListTile(
                  key: Key('ph-sale-${r['id']}'),
                  title: Text('${r['invoice_number'] ?? ''}'),
                  subtitle: Text(
                    '${customer.isEmpty ? l.phWalkIn : customer} · '
                    '${r['status'] ?? ''}',
                  ),
                  trailing: Text(rupees(r['total'])),
                  onTap: () => _open(r),
                );
              },
            ),
    );
  }
}
