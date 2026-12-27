/// Shared pieces of the emergency screens: triage badge colours, labels
/// for arrival modes and visit statuses, and the visit's display name.
///
/// The badge shows the level a staff member recorded; an untriaged visit
/// is grey with a dash. Nothing here proposes a level.
library;

import 'package:flutter/material.dart';

import '../l10n/l10n.dart';

/// Badge colour by triage level: 1 red, 2 orange, 3 yellow, 4 green,
/// 5 blue; untriaged (or unknown) grey.
Color triageColor(int? level) => switch (level) {
  1 => const Color(0xFFC62828),
  2 => const Color(0xFFEF6C00),
  3 => const Color(0xFFF9A825),
  4 => const Color(0xFF2E7D32),
  5 => const Color(0xFF1565C0),
  _ => const Color(0xFF757575),
};

/// Text colour that stays readable on [triageColor] (yellow needs black).
Color triageTextColor(int? level) => level == 3 ? Colors.black : Colors.white;

int? triageLevelOf(Map<String, dynamic> visit) {
  final raw = visit['triage_level'];
  return raw is num ? raw.toInt() : null;
}

class TriageBadge extends StatelessWidget {
  const TriageBadge({super.key, required this.level, this.size = 40});

  final int? level;
  final double size;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final label = level == null ? l.erUntriaged : l.erTriageLevel(level!);
    return Semantics(
      label: label,
      child: Tooltip(
        message: label,
        child: Container(
          width: size,
          height: size,
          alignment: Alignment.center,
          decoration: BoxDecoration(
            color: triageColor(level),
            shape: BoxShape.circle,
          ),
          child: Text(
            level == null ? '–' : '$level',
            style: TextStyle(
              color: triageTextColor(level),
              fontWeight: FontWeight.bold,
              fontSize: size * 0.45,
            ),
          ),
        ),
      ),
    );
  }
}

String erArrivalLabel(AppLocalizations l, String mode) => switch (mode) {
  'walk_in' => l.erArrivalWalkIn,
  'ambulance' => l.erArrivalAmbulance,
  'referred' => l.erArrivalReferred,
  'police' => l.erArrivalPolice,
  _ => l.erArrivalOther,
};

String erStatusLabel(AppLocalizations l, String status) => switch (status) {
  'waiting' => l.erStatusWaiting,
  'in_treatment' => l.erStatusInTreatment,
  'observation' => l.erStatusObservation,
  'admitted' => l.erStatusAdmitted,
  'discharged' => l.erStatusDischarged,
  'referred' => l.erStatusReferred,
  'lama' => l.erStatusLama,
  'expired' => l.erStatusExpired,
  _ => status,
};

/// Visit statuses that are still on the board (`ER_OPEN`).
const Set<String> kErOpenStatuses = {'waiting', 'in_treatment', 'observation'};

/// Patient name + UHID, or the description of an unidentified arrival.
String erVisitName(AppLocalizations l, Map<String, dynamic> v) {
  final name = '${v['patient_name'] ?? ''}'.trim();
  if (v['patient_id'] != null && name.isNotEmpty) {
    final uhid = '${v['patient_uhid'] ?? ''}'.trim();
    return uhid.isEmpty ? name : '$name · $uhid';
  }
  final label = '${v['unidentified_label'] ?? ''}'.trim();
  return label.isEmpty ? l.erUnidentified : l.erUnidentifiedNamed(label);
}
