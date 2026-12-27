/// Tablet layout: list and detail side by side on wide screens.
///
/// At [kWideLayoutMinWidth] (840 dp, Material's "expanded" window class)
/// and wider, a list screen shows the selected item next to the list
/// instead of pushing a new page. Narrower (phones, also in landscape up
/// to 839 dp) nothing changes: tapping a row opens the detail page.
library;

import 'package:flutter/material.dart';

/// Width (logical pixels = dp) from which list + detail are side by side.
const double kWideLayoutMinWidth = 840;

/// Width of the list pane in the wide layout.
const double kMasterPaneWidth = 400;

bool isWideLayout(BoxConstraints constraints) =>
    constraints.maxWidth >= kWideLayoutMinWidth;

/// Lays out [master] and [detail] side by side (wide) — call only when
/// [isWideLayout] is true; phones keep their single-pane body.
class MasterDetail extends StatelessWidget {
  const MasterDetail({super.key, required this.master, required this.detail});

  final Widget master;

  /// The selected item, or a placeholder when nothing is selected.
  final Widget detail;

  @override
  Widget build(BuildContext context) => Row(
    key: const Key('master-detail'),
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      SizedBox(width: kMasterPaneWidth, child: master),
      const VerticalDivider(width: 1),
      Expanded(child: detail),
    ],
  );
}

/// "Select an item" placeholder for an empty detail pane.
class DetailPlaceholder extends StatelessWidget {
  const DetailPlaceholder({super.key, required this.text, this.icon});

  final String text;
  final IconData? icon;

  @override
  Widget build(BuildContext context) => Center(
    key: const Key('detail-placeholder'),
    child: Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        Icon(icon ?? Icons.touch_app_outlined, size: 48),
        const SizedBox(height: 8),
        Text(text, textAlign: TextAlign.center),
      ],
    ),
  );
}
