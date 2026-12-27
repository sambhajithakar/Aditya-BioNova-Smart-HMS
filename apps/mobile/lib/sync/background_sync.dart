/// Background sync: push the outbox while the app is closed.
///
/// Android's WorkManager (via the `workmanager` plugin, see
/// `workmanager_sync.dart`) wakes a headless Dart isolate about every
/// 15 minutes when the device has a network connection — only while ops
/// are queued (see [AppGraph]'s background toggle). This file is the
/// plugin-free logic, so it is unit-tested:
///
/// * **One writer for the sealed store.** The app UI and the background
///   worker can live in the same Android process, each in its own isolate
///   with its own copy of the decrypted document. Two writers would lose
///   ops, so the process-wide [ProcessRegistry] (Dart's
///   `IsolateNameServer`) decides who owns the store:
///   - the worker claims [kBackgroundPortName] first, then checks for a
///     LIVE app UI ([kForegroundPortName] answering a ping). If the UI is
///     alive it is asked to sync itself ([BackgroundRunOutcome.delegated])
///     and the worker never opens the store;
///   - the UI claims [kForegroundPortName] before it opens the store and
///     waits (bounded) for a running worker to finish
///     ([waitForBackgroundSync]).
/// * **Never without a valid session.** No stored refresh token, no
///   signed-in profile, or a revoked device → nothing is sent. A 401 that
///   cannot be renewed stops the run; the next app start asks the user to
///   sign in, exactly as in the foreground.
/// * **Nothing is logged.** The worker prints nothing; it returns only an
///   outcome enum (no patient data, no server details).
library;

import 'dart:async';

import '../app_graph.dart';

/// Process-wide name of the app UI isolate's port.
const String kForegroundPortName = 'hms.foreground';

/// Process-wide name claimed by a running background sync.
const String kBackgroundPortName = 'hms.background-sync';

/// Message sent to the UI isolate: "please run a sync".
const String kSyncRequestMessage = 'sync';

/// Process-wide registry of named isolate ports (`IsolateNameServer` on
/// the device, a map in tests).
abstract interface class ProcessRegistry {
  /// Claim [name]; false when another isolate holds it. Messages sent to
  /// the name are delivered to [onMessage]; pings are answered
  /// automatically while the claim is held.
  bool claim(String name, {void Function(Object? message)? onMessage});

  /// True when [name] is claimed and its holder answers within [timeout].
  /// A claim left behind by an isolate that died is removed.
  Future<bool> isAlive(String name, {Duration timeout});

  /// True when [name] is claimed (alive or not).
  bool isClaimed(String name);

  /// Deliver [message] to the holder of [name]; false when unclaimed.
  bool send(String name, Object? message);

  /// Give up a claim made by this isolate.
  void release(String name);
}

enum BackgroundRunOutcome {
  /// The app UI is alive in this process: it was asked to sync.
  delegated,

  /// Another background run holds the store.
  busy,

  /// No valid session (signed out, expired, revoked): nothing was sent.
  noSession,

  /// Nothing queued.
  nothingToSync,

  /// A sync run completed (individual ops may still back off).
  synced,

  /// The run stopped: the session could not be renewed or the device was
  /// revoked. The app asks the user at its next start.
  stopped,

  /// The offline store could not be opened; WorkManager retries later.
  failed,
}

/// One background run. [openGraph] opens the sealed store headless
/// (no scheduler, no UI); it is only called when this isolate owns the
/// store.
Future<BackgroundRunOutcome> runBackgroundSync({
  required ProcessRegistry registry,
  required Future<AppGraph> Function() openGraph,
  Duration pingTimeout = const Duration(seconds: 2),
}) async {
  if (!registry.claim(kBackgroundPortName)) {
    // Held by a live run → busy; a stale name (dead isolate) is removed
    // by the ping and claimed afresh.
    if (await registry.isAlive(kBackgroundPortName, timeout: pingTimeout) ||
        !registry.claim(kBackgroundPortName)) {
      return BackgroundRunOutcome.busy;
    }
  }
  try {
    if (await registry.isAlive(kForegroundPortName, timeout: pingTimeout)) {
      registry.send(kForegroundPortName, kSyncRequestMessage);
      return BackgroundRunOutcome.delegated;
    }
    final AppGraph graph;
    try {
      graph = await openGraph();
    } catch (_) {
      return BackgroundRunOutcome.failed;
    }
    final profile = await graph.restoreSession();
    if (profile == null ||
        graph.deviceRevoked.value ||
        await graph.session.refreshToken() == null) {
      return BackgroundRunOutcome.noSession;
    }
    if (graph.outbox.total == 0) return BackgroundRunOutcome.nothingToSync;
    final result = await graph.engine.sync();
    await graph.flush();
    return result.stoppedUnauthorized || result.halted
        ? BackgroundRunOutcome.stopped
        : BackgroundRunOutcome.synced;
  } finally {
    registry.release(kBackgroundPortName);
  }
}

/// App start: wait until a background run that already owns the store
/// has finished (bounded by [maxWait]; a run that takes longer is
/// abandoned by WorkManager after its own limit anyway).
Future<void> waitForBackgroundSync(
  ProcessRegistry registry, {
  Duration maxWait = const Duration(seconds: 20),
  Duration poll = const Duration(milliseconds: 200),
  Future<void> Function(Duration)? sleep,
}) async {
  final wait = sleep ?? Future<void>.delayed;
  var waited = Duration.zero;
  while (waited < maxWait &&
      await registry.isAlive(kBackgroundPortName, timeout: poll)) {
    await wait(poll);
    waited += poll;
  }
}

/// Turns the periodic background job on or off (WorkManager on the
/// device; a recorder in tests).
abstract interface class BackgroundSyncControl {
  Future<void> enable();
  Future<void> disable();
}

/// In-memory [ProcessRegistry] for tests (one "process", many isolates).
class MemoryProcessRegistry implements ProcessRegistry {
  final Map<String, void Function(Object? message)?> _claims = {};

  /// Names whose holder "died" without releasing (stale claims).
  final Set<String> dead = {};

  @override
  bool claim(String name, {void Function(Object? message)? onMessage}) {
    if (_claims.containsKey(name)) return false;
    _claims[name] = onMessage;
    return true;
  }

  @override
  Future<bool> isAlive(String name, {Duration? timeout}) async {
    if (!_claims.containsKey(name)) return false;
    if (dead.contains(name)) {
      release(name);
      return false;
    }
    return true;
  }

  @override
  bool isClaimed(String name) => _claims.containsKey(name);

  @override
  bool send(String name, Object? message) {
    if (!_claims.containsKey(name) || dead.contains(name)) return false;
    _claims[name]?.call(message);
    return true;
  }

  @override
  void release(String name) {
    _claims.remove(name);
    dead.remove(name);
  }
}

/// The app UI's side of the handshake: claims [kForegroundPortName] (so a
/// worker in the same process delegates instead of opening the store) and
/// runs [onSyncRequest] when a worker asks for a sync.
class ForegroundPresence {
  ForegroundPresence(this.registry);

  final ProcessRegistry registry;

  /// Set once the graph is open (the scheduler's `requestSync`).
  void Function()? onSyncRequest;

  Future<void> claim() async {
    if (registry.claim(kForegroundPortName, onMessage: _onMessage)) return;
    // A name left by a UI isolate that died: the ping removes it.
    if (!await registry.isAlive(kForegroundPortName)) {
      registry.claim(kForegroundPortName, onMessage: _onMessage);
    }
  }

  void _onMessage(Object? message) {
    if (message == kSyncRequestMessage) onSyncRequest?.call();
  }
}
