/// Register an emergency arrival (`POST /er/visits`, `er.register`).
///
/// Either an identified patient — found with the same cached + server
/// search as the Patients tab — or a short description of an unidentified
/// patient ("unknown male, ~40"), plus the arrival mode and the chief
/// complaint. Online only. The request carries an `Idempotency-Key` that
/// is kept while the form is unchanged, so a retry after a dropped
/// connection replays the same registration instead of creating a second
/// visit. Pops with the server's visit on success.
library;

import 'package:flutter/material.dart';

import '../api/emergency_api.dart';
import '../api/transport.dart';
import '../app_graph.dart';
import '../data/directory.dart';
import '../l10n/l10n.dart';
import '../sync/outbox.dart';
import 'er_widgets.dart';

/// Minimum chief-complaint length the server accepts.
const int kErComplaintMin = 2;

class ErRegisterScreen extends StatefulWidget {
  const ErRegisterScreen({super.key, required this.graph});

  final AppGraph graph;

  @override
  State<ErRegisterScreen> createState() => _ErRegisterScreenState();
}

class _ErRegisterScreenState extends State<ErRegisterScreen> {
  final _query = TextEditingController();
  final _label = TextEditingController();
  final _complaint = TextEditingController();
  bool _identified = true;
  String _arrival = kErArrivalModes.first;
  Map<String, dynamic>? _patient;
  List<Map<String, dynamic>> _results = const [];
  bool _searching = false;
  bool _busy = false;
  String? _error;
  String? _key;

  AppGraph get graph => widget.graph;

  String? get _branchId => graph.directory.branches.isNotEmpty
      ? graph.directory.branches.first['id'] as String?
      : null;

  @override
  void dispose() {
    _query.dispose();
    _label.dispose();
    _complaint.dispose();
    super.dispose();
  }

  /// Any change to the form makes it a different registration: new key.
  void _changed() => _key = null;

  /// Only patients the server knows (a registration still waiting to sync
  /// has no server id yet and cannot be sent as `patient_id`).
  List<Map<String, dynamic>> _serverPatients(String q) => [
    for (final p in graph.directory.search(q))
      if (p['local'] != true && p['id'] is String) p,
  ];

  void _local(String q) => setState(
    () => _results = q.trim().isEmpty ? const [] : _serverPatients(q),
  );

  Future<void> _server() async {
    final q = _query.text.trim();
    if (q.length < 2) return;
    setState(() {
      _searching = true;
      _error = null;
    });
    try {
      final page = await graph.client.searchPatients(q);
      await graph.directory.rememberFetched(
        DirectoryCache.listOf(page['items']),
      );
      if (mounted) setState(() => _results = _serverPatients(q));
    } catch (_) {
      if (mounted) setState(() => _error = context.l10n.needsConnection);
    } finally {
      if (mounted) setState(() => _searching = false);
    }
  }

  Future<void> _submit() async {
    final l = context.l10n;
    final branchId = _branchId;
    final complaint = _complaint.text.trim();
    final label = _label.text.trim();
    final String? problem = branchId == null
        ? l.erNoBranch
        : _identified && _patient == null
        ? l.erChoosePatient
        : !_identified && label.isEmpty
        ? l.erDescribeUnidentified
        : complaint.length < kErComplaintMin
        ? l.erComplaintRequired
        : null;
    if (problem != null) {
      setState(() => _error = problem);
      return;
    }
    final key = _key ??= Outbox.newId();
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final visit = await graph.client.registerErVisit(
        branchId: branchId!,
        patientId: _identified ? '${_patient!['id']}' : null,
        unidentifiedLabel: _identified ? '' : label,
        arrivalMode: _arrival,
        chiefComplaint: complaint,
        idempotencyKey: key,
      );
      if (mounted) Navigator.of(context).pop(visit);
    } catch (err) {
      // The key is kept: retrying the same form replays the same visit.
      if (mounted) {
        setState(
          () => _error = err is ApiException
              ? err.readable
              : l.needsConnectionTitle,
        );
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(title: Text(l.erRegisterArrival)),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          SegmentedButton<bool>(
            segments: [
              ButtonSegment(
                value: true,
                label: Text(
                  l.erIdentified,
                  key: const Key('er-mode-identified'),
                ),
              ),
              ButtonSegment(
                value: false,
                label: Text(
                  l.erUnidentified,
                  key: const Key('er-mode-unidentified'),
                ),
              ),
            ],
            selected: {_identified},
            onSelectionChanged: (s) => setState(() {
              _identified = s.first;
              _error = null;
              _changed();
            }),
          ),
          const SizedBox(height: 12),
          if (_identified)
            ..._patientPicker(l, theme)
          else
            TextField(
              key: const Key('er-unidentified'),
              controller: _label,
              maxLength: 120,
              onChanged: (_) => _changed(),
              decoration: InputDecoration(
                labelText: l.erUnidentifiedDescription,
                helperText: l.erUnidentifiedHelp,
              ),
            ),
          const SizedBox(height: 12),
          Text(l.erArrivalMode, style: theme.textTheme.titleSmall),
          Wrap(
            spacing: 8,
            children: [
              for (final m in kErArrivalModes)
                ChoiceChip(
                  key: Key('er-arrival-$m'),
                  label: Text(erArrivalLabel(l, m)),
                  selected: _arrival == m,
                  onSelected: (_) => setState(() {
                    _arrival = m;
                    _changed();
                  }),
                ),
            ],
          ),
          const SizedBox(height: 12),
          TextField(
            key: const Key('er-complaint'),
            controller: _complaint,
            maxLength: 300,
            onChanged: (_) => _changed(),
            decoration: InputDecoration(labelText: l.erChiefComplaint),
          ),
          if (_error != null)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Text(
                _error!,
                key: const Key('er-form-error'),
                style: TextStyle(color: theme.colorScheme.error),
              ),
            ),
          FilledButton(
            key: const Key('er-submit'),
            onPressed: _busy ? null : _submit,
            child: Text(l.erRegisterSubmit),
          ),
        ],
      ),
    );
  }

  List<Widget> _patientPicker(AppLocalizations l, ThemeData theme) {
    final selected = _patient;
    if (selected != null) {
      return [
        InputChip(
          key: const Key('er-patient-selected'),
          label: Text(
            '${selected['full_name'] ?? ''} · ${selected['uhid'] ?? ''}',
          ),
          onDeleted: () => setState(() {
            _patient = null;
            _changed();
          }),
        ),
      ];
    }
    return [
      TextField(
        key: const Key('er-patient-search'),
        controller: _query,
        onChanged: _local,
        onSubmitted: (_) => _server(),
        decoration: InputDecoration(
          labelText: l.patientsSearch,
          suffixIcon: IconButton(
            key: const Key('er-patient-search-server'),
            tooltip: l.patientsSearchServer,
            icon: _searching
                ? const SizedBox.square(
                    dimension: 18,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  )
                : const Icon(Icons.cloud_download_outlined),
            onPressed: _searching ? null : _server,
          ),
        ),
      ),
      for (final p in _results.take(20))
        ListTile(
          key: Key('er-patient-${p['id']}'),
          dense: true,
          title: Text('${p['full_name'] ?? ''} · ${p['uhid'] ?? ''}'),
          subtitle: Text(genderLabel(l, '${p['gender'] ?? ''}')),
          onTap: () => setState(() {
            _patient = p;
            _results = const [];
            _error = null;
            _changed();
          }),
        ),
    ];
  }
}
