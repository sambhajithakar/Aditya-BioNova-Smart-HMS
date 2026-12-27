/// Dialogs of the IPD running bill: post a tariff charge, void a charge
/// (reason mandatory), take an advance. Each dialog owns its text
/// controllers (disposed with the dialog) and returns what was entered,
/// or null when cancelled; nothing is sent from here.
library;

import 'package:flutter/material.dart';

import '../api/ipd_billing_api.dart';
import '../l10n/l10n.dart';
import '../util/money.dart';

/// Minimum void-reason length the server accepts.
const int kVoidReasonMin = 3;

typedef ChargeEntry = ({String tariffItemId, num quantity});
typedef AdvanceEntry = ({double amount, String method, String reference});

Future<ChargeEntry?> showChargeDialog(
  BuildContext context,
  List<Map<String, dynamic>> tariff,
) => showDialog<ChargeEntry>(
  context: context,
  builder: (_) => _ChargeDialog(tariff: tariff),
);

Future<String?> showVoidDialog(BuildContext context, String summary) =>
    showDialog<String>(
      context: context,
      builder: (_) => _VoidDialog(summary: summary),
    );

Future<AdvanceEntry?> showAdvanceDialog(BuildContext context) =>
    showDialog<AdvanceEntry>(
      context: context,
      builder: (_) => const _AdvanceDialog(),
    );

Widget _invalidText(BuildContext context, String? text, {Key? key}) =>
    text == null
    ? const SizedBox.shrink()
    : Text(
        text,
        key: key,
        style: TextStyle(color: Theme.of(context).colorScheme.error),
      );

Widget _cancel(BuildContext context) => TextButton(
  key: const Key('ipd-dialog-cancel'),
  onPressed: () => Navigator.of(context).pop(),
  child: Text(context.l10n.cancel),
);

class _ChargeDialog extends StatefulWidget {
  const _ChargeDialog({required this.tariff});

  final List<Map<String, dynamic>> tariff;

  @override
  State<_ChargeDialog> createState() => _ChargeDialogState();
}

class _ChargeDialogState extends State<_ChargeDialog> {
  late String _selected = '${widget.tariff.first['id']}';
  final _qty = TextEditingController(text: '1');
  String? _invalid;

  @override
  void dispose() {
    _qty.dispose();
    super.dispose();
  }

  void _ok() {
    final q = double.tryParse(_qty.text.trim());
    if (q == null || q <= 0) {
      setState(() => _invalid = context.l10n.ipdQuantityInvalid);
      return;
    }
    Navigator.of(context).pop<ChargeEntry>((
      tariffItemId: _selected,
      quantity: q == q.roundToDouble() ? q.toInt() : q,
    ));
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    return AlertDialog(
      title: Text(l.ipdPostCharge),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          DropdownButton<String>(
            key: const Key('ipd-tariff'),
            isExpanded: true,
            value: _selected,
            items: [
              for (final t in widget.tariff)
                DropdownMenuItem(
                  value: '${t['id']}',
                  child: Text(
                    '${t['name']} · ${rupees(t['rate'])}/${t['unit']}',
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
            ],
            onChanged: (v) => setState(() => _selected = v ?? _selected),
          ),
          TextField(
            key: const Key('ipd-charge-qty'),
            controller: _qty,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            decoration: InputDecoration(labelText: l.phQuantity),
          ),
          _invalidText(context, _invalid),
        ],
      ),
      actions: [
        _cancel(context),
        FilledButton(
          key: const Key('ipd-charge-ok'),
          onPressed: _ok,
          child: Text(l.ipdPostCharge),
        ),
      ],
    );
  }
}

class _VoidDialog extends StatefulWidget {
  const _VoidDialog({required this.summary});

  final String summary;

  @override
  State<_VoidDialog> createState() => _VoidDialogState();
}

class _VoidDialogState extends State<_VoidDialog> {
  final _reason = TextEditingController();
  String? _invalid;

  @override
  void dispose() {
    _reason.dispose();
    super.dispose();
  }

  void _ok() {
    final text = _reason.text.trim();
    if (text.length < kVoidReasonMin) {
      setState(() => _invalid = context.l10n.ipdVoidReasonRequired);
      return;
    }
    Navigator.of(context).pop(text);
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    return AlertDialog(
      title: Text(l.ipdVoidCharge),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(widget.summary),
          TextField(
            key: const Key('ipd-void-reason'),
            controller: _reason,
            maxLength: 300,
            decoration: InputDecoration(labelText: l.ipdVoidReason),
          ),
          _invalidText(context, _invalid, key: const Key('ipd-void-invalid')),
        ],
      ),
      actions: [
        _cancel(context),
        FilledButton(
          key: const Key('ipd-void-ok'),
          onPressed: _ok,
          child: Text(l.ipdVoidCharge),
        ),
      ],
    );
  }
}

class _AdvanceDialog extends StatefulWidget {
  const _AdvanceDialog();

  @override
  State<_AdvanceDialog> createState() => _AdvanceDialogState();
}

class _AdvanceDialogState extends State<_AdvanceDialog> {
  final _amount = TextEditingController();
  final _reference = TextEditingController();
  String _method = kIpdDepositMethods.first;
  String? _invalid;

  @override
  void dispose() {
    _amount.dispose();
    _reference.dispose();
    super.dispose();
  }

  void _ok() {
    final v = double.tryParse(_amount.text.trim());
    if (v == null || v <= 0) {
      setState(() => _invalid = context.l10n.ipdAmountInvalid);
      return;
    }
    Navigator.of(context).pop<AdvanceEntry>((
      amount: v,
      method: _method,
      reference: _reference.text.trim(),
    ));
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    return AlertDialog(
      title: Text(l.ipdTakeAdvance),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          TextField(
            key: const Key('ipd-advance-amount'),
            controller: _amount,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            decoration: InputDecoration(labelText: l.ipdAdvanceAmount),
          ),
          DropdownButton<String>(
            key: const Key('ipd-advance-method'),
            isExpanded: true,
            value: _method,
            items: [
              for (final m in kIpdDepositMethods)
                DropdownMenuItem(value: m, child: Text(m.toUpperCase())),
            ],
            onChanged: (v) => setState(() => _method = v ?? _method),
          ),
          TextField(
            key: const Key('ipd-advance-reference'),
            controller: _reference,
            maxLength: 80,
            decoration: InputDecoration(labelText: l.ipdAdvanceReference),
          ),
          _invalidText(context, _invalid),
        ],
      ),
      actions: [
        _cancel(context),
        FilledButton(
          key: const Key('ipd-advance-ok'),
          onPressed: _ok,
          child: Text(l.ipdTakeAdvance),
        ),
      ],
    );
  }
}
