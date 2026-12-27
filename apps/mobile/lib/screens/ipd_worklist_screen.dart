/// IPD worklist. Online only.
///
/// * **Billing desk** (`ipd.billing`, M9.2): stays that are admitted,
///   discharged and waiting for settlement, or settled; a row opens the
///   running bill, and — with `nursing.read` — a chart button opens the
///   nursing chart.
/// * **Ward list for nursing staff** (`nursing.read` + `bed.read`, no
///   `ipd.billing`): admitted patients from `GET /ipd/admissions`; a row
///   opens the nursing chart (MAR, intake / output).
///
/// Tablets (≥ 840 dp): the list and the selected running bill / nursing
/// chart side by side; phones push the detail page as before.
library;

import 'package:flutter/material.dart';

import '../api/ipd_billing_api.dart';
import '../api/nursing_api.dart';
import '../api/transport.dart';
import '../app_graph.dart';
import '../auth/billing_access.dart';
import '../auth/clinical_access.dart';
import '../l10n/l10n.dart';
import '../util/money.dart';
import 'ipd_bill_screen.dart';
import 'master_detail.dart';
import 'nursing_chart_screen.dart';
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
    this.clinical = ClinicalAccess.none,
  });

  final AppGraph graph;
  final BillingAccess access;

  /// Nursing chart access (MAR / intake-output).
  final ClinicalAccess clinical;

  /// Without the billing desk the list is the nursing ward list.
  bool get nursingMode => !access.ipdBilling;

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
      final rows = widget.nursingMode
          ? [
              for (final a in await widget.graph.client.ipdAdmissions())
                {
                  'admission_id': a['id'],
                  'patient_name': a['patient_full_name'],
                  'patient_uhid': a['patient_uhid'],
                  'status': a['status'],
                  'admitted_at': a['admitted_at'],
                },
            ]
          : await widget.graph.client.ipdWorklist(filter);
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

  /// Detail pane (wide layout only): the admission and whether the
  /// nursing chart (true) or the running bill (false) is shown.
  ({Map<String, dynamic> row, bool chart})? _selected;
  bool _wide = false;

  Future<void> _open(Map<String, dynamic> row) async {
    if (widget.nursingMode) return _openChart(row);
    if (_wide) {
      setState(() => _selected = (row: row, chart: false));
      return;
    }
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

  Future<void> _openChart(Map<String, dynamic> row) async {
    if (_wide) {
      setState(() => _selected = (row: row, chart: true));
      return;
    }
    await Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => NursingChartScreen(
          graph: widget.graph,
          access: widget.clinical,
          admissionId: '${row['admission_id']}',
          title: '${row['patient_name'] ?? ''} · ${row['patient_uhid'] ?? ''}',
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
        title: Text(
          widget.nursingMode ? l.ipdWardListTitle : l.ipdWorklistTitle,
        ),
        actions: [
          IconButton(
            key: const Key('ipd-refresh'),
            tooltip: l.refresh,
            onPressed: _load,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: LayoutBuilder(
        builder: (context, constraints) {
          _wide = isWideLayout(constraints);
          final list = _listPane(l, rows);
          return _wide ? MasterDetail(master: list, detail: _detail(l)) : list;
        },
      ),
    );
  }

  Widget _detail(AppLocalizations l) {
    final selected = _selected;
    if (selected == null) {
      return DetailPlaceholder(
        text: l.ipdSelectAdmission,
        icon: Icons.bed_outlined,
      );
    }
    final id = '${selected.row['admission_id']}';
    return selected.chart
        ? NursingChartScreen(
            key: ValueKey('ipd-detail-chart-$id'),
            graph: widget.graph,
            access: widget.clinical,
            admissionId: id,
            title:
                '${selected.row['patient_name'] ?? ''} · '
                '${selected.row['patient_uhid'] ?? ''}',
            embedded: true,
          )
        : IpdBillScreen(
            key: ValueKey('ipd-detail-bill-$id'),
            graph: widget.graph,
            access: widget.access,
            admissionId: id,
            embedded: true,
          );
  }

  Widget _listPane(AppLocalizations l, List<Map<String, dynamic>>? rows) {
    return Column(
      children: [
        if (!widget.nursingMode)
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
    );
  }

  bool _isSelected(Map<String, dynamic> r) =>
      _wide && _selected?.row['admission_id'] == r['admission_id'];

  Widget _tile(AppLocalizations l, Map<String, dynamic> r) {
    if (widget.nursingMode) {
      return ListTile(
        key: Key('ipd-row-${r['admission_id']}'),
        selected: _isSelected(r),
        title: Text('${r['patient_name'] ?? ''} · ${r['patient_uhid'] ?? ''}'),
        subtitle: Text(ipdStatusLabel(l, '${r['status']}')),
        trailing: const Icon(Icons.monitor_heart_outlined),
        onTap: () => _open(r),
      );
    }
    final settled = r['invoice_number'] != null;
    return ListTile(
      key: Key('ipd-row-${r['admission_id']}'),
      selected: _isSelected(r),
      title: Text('${r['patient_name'] ?? ''} · ${r['patient_uhid'] ?? ''}'),
      subtitle: Text(
        '${l.ipdWardBed('${r['ward'] ?? ''}', '${r['bed'] ?? ''}')}'
        ' · ${ipdStatusLabel(l, '${r['status']}')}'
        '${settled ? ' · ${r['invoice_number']}' : ''}',
      ),
      trailing: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (settled && r['balance_due'] != null)
            Text(rupees(r['balance_due']))
          else
            const Icon(Icons.chevron_right),
          if (widget.clinical.nursingRead)
            IconButton(
              key: Key('ipd-nursing-${r['admission_id']}'),
              tooltip: l.nursingChartTitle,
              icon: const Icon(Icons.monitor_heart_outlined),
              onPressed: () => _openChart(r),
            ),
        ],
      ),
      onTap: () => _open(r),
    );
  }
}
