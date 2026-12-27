/// Android WorkManager glue for background sync (the `workmanager`
/// plugin). The logic lives in `background_sync.dart`; this file only
/// registers the periodic job and runs one [runBackgroundSync] per wake-up.
///
/// * Periodic, every 15 minutes (Android's minimum), only with a network
///   connection, exponential backoff on failure. The job exists only while
///   a signed-in user has queued work ([AppGraph.updateBackgroundSync]).
/// * No foreground service and no notification: the plugin's
///   FOREGROUND_SERVICE / POST_NOTIFICATIONS permissions are removed in the
///   app manifest.
/// * The worker logs nothing.
library;

import 'dart:ui' show DartPluginRegistrant;

import 'package:flutter/widgets.dart';
import 'package:workmanager/workmanager.dart';

import '../app_graph.dart';
import 'background_sync.dart';
import 'isolate_registry.dart';

/// WorkManager unique name and task name of the periodic sync job.
const String kBackgroundSyncTask = 'hms-outbox-sync';

/// Opens the sealed store headless for one background run (set by
/// `boot.dart`; the worker isolate starts from [hmsBackgroundDispatcher]).
typedef HeadlessGraphOpener = Future<AppGraph> Function();

class WorkmanagerSyncControl implements BackgroundSyncControl {
  const WorkmanagerSyncControl();

  @override
  Future<void> enable() => Workmanager().registerPeriodicTask(
    kBackgroundSyncTask,
    kBackgroundSyncTask,
    frequency: const Duration(minutes: 15),
    constraints: Constraints(networkType: NetworkType.connected),
    existingWorkPolicy: ExistingPeriodicWorkPolicy.keep,
    backoffPolicy: BackoffPolicy.exponential,
    backoffPolicyDelay: const Duration(minutes: 1),
  );

  @override
  Future<void> disable() =>
      Workmanager().cancelByUniqueName(kBackgroundSyncTask);
}

/// Register the background entry point (call once from `main()`).
Future<void> initBackgroundSync(void Function() dispatcher) =>
    Workmanager().initialize(dispatcher);

/// Body of the worker isolate's dispatcher: one run per task.
void runWorkmanagerDispatcher(HeadlessGraphOpener open) {
  Workmanager().executeTask((task, _) async {
    WidgetsFlutterBinding.ensureInitialized();
    DartPluginRegistrant.ensureInitialized();
    if (task != kBackgroundSyncTask) return true;
    final outcome = await runBackgroundSync(
      registry: IsolateNameRegistry(),
      openGraph: open,
    );
    // false = WorkManager retries with backoff (store could not be opened).
    return outcome != BackgroundRunOutcome.failed;
  });
}
