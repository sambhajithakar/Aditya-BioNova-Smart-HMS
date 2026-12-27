/// Who may open the emergency board and the nursing chart on the phone.
///
/// Both are online-only screens (M9.4 / M9.5 on the server), so — like the
/// billing desks — they appear only when the server **explicitly** reports
/// the permission (an older API without `/er` or the MAR never shows them),
/// the edition's feature is on (`emergency` / `nursing`) and the mobile app
/// is enabled. Each action inside the screens is gated by its own
/// permission. Hiding is a convenience: the API authorises every request.
library;

import 'features.dart';
import 'roles.dart';

abstract final class ClinicalPermissions {
  static const erRead = 'er.read';
  static const erRegister = 'er.register';
  static const erManage = 'er.manage';
  static const nursingRead = 'nursing.read';
  static const nursingWrite = 'nursing.write';
  static const marAdminister = 'mar.administer';

  /// `GET /ipd/admissions` (the ward list a nurse without `ipd.billing`
  /// opens the nursing chart from).
  static const bedRead = 'bed.read';
}

class ClinicalAccess {
  const ClinicalAccess({
    this.erRead = false,
    this.erRegister = false,
    this.erManage = false,
    this.nursingRead = false,
    this.nursingWrite = false,
    this.marAdminister = false,
    this.admissionsRead = false,
  });

  static const none = ClinicalAccess();

  factory ClinicalAccess.from({
    required ServerFeatures features,
    required Permissions permissions,
  }) {
    final keys = permissions.keys;
    if (keys == null || !features.has(FeatureKeys.mobileOffline)) return none;
    final er =
        features.has(FeatureKeys.emergency) &&
        keys.contains(ClinicalPermissions.erRead);
    final nursing =
        features.has(FeatureKeys.nursing) &&
        keys.contains(ClinicalPermissions.nursingRead);
    return ClinicalAccess(
      erRead: er,
      erRegister: er && keys.contains(ClinicalPermissions.erRegister),
      erManage: er && keys.contains(ClinicalPermissions.erManage),
      nursingRead: nursing,
      nursingWrite: nursing && keys.contains(ClinicalPermissions.nursingWrite),
      marAdminister:
          nursing && keys.contains(ClinicalPermissions.marAdminister),
      admissionsRead: keys.contains(ClinicalPermissions.bedRead),
    );
  }

  /// Emergency board and visit detail (`er.read`).
  final bool erRead;

  /// Register an arrival (`er.register`, on top of `er.read`).
  final bool erRegister;

  /// Triage and notes (`er.manage`, on top of `er.read`).
  final bool erManage;

  /// MAR and intake/output balance (`nursing.read`).
  final bool nursingRead;

  /// Record intake / output (`nursing.write`, on top of `nursing.read`).
  final bool nursingWrite;

  /// Record a dose given / held / refused / missed (`mar.administer`).
  final bool marAdminister;

  /// May list admissions (`bed.read`): the ward list for nursing staff.
  final bool admissionsRead;
}
