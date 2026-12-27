/// IPD running bill (M9.2) — online only, every figure from the server.
///
/// Lines are grouped by category (room, doctor visits, services, …). The
/// subtotal, GST, total, advance held and balance are exactly what
/// `GET /ipd/admissions/{id}/bill` returned; the phone never re-computes
/// them. Staff with `ipd.charge` can post a tariff charge or void one (a
/// reason is mandatory and audited server-side); staff with `ipd.billing`
/// can take an advance. Settlement is done on the web billing desk.
library;

import 'package:flutter/material.dart';

import '../api/ipd_billing_api.dart';
import '../api/transport.dart';
import '../app_graph.dart';
import '../auth/billing_access.dart';
import '../l10n/l10n.dart';
import '../sync/outbox.dart';
import '../util/money.dart';
import 'ipd_dialogs.dart';
import 'sync_widgets.dart';

/// Display order of bill categories (the server's category keys).
const List<String> kIpdCategories = [
  'room',
  'doctor_visit',
  'service',
  'procedure',
  'nursing',
  'lab',
  'pharmacy',
  'consumable',
  'other',
];

/// Tariff categories that can be posted by hand (room days are computed
/// by the server; pharmacy comes from dispensing).
const Set<String> kIpdPostable = {
  'doctor_visit',
  'service',
  'procedure',
  'nursing',
  'lab',
  'consumable',
  'other',
};

String ipdCategoryLabel(AppLocalizations l, String category) =>
    switch (category) {
      'room' => l.ipdCatRoom,
      'doctor_visit' => l.ipdCatDoctorVisit,
      'service' => l.ipdCatService,
      'procedure' => l.ipdCatProcedure,
      'nursing' => l.ipdCatNursing,
      'lab' => l.ipdCatLab,
      'pharmacy' => l.ipdCatPharmacy,
      'consumable' => l.ipdCatConsumable,
      _ => l.ipdCatOther,
    };

/// Bill lines grouped by category in display order (unknown categories
/// fall under "other"). Pure, so it is unit-testable.
List<MapEntry<String, List<Map<String, dynamic>>>> groupBillLines(
  List<Map<String, dynamic>> lines,
) {
  final groups = <String, List<Map<String, dynamic>>>{};
  for (final line in lines) {
    final raw = '${line['category']}';
    final cat = kIpdCategories.contains(raw) ? raw : 'other';
    groups.putIfAbsent(cat, () => []).add(line);
  }
  return [
    for (final c in kIpdCategories)
      if (groups[c] != null) MapEntry(c, groups[c]!),
  ];
}

class IpdBillScreen extends StatefulWidget {
  const IpdBillScreen({
    super.key,
    required this.graph,
    required this.access,
    required this.admissionId,
    this.embedded = false,
  });

  final AppGraph graph;
  final BillingAccess access;
  final String admissionId;

  /// Shown inside the tablet worklist: no back button of its own.
  final bool embedded;

  @override
  State<IpdBillScreen> createState() => _IpdBillScreenState();
}

class _IpdBillScreenState extends State<IpdBillScreen> {
  Map<String, dynamic>? _bill;
  bool _offline = false;
  String? _error;
  String? _notice;

  AppGraph get graph => widget.graph;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final bill = await graph.client.ipdBill(widget.admissionId);
      if (!mounted) return;
      setState(() {
        _bill = bill;
        _offline = false;
      });
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.readable);
    } catch (_) {
      if (mounted) setState(() => _offline = true);
    }
  }

  String _message(Object err) =>
      err is ApiException ? err.readable : context.l10n.needsConnectionTitle;

  Future<void> _run(Future<String> Function() action) async {
    try {
      final notice = await action();
      if (!mounted) return;
      setState(() {
        _notice = notice;
        _error = null;
      });
      await _load();
    } catch (err) {
      if (mounted) {
        setState(() {
          _error = _message(err);
          _notice = null;
        });
      }
    }
  }

  // --- post a charge ------------------------------------------------------
  Future<void> _postCharge() async {
    final l = context.l10n;
    List<Map<String, dynamic>> tariff;
    try {
      tariff = (await graph.client.ipdTariff())
          .where(
            (t) =>
                t['is_active'] != false && kIpdPostable.contains(t['category']),
          )
          .toList();
    } catch (err) {
      if (mounted) setState(() => _error = _message(err));
      return;
    }
    if (!mounted) return;
    if (tariff.isEmpty) {
      setState(() => _error = l.ipdTariffEmpty);
      return;
    }
    final entry = await showChargeDialog(context, tariff);
    if (entry == null) return;
    await _run(() async {
      await graph.client.postIpdCharge(
        admissionId: widget.admissionId,
        tariffItemId: entry.tariffItemId,
        quantity: entry.quantity,
        idempotencyKey: Outbox.newId(),
      );
      return l.ipdChargePosted;
    });
  }

  // --- void a charge ------------------------------------------------------
  Future<void> _voidCharge(Map<String, dynamic> line) async {
    final l = context.l10n;
    final reason = await showVoidDialog(
      context,
      '${line['description'] ?? ''} · ${rupees(line['amount'])}',
    );
    if (reason == null || reason.trim().length < kVoidReasonMin) return;
    await _run(() async {
      await graph.client.voidIpdCharge('${line['charge_id']}', reason.trim());
      return l.ipdVoided;
    });
  }

  // --- take an advance ----------------------------------------------------
  Future<void> _takeAdvance() async {
    final l = context.l10n;
    final entry = await showAdvanceDialog(context);
    if (entry == null) return;
    await _run(() async {
      final out = await graph.client.takeIpdDeposit(
        admissionId: widget.admissionId,
        amount: entry.amount,
        method: entry.method,
        reference: entry.reference,
        idempotencyKey: Outbox.newId(),
      );
      return l.ipdAdvanceTaken('${out['receipt_number'] ?? ''}');
    });
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final bill = _bill;
    return Scaffold(
      appBar: AppBar(
        automaticallyImplyLeading: !widget.embedded,
        title: Text(l.ipdBillTitle),
        actions: [
          IconButton(
            key: const Key('ipd-bill-refresh'),
            tooltip: l.refresh,
            onPressed: _load,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: _offline
          ? ListView(children: [NeedsConnectionPanel(onRetry: _load)])
          : bill == null
          ? Center(
              child: _error == null
                  ? const CircularProgressIndicator()
                  : Text(_error!, key: const Key('ipd-bill-error')),
            )
          : _body(context, bill),
    );
  }

  Widget _body(BuildContext context, Map<String, dynamic> bill) {
    final l = context.l10n;
    final theme = Theme.of(context);
    final settled = bill['settled'] == true;
    final lines = bill['lines'] is List
        ? (bill['lines'] as List).whereType<Map<String, dynamic>>().toList()
        : <Map<String, dynamic>>[];
    final unpriced = bill['unpriced_wards'] is List
        ? (bill['unpriced_wards'] as List).map((e) => '$e').toList()
        : const <String>[];
    final canCharge = widget.access.ipdCharge && !settled;
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Text(
          '${bill['patient_name'] ?? ''} · ${bill['patient_uhid'] ?? ''}',
          style: theme.textTheme.titleMedium,
        ),
        Text(
          '${l.ipdBedDays((bill['bed_days'] as num? ?? 0).toInt())}'
          ' · ${bill['status'] == 'admitted' ? l.ipdStatusAdmitted : l.ipdStatusDischarged}',
        ),
        if (bill['configured'] == false)
          _banner(context, l.ipdNotConfigured, const Key('ipd-not-configured')),
        if (unpriced.isNotEmpty)
          _banner(
            context,
            l.ipdUnpricedWards(unpriced.join(', ')),
            const Key('ipd-unpriced'),
          ),
        const SizedBox(height: 8),
        for (final group in groupBillLines(lines)) ...[
          Padding(
            padding: const EdgeInsets.only(top: 12, bottom: 4),
            child: Text(
              ipdCategoryLabel(l, group.key),
              key: Key('ipd-cat-${group.key}'),
              style: theme.textTheme.titleSmall,
            ),
          ),
          for (final line in group.value) _line(context, line, canCharge),
        ],
        const Divider(height: 24),
        _total(l.ipdSubtotal, bill['subtotal'], const Key('ipd-subtotal')),
        if (asAmount(bill['discount']) > 0)
          _total(l.ipdDiscount, bill['discount'], const Key('ipd-discount')),
        _total(l.ipdGst, bill['tax_total'], const Key('ipd-gst')),
        _total(l.ipdTotal, bill['total'], const Key('ipd-total'), bold: true),
        if (!settled) ...[
          _total(l.ipdAdvanceHeld, bill['deposits'], const Key('ipd-advance')),
          _total(
            l.ipdBalance,
            bill['balance'],
            const Key('ipd-balance'),
            bold: true,
          ),
        ] else ...[
          Padding(
            padding: const EdgeInsets.only(top: 4),
            child: Text(
              l.ipdSettledInvoice('${bill['invoice_number'] ?? ''}'),
              key: const Key('ipd-settled'),
            ),
          ),
          _total(l.ipdAmountPaid, bill['amount_paid'], const Key('ipd-paid')),
          _total(
            l.ipdBalanceDue,
            bill['balance_due'],
            const Key('ipd-balance-due'),
            bold: true,
          ),
        ],
        const SizedBox(height: 12),
        if (!settled)
          Wrap(
            spacing: 8,
            children: [
              if (canCharge)
                OnlineOnlyButton(
                  key: const Key('ipd-post-charge'),
                  network: graph.network,
                  icon: Icons.add_card_outlined,
                  label: l.ipdPostCharge,
                  onPressed: _postCharge,
                ),
              if (widget.access.ipdBilling)
                OnlineOnlyButton(
                  key: const Key('ipd-take-advance'),
                  network: graph.network,
                  icon: Icons.savings_outlined,
                  label: l.ipdTakeAdvance,
                  onPressed: _takeAdvance,
                ),
            ],
          ),
        if (_notice != null)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Text(_notice!, key: const Key('ipd-notice')),
          ),
        if (_error != null)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Text(
              _error!,
              key: const Key('ipd-action-error'),
              style: TextStyle(color: theme.colorScheme.error),
            ),
          ),
        const SizedBox(height: 12),
        Text(
          l.ipdSettleOnWeb,
          key: const Key('ipd-settle-note'),
          style: theme.textTheme.bodySmall,
        ),
      ],
    );
  }

  Widget _banner(BuildContext context, String text, Key key) => Card(
    key: key,
    color: Theme.of(context).colorScheme.errorContainer,
    child: Padding(padding: const EdgeInsets.all(8), child: Text(text)),
  );

  Widget _line(
    BuildContext context,
    Map<String, dynamic> line,
    bool canCharge,
  ) {
    final l = context.l10n;
    final chargeId = line['charge_id'];
    final tags = <String>[
      l.phLineSummary(
        '${line['quantity']}',
        rupees(line['unit_rate']),
        rupees(line['amount']),
      ),
      l.ipdGstRate('${line['gst_rate']}'),
      if (line['included_in_package'] == true) l.ipdInPackage,
    ];
    return ListTile(
      key: Key('ipd-line-${line['key']}'),
      dense: true,
      contentPadding: EdgeInsets.zero,
      title: Text('${line['description'] ?? ''}'),
      subtitle: Text(tags.join(' · ')),
      trailing: canCharge && chargeId != null
          ? IconButton(
              key: Key('ipd-void-$chargeId'),
              tooltip: l.ipdVoidCharge,
              icon: const Icon(Icons.block_outlined),
              onPressed: () => _voidCharge(line),
            )
          : null,
    );
  }

  Widget _total(String label, Object? value, Key key, {bool bold = false}) {
    final style = bold ? const TextStyle(fontWeight: FontWeight.bold) : null;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 2),
      child: Row(
        children: [
          Expanded(child: Text(label, style: style)),
          Text(rupees(value), key: key, style: style),
        ],
      ),
    );
  }
}
