/// IPD billing worklist (M9.2): stays that are admitted, discharged and
/// waiting for settlement, or settled. Online only.
library;

import 'package:flutter/material.dart';

import '../api/ipd_billing_api.dart';
import '../api/transport.dart';
import '../app_graph.dart';
import '../auth/billing_access.dart';
import '../l10n/l10n.dart';
import '../util/money.dart';
import 'ipd_bill_screen.dart';
import 'sync_widgets.dart';

String ipdFilterLabel(AppLocalizations l, String filter) => switch (filter) {
  'admitted' => l.ipdFilterAdmitted,
  'to_settle' => l.ipdFilterToSettle,
  _ => l.ipdFilterSettled,
};

String ipdStatusLabel(AppLocalizations l, String status) =>
    status == 'admitted' ? l.ipdStatusAdmitted : l.ipdStatusDischarged;

class IpdWorklistScreen extends StatefulWidget {
  const IpdWorklistScreen({
    super.key,
    required this.graph,
    required this.access,
  });

  final AppGraph graph;
  final BillingAccess access;

  @override
  State<IpdWorklistScreen> createState() => _IpdWorklistScreenState();
}

class _IpdWorklistScreenState extends State<IpdWorklistScreen> {
  String _filter = kIpdWorklistFilters.first;
  List<Map<String, dynamic>>? _rows;
  bool _offline = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final filter = _filter;
    setState(() {
      _rows = null;
      _error = null;
    });
    try {
      final rows = await widget.graph.client.ipdWorklist(filter);
      if (!mounted || filter != _filter) return;
      setState(() {
        _rows = rows;
        _offline = false;
      });
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.readable);
    } catch (_) {
      if (mounted) setState(() => _offline = true);
    }
  }

  Future<void> _open(Map<String, dynamic> row) async {
    await Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => IpdBillScreen(
          graph: widget.graph,
          access: widget.access,
          admissionId: '${row['admission_id']}',
        ),
      ),
    );
    if (mounted) await _load();
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final rows = _rows;
    return Scaffold(
      appBar: AppBar(
        title: Text(l.ipdWorklistTitle),
        actions: [
          IconButton(
            key: const Key('ipd-refresh'),
            tooltip: l.refresh,
            onPressed: _load,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.all(8),
            child: Wrap(
              spacing: 8,
              children: [
                for (final f in kIpdWorklistFilters)
                  ChoiceChip(
                    key: Key('ipd-filter-$f'),
                    label: Text(ipdFilterLabel(l, f)),
                    selected: _filter == f,
                    onSelected: (_) {
                      setState(() => _filter = f);
                      _load();
                    },
                  ),
              ],
            ),
          ),
          Expanded(
            child: _offline
                ? ListView(children: [NeedsConnectionPanel(onRetry: _load)])
                : _error != null
                ? Center(child: Text(_error!, key: const Key('ipd-error')))
                : rows == null
                ? const Center(child: CircularProgressIndicator())
                : rows.isEmpty
                ? Center(child: Text(l.ipdWorklistEmpty))
                : ListView.builder(
                    itemCount: rows.length,
                    itemBuilder: (_, i) => _tile(l, rows[i]),
                  ),
          ),
        ],
      ),
    );
  }

  Widget _tile(AppLocalizations l, Map<String, dynamic> r) {
    final settled = r['invoice_number'] != null;
    return ListTile(
      key: Key('ipd-row-${r['admission_id']}'),
      title: Text('${r['patient_name'] ?? ''} · ${r['patient_uhid'] ?? ''}'),
      subtitle: Text(
        '${l.ipdWardBed('${r['ward'] ?? ''}', '${r['bed'] ?? ''}')}'
        ' · ${ipdStatusLabel(l, '${r['status']}')}'
        '${settled ? ' · ${r['invoice_number']}' : ''}',
      ),
      trailing: settled && r['balance_due'] != null
          ? Text(rupees(r['balance_due']))
          : const Icon(Icons.chevron_right),
      onTap: () => _open(r),
    );
  }
}
