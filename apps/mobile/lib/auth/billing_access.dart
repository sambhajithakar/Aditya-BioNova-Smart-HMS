/// Who may open the pharmacy counter and the IPD billing desk on the phone.
///
/// Both desks are online-only and new in M9.1 / M9.2, so they appear only
/// when the server **explicitly** reports the permission (an older API
/// without these endpoints never shows them), the edition's feature is not
/// switched off (`pharmacy` / `ipd`) and the mobile app is enabled. Hiding
/// is a convenience: the API authorises every request.
library;

import 'features.dart';
import 'roles.dart';

abstract final class BillingPermissions {
  static const pharmacyRead = 'pharmacy.read';
  static const pharmacySell = 'pharmacy.sell';
  static const ipdBilling = 'ipd.billing';
  static const ipdCharge = 'ipd.charge';
}

class BillingAccess {
  const BillingAccess({
    this.pharmacySale = false,
    this.pharmacySales = false,
    this.ipdBilling = false,
    this.ipdCharge = false,
  });

  static const none = BillingAccess();

  factory BillingAccess.from({
    required ServerFeatures features,
    required Permissions permissions,
  }) {
    final keys = permissions.keys;
    if (keys == null || !features.has(FeatureKeys.mobileOffline)) return none;
    final pharmacy = features.has(FeatureKeys.pharmacy);
    final ipd = features.has(FeatureKeys.ipd);
    final ipdBilling = ipd && keys.contains(BillingPermissions.ipdBilling);
    return BillingAccess(
      // the sale screen searches products (pharmacy.read) and sells
      pharmacySale:
          pharmacy &&
          keys.contains(BillingPermissions.pharmacySell) &&
          keys.contains(BillingPermissions.pharmacyRead),
      pharmacySales: pharmacy && keys.contains(BillingPermissions.pharmacyRead),
      ipdBilling: ipdBilling,
      ipdCharge: ipdBilling && keys.contains(BillingPermissions.ipdCharge),
    );
  }

  /// Counter sale (needs `pharmacy.sell` + `pharmacy.read`).
  final bool pharmacySale;

  /// Sales list / invoice detail (`pharmacy.read`).
  final bool pharmacySales;

  /// IPD worklist, running bill, advances (`ipd.billing`).
  final bool ipdBilling;

  /// Post / void IPD charges (`ipd.charge`, on top of `ipd.billing`).
  final bool ipdCharge;

  bool get any => pharmacySale || pharmacySales || ipdBilling;
}
