/// One emergency visit: who, why, triage level and vitals, the event
/// timeline, and — for staff with `er.manage` — "Record triage" and
/// "Add note". Online only; every value shown is the server's.
///
/// The triage dialog starts with NO level selected and cannot be confirmed
/// until a staff member picks one: the software never suggests a level.
library;

import 'package:flutter/material.dart';

import '../api/emergency_api.dart';
import '../api/transport.dart';
import '../app_graph.dart';
import '../auth/clinical_access.dart';
import '../l10n/l10n.dart';
import 'er_widgets.dart';
import 'sync_widgets.dart';

/// Minimum note length the server accepts (`ErNoteIn.text`).
const int kErNoteMin = 2;

typedef TriageEntry = ({int level, Map<String, num> vitals, String note});

/// Phone layout: the visit as its own page.
class ErVisitScreen extends StatelessWidget {
  const ErVisitScreen({
    super.key,
    required this.graph,
    required this.access,
    required this.visitId,
  });

  final AppGraph graph;
  final ClinicalAccess access;
  final String visitId;

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(context.l10n.erVisitTitle)),
    body: ErVisitPanel(graph: graph, access: access, visitId: visitId),
  );
}

/// The visit detail without a Scaffold, so the tablet board can show it
/// next to the list. [onChanged] is called after a triage or note was
/// saved (the board then reloads its order).
class ErVisitPanel extends StatefulWidget {
  const ErVisitPanel({
    super.key,
    required this.graph,
    required this.access,
    required this.visitId,
    this.onChanged,
  });

  final AppGraph graph;
  final ClinicalAccess access;
  final String visitId;
  final VoidCallback? onChanged;

  @override
  State<ErVisitPanel> createState() => _ErVisitPanelState();
}

class _ErVisitPanelState extends State<ErVisitPanel> {
  Map<String, dynamic>? _visit;
  bool _offline = false;
  bool _busy = false;
  String? _error;
  String? _notice;

  AppGraph get graph => widget.graph;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void didUpdateWidget(ErVisitPanel old) {
    super.didUpdateWidget(old);
    if (old.visitId != widget.visitId) {
      setState(() {
        _visit = null;
        _notice = null;
        _error = null;
      });
      _load();
    }
  }

  Future<void> _load() async {
    final id = widget.visitId;
    try {
      final v = await graph.client.erVisit(id);
      if (!mounted || id != widget.visitId) return;
      setState(() {
        _visit = v;
        _offline = false;
      });
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.readable);
    } catch (_) {
      if (mounted) setState(() => _offline = true);
    }
  }

  Future<void> _save(
    Future<Map<String, dynamic>> Function() action,
    String notice,
  ) async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final v = await action();
      if (!mounted) return;
      setState(() {
        _visit = v;
        _notice = notice;
      });
      widget.onChanged?.call();
    } catch (err) {
      if (!mounted) return;
      setState(() {
        _error = err is ApiException
            ? err.readable
            : context.l10n.needsConnectionTitle;
        _notice = null;
      });
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _triage() async {
    final l = context.l10n;
    final entry = await showDialog<TriageEntry>(
      context: context,
      builder: (_) => const _TriageDialog(),
    );
    if (entry == null || !mounted) return;
    await _save(
      () => graph.client.triageErVisit(
        widget.visitId,
        level: entry.level,
        vitals: entry.vitals,
        note: entry.note,
      ),
      l.erTriageSaved,
    );
  }

  Future<void> _note() async {
    final l = context.l10n;
    final text = await showDialog<String>(
      context: context,
      builder: (_) => const _NoteDialog(),
    );
    if (text == null || !mounted) return;
    await _save(
      () => graph.client.addErNote(widget.visitId, text),
      l.erNoteSaved,
    );
  }

  @override
  Widget build(BuildContext context) {
    final v = _visit;
    if (_offline) {
      return ListView(children: [NeedsConnectionPanel(onRetry: _load)]);
    }
    if (v == null) {
      return Center(
        child: _error == null
            ? const CircularProgressIndicator()
            : Text(_error!, key: const Key('er-visit-error')),
      );
    }
    return _body(context, v);
  }

  Widget _body(BuildContext context, Map<String, dynamic> v) {
    final l = context.l10n;
    final theme = Theme.of(context);
    final level = triageLevelOf(v);
    final open = kErOpenStatuses.contains('${v['status']}');
    final vitals = v['vitals'] is Map
        ? (v['vitals'] as Map).cast<String, dynamic>()
        : const <String, dynamic>{};
    final events = v['events'] is List
        ? (v['events'] as List).whereType<Map<String, dynamic>>().toList()
        : const <Map<String, dynamic>>[];
    return ListView(
      key: const Key('er-visit'),
      padding: const EdgeInsets.all(16),
      children: [
        Row(
          children: [
            TriageBadge(key: const Key('er-visit-badge'), level: level),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    '${v['er_number'] ?? ''} · ${erVisitName(l, v)}',
                    style: theme.textTheme.titleMedium,
                  ),
                  Text(
                    level == null ? l.erUntriaged : l.erTriageLevel(level),
                    key: const Key('er-visit-level'),
                  ),
                ],
              ),
            ),
          ],
        ),
        const SizedBox(height: 8),
        Text(l.erChiefComplaintValue('${v['chief_complaint'] ?? ''}')),
        Text(
          '${erArrivalLabel(l, '${v['arrival_mode']}')}'
          ' · ${erStatusLabel(l, '${v['status']}')}'
          '${v['is_mlc'] == true ? ' · ${l.erMlc}' : ''}',
        ),
        if (vitals.isNotEmpty) ...[
          const SizedBox(height: 8),
          Text(l.erVitals, style: theme.textTheme.titleSmall),
          Wrap(
            spacing: 8,
            children: [
              for (final e in vitals.entries)
                Chip(label: Text('${erVitalLabel(l, e.key)}: ${e.value}')),
            ],
          ),
        ],
        if (_notice != null)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Text(_notice!, key: const Key('er-notice')),
          ),
        if (_error != null)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Text(
              _error!,
              key: const Key('er-action-error'),
              style: TextStyle(color: theme.colorScheme.error),
            ),
          ),
        if (widget.access.erManage)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Wrap(
              spacing: 8,
              children: [
                if (open)
                  FilledButton.icon(
                    key: const Key('er-triage'),
                    onPressed: _busy ? null : _triage,
                    icon: const Icon(Icons.flag_outlined),
                    label: Text(l.erRecordTriage),
                  ),
                OutlinedButton.icon(
                  key: const Key('er-note'),
                  onPressed: _busy ? null : _note,
                  icon: const Icon(Icons.note_add_outlined),
                  label: Text(l.erAddNote),
                ),
              ],
            ),
          ),
        const SizedBox(height: 16),
        Text(l.erTimeline, style: theme.textTheme.titleSmall),
        for (final e in events)
          ListTile(
            key: Key('er-event-${e['id']}'),
            dense: true,
            contentPadding: EdgeInsets.zero,
            title: Text('${e['text'] ?? ''}'),
            subtitle: Text(_when(e['created_at'])),
          ),
      ],
    );
  }

  static String _when(Object? iso) {
    final t = iso is String ? DateTime.tryParse(iso) : null;
    if (t == null) return '';
    final local = t.toLocal();
    String two(int n) => n.toString().padLeft(2, '0');
    return '${local.year}-${two(local.month)}-${two(local.day)} '
        '${two(local.hour)}:${two(local.minute)}';
  }
}

String erVitalLabel(AppLocalizations l, String key) => switch (key) {
  'bp_systolic' => l.erVitalBpSystolic,
  'bp_diastolic' => l.erVitalBpDiastolic,
  'pulse' => l.erVitalPulse,
  'spo2' => l.erVitalSpo2,
  'temp_c' => l.erVitalTemp,
  'resp_rate' => l.erVitalResp,
  'gcs' => l.erVitalGcs,
  'pain' => l.erVitalPain,
  'glucose_mg_dl' => l.erVitalGlucose,
  _ => key,
};

/// Parse the optional vitals; returns the values and the label of the
/// first field outside the server's range (null when all are fine).
(Map<String, num>, String?) parseErVitals(
  AppLocalizations l,
  Map<String, String> raw,
) {
  final out = <String, num>{};
  for (final MapEntry(:key, :value) in kErVitalRanges.entries) {
    final text = (raw[key] ?? '').trim();
    if (text.isEmpty) continue;
    final num? n = key == 'temp_c' ? double.tryParse(text) : int.tryParse(text);
    if (n == null || n < value.$1 || n > value.$2) {
      return (out, erVitalLabel(l, key));
    }
    out[key] = n;
  }
  return (out, null);
}

class _TriageDialog extends StatefulWidget {
  const _TriageDialog();

  @override
  State<_TriageDialog> createState() => _TriageDialogState();
}

class _TriageDialogState extends State<_TriageDialog> {
  /// Deliberately null: staff choose the level, the app never proposes one.
  int? _level;
  final Map<String, TextEditingController> _vitals = {
    for (final k in kErVitalRanges.keys) k: TextEditingController(),
  };
  final _note = TextEditingController();
  String? _invalid;

  @override
  void dispose() {
    for (final c in _vitals.values) {
      c.dispose();
    }
    _note.dispose();
    super.dispose();
  }

  void _ok() {
    final l = context.l10n;
    final level = _level;
    if (level == null) {
      setState(() => _invalid = l.erChooseLevel);
      return;
    }
    final (vitals, bad) = parseErVitals(l, {
      for (final e in _vitals.entries) e.key: e.value.text,
    });
    if (bad != null) {
      setState(() => _invalid = l.erVitalOutOfRange(bad));
      return;
    }
    Navigator.of(
      context,
    ).pop<TriageEntry>((level: level, vitals: vitals, note: _note.text.trim()));
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    return AlertDialog(
      title: Text(l.erRecordTriage),
      content: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(l.erTriageChooseHelp),
            const SizedBox(height: 8),
            Wrap(
              spacing: 8,
              children: [
                for (final n in kErTriageLevels)
                  ChoiceChip(
                    key: Key('er-level-$n'),
                    avatar: CircleAvatar(backgroundColor: triageColor(n)),
                    label: Text('$n'),
                    tooltip: l.erTriageLevel(n),
                    selected: _level == n,
                    onSelected: (_) => setState(() {
                      _level = n;
                      _invalid = null;
                    }),
                  ),
              ],
            ),
            const SizedBox(height: 8),
            Text(l.erVitalsOptional),
            for (final k in kErVitalRanges.keys)
              TextField(
                key: Key('er-vital-$k'),
                controller: _vitals[k],
                keyboardType: TextInputType.numberWithOptions(
                  decimal: k == 'temp_c',
                ),
                decoration: InputDecoration(labelText: erVitalLabel(l, k)),
              ),
            TextField(
              key: const Key('er-triage-note'),
              controller: _note,
              maxLength: 2000,
              decoration: InputDecoration(labelText: l.erNoteOptional),
            ),
            if (_invalid != null)
              Text(
                _invalid!,
                key: const Key('er-triage-invalid'),
                style: TextStyle(color: Theme.of(context).colorScheme.error),
              ),
          ],
        ),
      ),
      actions: [
        TextButton(
          key: const Key('er-dialog-cancel'),
          onPressed: () => Navigator.of(context).pop(),
          child: Text(l.cancel),
        ),
        FilledButton(
          key: const Key('er-triage-ok'),
          onPressed: _ok,
          child: Text(l.erSave),
        ),
      ],
    );
  }
}

class _NoteDialog extends StatefulWidget {
  const _NoteDialog();

  @override
  State<_NoteDialog> createState() => _NoteDialogState();
}

class _NoteDialogState extends State<_NoteDialog> {
  final _text = TextEditingController();
  String? _invalid;

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  void _ok() {
    final text = _text.text.trim();
    if (text.length < kErNoteMin) {
      setState(() => _invalid = context.l10n.erNoteRequired);
      return;
    }
    Navigator.of(context).pop(text);
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    return AlertDialog(
      title: Text(l.erAddNote),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          TextField(
            key: const Key('er-note-text'),
            controller: _text,
            maxLines: 4,
            maxLength: 2000,
            decoration: InputDecoration(labelText: l.erNote),
          ),
          if (_invalid != null)
            Text(
              _invalid!,
              key: const Key('er-note-invalid'),
              style: TextStyle(color: Theme.of(context).colorScheme.error),
            ),
        ],
      ),
      actions: [
        TextButton(
          key: const Key('er-dialog-cancel'),
          onPressed: () => Navigator.of(context).pop(),
          child: Text(l.cancel),
        ),
        FilledButton(
          key: const Key('er-note-ok'),
          onPressed: _ok,
          child: Text(l.erSave),
        ),
      ],
    );
  }
}
