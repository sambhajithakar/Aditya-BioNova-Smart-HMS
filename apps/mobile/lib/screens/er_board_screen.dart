/// Emergency board (M9.4 on Android): open visits in the order the server
/// returns them (most urgent first), with a triage badge per visit.
/// Online only.
///
/// * Register an arrival (`er.register`) — identified patient or an
///   unidentified description, arrival mode, chief complaint.
/// * Open a visit to record triage and add notes (`er.manage`).
///
/// The phone never re-sorts the board and never suggests a triage level.
///
/// Tablets (≥ 840 dp): the board and the selected visit side by side; a
/// triage or note saved in the detail pane reloads the board order.
library;

import 'package:flutter/material.dart';

import '../api/emergency_api.dart';
import '../api/transport.dart';
import '../app_graph.dart';
import '../auth/clinical_access.dart';
import '../l10n/l10n.dart';
import 'er_register_screen.dart';
import 'er_visit_screen.dart';
import 'er_widgets.dart';
import 'master_detail.dart';
import 'sync_widgets.dart';

class ErBoardScreen extends StatefulWidget {
  const ErBoardScreen({super.key, required this.graph, required this.access});

  final AppGraph graph;
  final ClinicalAccess access;

  @override
  State<ErBoardScreen> createState() => _ErBoardScreenState();
}

class _ErBoardScreenState extends State<ErBoardScreen> {
  List<Map<String, dynamic>>? _rows;
  bool _offline = false;
  String? _error;

  /// Visit shown in the detail pane (wide layout only).
  String? _selected;
  bool _wide = false;

  AppGraph get graph => widget.graph;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _error = null);
    try {
      final rows = await graph.client.erBoard();
      if (!mounted) return;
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

  Future<void> _register() async {
    final created = await Navigator.of(context).push<Map<String, dynamic>>(
      MaterialPageRoute(builder: (_) => ErRegisterScreen(graph: graph)),
    );
    if (!mounted || created == null) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(context.l10n.erRegistered('${created['er_number']}')),
      ),
    );
    await _load();
  }

  Future<void> _open(Map<String, dynamic> row) async {
    if (_wide) {
      setState(() => _selected = '${row['id']}');
      return;
    }
    await Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => ErVisitScreen(
          graph: graph,
          access: widget.access,
          visitId: '${row['id']}',
        ),
      ),
    );
    if (mounted) await _load();
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    return Scaffold(
      appBar: AppBar(
        title: Text(l.erBoardTitle),
        actions: [
          IconButton(
            key: const Key('er-refresh'),
            tooltip: l.refresh,
            onPressed: _load,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      floatingActionButton: widget.access.erRegister
          ? FloatingActionButton.extended(
              key: const Key('er-register'),
              onPressed: _register,
              icon: const Icon(Icons.add),
              label: Text(l.erRegisterArrival),
            )
          : null,
      body: LayoutBuilder(
        builder: (context, constraints) {
          _wide = isWideLayout(constraints);
          if (!_wide) return _list(l);
          final selected = _selected;
          return MasterDetail(
            master: _list(l),
            detail: selected == null
                ? DetailPlaceholder(
                    text: l.erSelectVisit,
                    icon: Icons.emergency_outlined,
                  )
                : ErVisitPanel(
                    key: ValueKey('er-detail-$selected'),
                    graph: graph,
                    access: widget.access,
                    visitId: selected,
                    onChanged: _load,
                  ),
          );
        },
      ),
    );
  }

  Widget _list(AppLocalizations l) {
    final rows = _rows;
    if (_offline) {
      return ListView(children: [NeedsConnectionPanel(onRetry: _load)]);
    }
    if (_error != null) {
      return Center(child: Text(_error!, key: const Key('er-error')));
    }
    if (rows == null) return const Center(child: CircularProgressIndicator());
    if (rows.isEmpty) {
      return Center(child: Text(l.erBoardEmpty, key: const Key('er-empty')));
    }
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView.builder(
        key: const Key('er-board-list'),
        padding: const EdgeInsets.only(bottom: 88),
        itemCount: rows.length,
        itemBuilder: (_, i) => _tile(l, rows[i]),
      ),
    );
  }

  Widget _tile(AppLocalizations l, Map<String, dynamic> v) {
    final id = '${v['id']}';
    return ListTile(
      key: Key('er-row-$id'),
      selected: _wide && _selected == id,
      leading: TriageBadge(key: Key('er-badge-$id'), level: triageLevelOf(v)),
      title: Text('${v['er_number'] ?? ''} · ${erVisitName(l, v)}'),
      subtitle: Text(
        '${v['chief_complaint'] ?? ''}\n'
        '${erArrivalLabel(l, '${v['arrival_mode']}')}'
        ' · ${erStatusLabel(l, '${v['status']}')}'
        '${v['is_mlc'] == true ? ' · ${l.erMlc}' : ''}',
      ),
      isThreeLine: true,
      trailing: const Icon(Icons.chevron_right),
      onTap: () => _open(v),
    );
  }
}
