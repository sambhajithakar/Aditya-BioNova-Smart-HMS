/// Background sync (WorkManager wake-up while the app is closed): one
/// writer for the sealed store, never without a valid session, the job is
/// on only while a signed-in user has queued work. SYNTHETIC data only.
library;

import 'dart:convert';
import 'dart:isolate';
import 'dart:ui' show IsolateNameServer;

import 'package:aditya_bionova_mobile/app_graph.dart';
import 'package:aditya_bionova_mobile/auth/session.dart';
import 'package:aditya_bionova_mobile/store/local_store.dart';
import 'package:aditya_bionova_mobile/sync/background_sync.dart';
import 'package:aditya_bionova_mobile/sync/isolate_registry.dart';
import 'package:aditya_bionova_mobile/sync/outbox.dart';
import 'package:flutter_test/flutter_test.dart';

import 'fake_transport.dart';

class RecordingControl implements BackgroundSyncControl {
  final List<String> calls = [];

  @override
  Future<void> enable() async => calls.add('enable');

  @override
  Future<void> disable() async => calls.add('disable');
}

const _profile = SessionProfile(userId: 'u1', role: 'nurse');

/// The sealed document as the previous app session left it: one queued op.
Map<String, dynamic> _docWithOp() {
  final outbox = Outbox()
    ..enqueue(
      entity: 'queue_entry',
      method: 'POST',
      path: '/opd/queue',
      payload: {'patient_id': 'p1', 'branch_id': 'b1'},
      dedupeKey: 'q-p1',
      userId: 'u1',
    );
  return {'outbox': jsonDecode(outbox.toJson())};
}

void main() {
  late MemoryTokenStore tokens;
  late MemoryLocalStore store;
  late MemoryProcessRegistry registry;
  late FakeTransport server;
  var opened = 0;

  setUp(() {
    tokens = MemoryTokenStore();
    store = MemoryLocalStore(_docWithOp());
    registry = MemoryProcessRegistry();
    opened = 0;
    server = FakeTransport((c) async => json({'id': 'q1'}, status: 201));
  });

  Future<void> signedIn() =>
      Session(tokens)
          .save(accessToken: 'AT', refreshToken: 'RT', profile: _profile);

  Future<AppGraph> open() {
    opened++;
    return AppGraph.open(
      baseUrl: 'http://test',
      transportOverride: server,
      tokenStore: tokens,
      store: store,
    );
  }

  Future<BackgroundRunOutcome> run() => runBackgroundSync(
    registry: registry,
    openGraph: open,
    pingTimeout: const Duration(milliseconds: 50),
  );

  List<Object?> storedOps() =>
      ((store.doc['outbox'] as Map)['ops'] as List).toList();

  test('signed in with queued work: pushes and seals the result', () async {
    await signedIn();
    expect(await run(), BackgroundRunOutcome.synced);
    expect(server.calls.single.route, 'POST /opd/queue');
    expect(server.calls.single.headers!['Authorization'], 'Bearer AT');
    expect(storedOps(), isEmpty, reason: 'written back to the sealed store');
    expect(registry.isClaimed(kBackgroundPortName), isFalse);
  });

  test('never syncs without a valid session', () async {
    // signed out (no tokens, no profile)
    expect(await run(), BackgroundRunOutcome.noSession);
    // expired: profile kept, tokens dropped
    await signedIn();
    await Session(tokens).expire();
    expect(await run(), BackgroundRunOutcome.noSession);
    expect(server.calls, isEmpty);
    expect(storedOps(), hasLength(1), reason: 'queued work is kept');
  });

  test(
    'a session that cannot be renewed stops the run; nothing dropped',
    () async {
      await signedIn();
      server = FakeTransport(
        (c) async => c.path == '/auth/refresh'
            ? json({'detail': 'Refresh token expired'}, status: 401)
            : json({'detail': 'Token expired'}, status: 401),
      );
      expect(await run(), BackgroundRunOutcome.stopped);
      expect(storedOps(), hasLength(1));
    },
  );

  test('nothing queued: returns without sending', () async {
    await signedIn();
    store = MemoryLocalStore();
    expect(await run(), BackgroundRunOutcome.nothingToSync);
    expect(server.calls, isEmpty);
  });

  test('app UI alive in the process: delegated, store never opened', () async {
    await signedIn();
    final presence = ForegroundPresence(registry);
    var asked = 0;
    presence.onSyncRequest = () => asked++;
    await presence.claim();
    expect(await run(), BackgroundRunOutcome.delegated);
    expect(asked, 1);
    expect(opened, 0, reason: 'one writer for the sealed store');
    expect(server.calls, isEmpty);
  });

  test(
    'a stale UI claim (dead isolate) does not block background sync',
    () async {
      await signedIn();
      registry.claim(kForegroundPortName);
      registry.dead.add(kForegroundPortName);
      expect(await run(), BackgroundRunOutcome.synced);
      expect(registry.isClaimed(kForegroundPortName), isFalse);
    },
  );

  test('a second run while one holds the store is busy', () async {
    await signedIn();
    registry.claim(kBackgroundPortName);
    expect(await run(), BackgroundRunOutcome.busy);
    expect(opened, 0);
    // ...but a stale background claim is taken over
    registry.dead.add(kBackgroundPortName);
    expect(await run(), BackgroundRunOutcome.synced);
  });

  test(
    'a store that cannot be opened reports failed (WorkManager retries)',
    () async {
      final outcome = await runBackgroundSync(
        registry: registry,
        openGraph: () async => throw StateError('keystore busy'),
      );
      expect(outcome, BackgroundRunOutcome.failed);
      expect(registry.isClaimed(kBackgroundPortName), isFalse);
    },
  );

  test('app start waits for a running background sync (bounded)', () async {
    registry.claim(kBackgroundPortName);
    final waits = <Duration>[];
    var polls = 0;
    await waitForBackgroundSync(
      registry,
      sleep: (d) async {
        waits.add(d);
        if (++polls == 3) registry.release(kBackgroundPortName);
      },
    );
    expect(waits, hasLength(3));
    registry.claim(kBackgroundPortName);
    waits.clear();
    await waitForBackgroundSync(
      registry,
      maxWait: const Duration(seconds: 1),
      sleep: (d) async => waits.add(d),
    );
    expect(waits, hasLength(5), reason: 'never waits forever');
  });

  group('job toggle', () {
    Future<(AppGraph, RecordingControl)> graph({bool withOp = false}) async {
      final control = RecordingControl();
      final g = await AppGraph.open(
        baseUrl: 'http://test',
        transportOverride: server,
        tokenStore: tokens,
        store: withOp ? store : MemoryLocalStore(),
        backgroundSync: control,
      );
      return (g, control);
    }

    test(
      'on while a signed-in user has queued work, off when drained',
      () async {
        await signedIn();
        final (g, control) = await graph(withOp: true);
        expect(control.calls, ['enable']);
        await g.engine.sync();
        await pumpEventQueue();
        expect(control.calls, ['enable', 'disable']);
      },
    );

    test('never on without a session; off after sign-out', () async {
      final (g, control) = await graph();
      g.outbox.enqueue(
        entity: 'queue_entry',
        method: 'POST',
        path: '/opd/queue',
        payload: {'patient_id': 'p1'},
        dedupeKey: 'x',
      );
      await pumpEventQueue();
      expect(control.calls, ['disable'], reason: 'no session: stays off');

      await signedIn();
      await g.onSignedIn(_profile);
      expect(control.calls.last, 'enable');
      await g.signOut();
      expect(control.calls.last, 'disable');
    });
  });

  group('IsolateNameServer registry', () {
    const name = 'hms.test-port';

    tearDown(() => IsolateNameServer.removePortNameMapping(name));

    test('claim / ping / release', () async {
      final a = IsolateNameRegistry();
      final b = IsolateNameRegistry();
      final got = <Object?>[];
      expect(a.claim(name, onMessage: got.add), isTrue);
      expect(b.claim(name), isFalse, reason: 'held by another isolate');
      expect(await b.isAlive(name), isTrue);
      expect(b.send(name, kSyncRequestMessage), isTrue);
      await pumpEventQueue();
      expect(got, [kSyncRequestMessage]);
      a.release(name);
      expect(b.isClaimed(name), isFalse);
    });

    test('a stale name (closed port) is detected and removed', () async {
      final dead = ReceivePort();
      IsolateNameServer.registerPortWithName(dead.sendPort, name);
      dead.close();
      final r = IsolateNameRegistry();
      expect(
        await r.isAlive(name, timeout: const Duration(milliseconds: 50)),
        isFalse,
      );
      expect(r.isClaimed(name), isFalse);
      expect(r.claim(name), isTrue);
      r.release(name);
    });
  });
}
