/// Nursing chart (M9.5 on Android): the MAR and intake / output of one
/// admission. Online only; every order, record and total is the server's.
///
/// * **MAR** — the doctor's orders (written on the web) with the doses
///   recorded so far. "Record dose" (`mar.administer`) asks for the outcome
///   — given / held / refused / missed, chosen explicitly — and, unless the
///   dose was given, a reason of at least 3 characters. The record is sent
///   with an `Idempotency-Key`; if the answer is lost, "Retry" sends the
///   SAME record with the SAME key, so the server replays the first record
///   instead of charting a second dose.
/// * **Intake / output** — the server's daily totals and balance, and
///   "Add entry" (`nursing.write`).
library;

import 'package:flutter/material.dart';

import '../api/nursing_api.dart';
import '../api/transport.dart';
import '../app_graph.dart';
import '../auth/clinical_access.dart';
import '../l10n/l10n.dart';
import '../sync/outbox.dart';
import 'sync_widgets.dart';

typedef DoseEntry = ({String outcome, String doseGiven, String note});
typedef IoEntry = ({String kind, String route, int volumeMl, String note});

/// A dose record sent but not confirmed: retried with the same key.
class PendingDose {
  PendingDose(this.orderId, this.entry, this.key);

  final String orderId;
  final DoseEntry entry;
  final String key;
}

String marOutcomeLabel(AppLocalizations l, String outcome) => switch (outcome) {
  'given' => l.marGiven,
  'held' => l.marHeld,
  'refused' => l.marRefused,
  'missed' => l.marMissed,
  _ => outcome,
};

String ioRouteLabel(AppLocalizations l, String route) => switch (route) {
  'oral' => l.ioRouteOral,
  'iv' => l.ioRouteIv,
  'ng' => l.ioRouteNg,
  'blood' => l.ioRouteBlood,
  'urine' => l.ioRouteUrine,
  'drain' => l.ioRouteDrain,
  'vomit' => l.ioRouteVomit,
  'stool' => l.ioRouteStool,
  'ng_aspirate' => l.ioRouteNgAspirate,
  _ => l.ioRouteOther,
};

/// Validate a dose record: the reason is mandatory unless given. Returns
/// the error to show, or null.
String? validateDose(AppLocalizations l, String? outcome, String note) {
  if (outcome == null) return l.marChooseOutcome;
  if (outcome != 'given' && note.trim().length < kMarReasonMin) {
    return l.marReasonRequired;
  }
  return null;
}

String _hhmm(Object? iso) {
  final t = iso is String ? DateTime.tryParse(iso) : null;
  if (t == null) return '';
  final local = t.toLocal();
  String two(int n) => n.toString().padLeft(2, '0');
  return '${two(local.day)}/${two(local.month)} '
      '${two(local.hour)}:${two(local.minute)}';
}

class NursingChartScreen extends StatefulWidget {
  const NursingChartScreen({
    super.key,
    required this.graph,
    required this.access,
    required this.admissionId,
    this.title = '',
    this.embedded = false,
  });

  final AppGraph graph;
  final ClinicalAccess access;
  final String admissionId;

  /// Patient name · UHID, shown under the title.
  final String title;

  /// Shown inside the tablet worklist: no back button of its own.
  final bool embedded;

  @override
  State<NursingChartScreen> createState() => _NursingChartScreenState();
}

class _NursingChartScreenState extends State<NursingChartScreen> {
  List<Map<String, dynamic>>? _orders;
  List<Map<String, dynamic>>? _days;
  bool _offline = false;
  bool _busy = false;
  String? _error;
  String? _notice;
  PendingDose? _pending;

  AppGraph get graph => widget.graph;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void didUpdateWidget(NursingChartScreen old) {
    super.didUpdateWidget(old);
    if (old.admissionId != widget.admissionId) {
      setState(() {
        _orders = null;
        _days = null;
        _error = null;
        _notice = null;
        _pending = null;
      });
      _load();
    }
  }

  Future<void> _load() async {
    final id = widget.admissionId;
    try {
      final orders = await graph.client.marOrders(id);
      final days = await graph.client.ioDays(id);
      if (!mounted || id != widget.admissionId) return;
      setState(() {
        _orders = orders;
        _days = days;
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

  Future<void> _recordDose(Map<String, dynamic> order) async {
    final entry = await showDialog<DoseEntry>(
      context: context,
      builder: (_) => _DoseDialog(order: order),
    );
    if (entry == null || !mounted) return;
    final orderId = '${order['id']}';
    final previous = _pending;
    // The same record for the same order is the same dose: keep its key.
    final pending =
        previous != null &&
            previous.orderId == orderId &&
            previous.entry == entry
        ? previous
        : PendingDose(orderId, entry, Outbox.newId());
    await _sendDose(pending);
  }

  Future<void> _sendDose(PendingDose pending) async {
    final l = context.l10n;
    setState(() {
      _busy = true;
      _pending = pending;
      _error = null;
      _notice = null;
    });
    try {
      await graph.client.administerDose(
        orderId: pending.orderId,
        outcome: pending.entry.outcome,
        doseGiven: pending.entry.doseGiven,
        note: pending.entry.note,
        idempotencyKey: pending.key,
      );
      if (!mounted) return;
      setState(() {
        _pending = null;
        _notice = l.marDoseRecorded;
      });
      await _load();
    } catch (err) {
      // Not confirmed: keep the key, offer Retry (never a second dose).
      if (mounted) setState(() => _error = _message(err));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _addIo() async {
    final l = context.l10n;
    final entry = await showDialog<IoEntry>(
      context: context,
      builder: (_) => const _IoDialog(),
    );
    if (entry == null || !mounted) return;
    setState(() {
      _busy = true;
      _error = null;
      _notice = null;
    });
    try {
      await graph.client.addIo(
        admissionId: widget.admissionId,
        kind: entry.kind,
        route: entry.route,
        volumeMl: entry.volumeMl,
        note: entry.note,
      );
      if (!mounted) return;
      setState(() => _notice = l.ioSaved);
      await _load();
    } catch (err) {
      if (mounted) setState(() => _error = _message(err));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    return DefaultTabController(
      length: 2,
      child: Scaffold(
        appBar: AppBar(
          automaticallyImplyLeading: !widget.embedded,
          title: Text(
            widget.title.isEmpty ? l.nursingChartTitle : widget.title,
          ),
          actions: [
            IconButton(
              key: const Key('nursing-refresh'),
              tooltip: l.refresh,
              onPressed: _load,
              icon: const Icon(Icons.refresh),
            ),
          ],
          bottom: TabBar(
            tabs: [
              Tab(key: const Key('nursing-tab-mar'), text: l.nursingTabMar),
              Tab(key: const Key('nursing-tab-io'), text: l.nursingTabIo),
            ],
          ),
        ),
        body: _offline
            ? ListView(children: [NeedsConnectionPanel(onRetry: _load)])
            : Column(
                children: [
                  _messages(context),
                  Expanded(
                    child: _orders == null || _days == null
                        ? Center(
                            child: _error == null
                                ? const CircularProgressIndicator()
                                : const SizedBox.shrink(),
                          )
                        : TabBarView(
                            children: [
                              _marTab(context, _orders!),
                              _ioTab(context, _days!),
                            ],
                          ),
                  ),
                ],
              ),
      ),
    );
  }

  Widget _messages(BuildContext context) {
    final l = context.l10n;
    final theme = Theme.of(context);
    final pending = _pending;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (_notice != null)
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 0),
            child: Text(_notice!, key: const Key('nursing-notice')),
          ),
        if (_error != null)
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 0),
            child: Text(
              pending == null ? _error! : l.marNotConfirmed(_error!),
              key: const Key('nursing-error'),
              style: TextStyle(color: theme.colorScheme.error),
            ),
          ),
        if (pending != null && _error != null)
          Align(
            alignment: AlignmentDirectional.centerStart,
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 8),
              child: TextButton.icon(
                key: const Key('mar-retry'),
                onPressed: _busy ? null : () => _sendDose(pending),
                icon: const Icon(Icons.replay),
                label: Text(l.marRetry),
              ),
            ),
          ),
      ],
    );
  }

  Widget _marTab(BuildContext context, List<Map<String, dynamic>> orders) {
    final l = context.l10n;
    if (orders.isEmpty) {
      return Center(child: Text(l.marEmpty, key: const Key('mar-empty')));
    }
    return ListView(
      key: const Key('mar-list'),
      padding: const EdgeInsets.all(8),
      children: [for (final o in orders) _orderCard(context, o)],
    );
  }

  Widget _orderCard(BuildContext context, Map<String, dynamic> o) {
    final l = context.l10n;
    final theme = Theme.of(context);
    final id = '${o['id']}';
    final active = o['status'] == 'active';
    final given = o['administrations'] is List
        ? (o['administrations'] as List).whereType<Map<String, dynamic>>()
        : const <Map<String, dynamic>>[];
    // Drug names, doses, routes and frequency codes are never translated.
    final header = [
      '${o['drug_name'] ?? ''}',
      '${o['dose'] ?? ''}',
      '${o['route'] ?? ''}'.toUpperCase(),
      '${o['frequency'] ?? ''}',
    ].where((s) => s.trim().isNotEmpty).join(' · ');
    return Card(
      key: Key('mar-order-$id'),
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(header, style: theme.textTheme.titleSmall),
            if (o['prn'] == true) Text(l.marPrn),
            if ('${o['instructions'] ?? ''}'.isNotEmpty)
              Text('${o['instructions']}'),
            if (!active)
              Text(
                l.marOrderStopped('${o['stop_reason'] ?? ''}'),
                key: Key('mar-stopped-$id'),
                style: TextStyle(color: theme.colorScheme.error),
              ),
            for (final a in given.take(5))
              Text(
                '${_hhmm(a['administered_at'])} · '
                '${marOutcomeLabel(l, '${a['status']}')}'
                '${'${a['dose_given'] ?? ''}'.isEmpty ? '' : ' · ${a['dose_given']}'}'
                '${'${a['note'] ?? ''}'.isEmpty ? '' : ' · ${a['note']}'}',
                key: Key('mar-admin-${a['id']}'),
                style: theme.textTheme.bodySmall,
              ),
            if (active && widget.access.marAdminister)
              Align(
                alignment: AlignmentDirectional.centerEnd,
                child: FilledButton.tonalIcon(
                  key: Key('mar-record-$id'),
                  onPressed: _busy ? null : () => _recordDose(o),
                  icon: const Icon(Icons.medication_outlined),
                  label: Text(l.marRecordDose),
                ),
              ),
          ],
        ),
      ),
    );
  }

  Widget _ioTab(BuildContext context, List<Map<String, dynamic>> days) {
    final l = context.l10n;
    final theme = Theme.of(context);
    return ListView(
      key: const Key('io-list'),
      padding: const EdgeInsets.all(8),
      children: [
        if (widget.access.nursingWrite)
          Align(
            alignment: AlignmentDirectional.centerEnd,
            child: FilledButton.tonalIcon(
              key: const Key('io-add'),
              onPressed: _busy ? null : _addIo,
              icon: const Icon(Icons.add),
              label: Text(l.ioAdd),
            ),
          ),
        if (days.isEmpty)
          Padding(
            padding: const EdgeInsets.all(16),
            child: Text(l.ioEmpty, key: const Key('io-empty')),
          ),
        for (final d in days)
          Card(
            key: Key('io-day-${d['date']}'),
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('${d['date']}', style: theme.textTheme.titleSmall),
                  Text(
                    l.ioDayTotals(
                      (d['intake_ml'] as num? ?? 0).toInt(),
                      (d['output_ml'] as num? ?? 0).toInt(),
                    ),
                  ),
                  Text(
                    l.ioBalance((d['balance_ml'] as num? ?? 0).toInt()),
                    key: Key('io-balance-${d['date']}'),
                    style: theme.textTheme.titleMedium,
                  ),
                  for (final e
                      in (d['entries'] as List? ?? const [])
                          .whereType<Map<String, dynamic>>())
                    Text(
                      '${_hhmm(e['recorded_at'])} · '
                      '${e['kind'] == 'intake' ? l.ioIntake : l.ioOutput} · '
                      '${ioRouteLabel(l, '${e['route']}')} · '
                      '${e['volume_ml']} ml'
                      '${e['status'] == 'void' ? ' · ${l.ioVoided}' : ''}',
                      key: Key('io-entry-${e['id']}'),
                      style: e['status'] == 'void'
                          ? const TextStyle(
                              decoration: TextDecoration.lineThrough,
                            )
                          : null,
                    ),
                ],
              ),
            ),
          ),
      ],
    );
  }
}

class _DoseDialog extends StatefulWidget {
  const _DoseDialog({required this.order});

  final Map<String, dynamic> order;

  @override
  State<_DoseDialog> createState() => _DoseDialogState();
}

class _DoseDialogState extends State<_DoseDialog> {
  /// Deliberately null: the nurse states what happened.
  String? _outcome;
  final _dose = TextEditingController();
  final _note = TextEditingController();
  String? _invalid;

  @override
  void dispose() {
    _dose.dispose();
    _note.dispose();
    super.dispose();
  }

  void _ok() {
    final problem = validateDose(context.l10n, _outcome, _note.text);
    if (problem != null) {
      setState(() => _invalid = problem);
      return;
    }
    Navigator.of(context).pop<DoseEntry>((
      outcome: _outcome!,
      doseGiven: _outcome == 'given' ? _dose.text.trim() : '',
      note: _note.text.trim(),
    ));
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final o = widget.order;
    return AlertDialog(
      title: Text(l.marRecordDose),
      content: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('${o['drug_name'] ?? ''} · ${o['dose'] ?? ''}'),
            const SizedBox(height: 8),
            Wrap(
              spacing: 8,
              children: [
                for (final s in kMarOutcomes)
                  ChoiceChip(
                    key: Key('mar-outcome-$s'),
                    label: Text(marOutcomeLabel(l, s)),
                    selected: _outcome == s,
                    onSelected: (_) => setState(() {
                      _outcome = s;
                      _invalid = null;
                    }),
                  ),
              ],
            ),
            if (_outcome == 'given')
              TextField(
                key: const Key('mar-dose-given'),
                controller: _dose,
                maxLength: 60,
                decoration: InputDecoration(labelText: l.marDoseGiven),
              ),
            TextField(
              key: const Key('mar-note'),
              controller: _note,
              maxLength: 500,
              decoration: InputDecoration(
                labelText: _outcome == null || _outcome == 'given'
                    ? l.marNoteOptional
                    : l.marReason,
              ),
            ),
            if (_invalid != null)
              Text(
                _invalid!,
                key: const Key('mar-invalid'),
                style: TextStyle(color: Theme.of(context).colorScheme.error),
              ),
          ],
        ),
      ),
      actions: [
        TextButton(
          key: const Key('nursing-dialog-cancel'),
          onPressed: () => Navigator.of(context).pop(),
          child: Text(l.cancel),
        ),
        FilledButton(
          key: const Key('mar-ok'),
          onPressed: _ok,
          child: Text(l.erSave),
        ),
      ],
    );
  }
}

class _IoDialog extends StatefulWidget {
  const _IoDialog();

  @override
  State<_IoDialog> createState() => _IoDialogState();
}

class _IoDialogState extends State<_IoDialog> {
  String _kind = 'intake';
  String? _route;
  final _volume = TextEditingController();
  final _note = TextEditingController();
  String? _invalid;

  @override
  void dispose() {
    _volume.dispose();
    _note.dispose();
    super.dispose();
  }

  void _ok() {
    final l = context.l10n;
    final route = _route;
    final ml = int.tryParse(_volume.text.trim());
    if (route == null) {
      setState(() => _invalid = l.ioChooseRoute);
      return;
    }
    if (ml == null || ml < kIoVolumeMin || ml > kIoVolumeMax) {
      setState(() => _invalid = l.ioVolumeInvalid);
      return;
    }
    Navigator.of(context).pop<IoEntry>((
      kind: _kind,
      route: route,
      volumeMl: ml,
      note: _note.text.trim(),
    ));
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    return AlertDialog(
      title: Text(l.ioAdd),
      content: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Wrap(
              spacing: 8,
              children: [
                for (final k in kIoRoutes.keys)
                  ChoiceChip(
                    key: Key('io-kind-$k'),
                    label: Text(k == 'intake' ? l.ioIntake : l.ioOutput),
                    selected: _kind == k,
                    onSelected: (_) => setState(() {
                      _kind = k;
                      _route = null;
                    }),
                  ),
              ],
            ),
            const SizedBox(height: 8),
            Wrap(
              spacing: 8,
              children: [
                for (final r in kIoRoutes[_kind]!)
                  ChoiceChip(
                    key: Key('io-route-$r'),
                    label: Text(ioRouteLabel(l, r)),
                    selected: _route == r,
                    onSelected: (_) => setState(() => _route = r),
                  ),
              ],
            ),
            TextField(
              key: const Key('io-volume'),
              controller: _volume,
              keyboardType: TextInputType.number,
              decoration: InputDecoration(labelText: l.ioVolume),
            ),
            TextField(
              key: const Key('io-note'),
              controller: _note,
              maxLength: 300,
              decoration: InputDecoration(labelText: l.marNoteOptional),
            ),
            if (_invalid != null)
              Text(
                _invalid!,
                key: const Key('io-invalid'),
                style: TextStyle(color: Theme.of(context).colorScheme.error),
              ),
          ],
        ),
      ),
      actions: [
        TextButton(
          key: const Key('nursing-dialog-cancel'),
          onPressed: () => Navigator.of(context).pop(),
          child: Text(l.cancel),
        ),
        FilledButton(
          key: const Key('io-ok'),
          onPressed: _ok,
          child: Text(l.erSave),
        ),
      ],
    );
  }
}
