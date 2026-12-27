/// Transient 409 handling: "Idempotency-Key in progress", "Concurrent
/// update; retry the request" and lock timeouts are retried with bounded
/// backoff and the SAME key — in the online API client and in the sync
/// engine — while a real conflict still goes to the conflict screen.
library;

import 'package:aditya_bionova_mobile/api/client.dart';
import 'package:aditya_bionova_mobile/api/transport.dart';
import 'package:aditya_bionova_mobile/auth/session.dart';
import 'package:aditya_bionova_mobile/l10n/l10n.dart';
import 'package:aditya_bionova_mobile/screens/sync_widgets.dart';
import 'package:aditya_bionova_mobile/sync/conflict.dart';
import 'package:aditya_bionova_mobile/sync/engine.dart';
import 'package:aditya_bionova_mobile/sync/outbox.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';

import 'fake_transport.dart';

const _inProgress = 'A request with this Idempotency-Key is in progress';

ApiResponse _conflict(
  String detail, {
  Map<String, String> headers = const {},
}) => json({'detail': detail}, status: 409, headers: headers);

void main() {
  group('classifier', () {
    test('transient: in progress, busy, concurrent update, races, lock', () {
      for (final detail in [
        _inProgress,
        'Idempotency-Key busy, retry',
        'Concurrent update; retry the request',
        'UHID race, please retry',
        'Token race, please retry',
        'This capture is being recorded; retry',
        'lock timeout',
      ]) {
        expect(_conflict(detail).transientConflict, isTrue, reason: detail);
      }
      expect(json({}, status: 423).transientConflict, isTrue);
      expect(
        _conflict('x', headers: {'retry-after': '2'}).transientConflict,
        isTrue,
        reason: 'the server asked to come back later',
      );
    });

    test('real conflicts are not transient', () {
      for (final detail in [
        'Idempotency-Key reused with a different payload',
        'Order is stopped',
        'Emergency visit ER-0001 is closed',
        'Conflicts with an existing record',
        'Patient is discharged',
        'row changed underneath',
      ]) {
        expect(_conflict(detail).transientConflict, isFalse, reason: detail);
      }
      expect(
        json({
          'detail': {'message': 'Possible duplicate', 'candidates': []},
        }, status: 409).transientConflict,
        isFalse,
      );
      expect(
        json({'detail': _inProgress}, status: 422).transientConflict,
        isFalse,
      );
      expect(json({'detail': 'retry'}, status: 200).transientConflict, isFalse);
    });

    test('backoff doubles, honours Retry-After, is capped', () {
      expect(HmsClient.transientDelay(1), const Duration(milliseconds: 500));
      expect(HmsClient.transientDelay(2), const Duration(seconds: 1));
      expect(HmsClient.transientDelay(3), const Duration(seconds: 2));
      expect(
        HmsClient.transientDelay(1, retryAfter: const Duration(seconds: 3)),
        const Duration(seconds: 3),
      );
      expect(
        HmsClient.transientDelay(1, retryAfter: const Duration(minutes: 1)),
        HmsClient.transientCap,
      );
    });
  });

  group('online client', () {
    late Session session;
    final waits = <Duration>[];

    setUp(() async {
      waits.clear();
      session = Session(MemoryTokenStore());
      await session.save(accessToken: 'AT', refreshToken: 'RT');
    });

    HmsClient client(FakeTransport t) => HmsClient(
      transport: t,
      session: session,
      sleep: (d) async => waits.add(d),
    );

    test('in progress twice, then the replayed answer: same key', () async {
      var n = 0;
      final t = FakeTransport(
        (c) async =>
            ++n <= 2 ? _conflict(_inProgress) : json({'id': 'm1'}, status: 201),
      );
      final res = await client(t).request(
        'POST',
        '/ipd/mar/o1/administer',
        body: {'status': 'given'},
        extraHeaders: {'Idempotency-Key': 'key-1'},
      );
      expect(res, {'id': 'm1'});
      expect(t.calls, hasLength(3));
      expect(t.calls.map((c) => c.headers?['Idempotency-Key']).toSet(), {
        'key-1',
      });
      expect(t.calls.map((c) => c.body).toSet(), hasLength(1));
      expect(waits, [
        const Duration(milliseconds: 500),
        const Duration(seconds: 1),
      ]);
    });

    test(
      'bounded: gives up after transientRetries and surfaces the 409',
      () async {
        final t = FakeTransport(
          (c) async => _conflict('Concurrent update; retry the request'),
        );
        await expectLater(
          client(t).request('POST', '/er/visits', body: const {}),
          throwsA(isA<ApiException>().having((e) => e.status, 'status', 409)),
        );
        expect(t.calls, hasLength(1 + HmsClient.transientRetries));
        expect(waits, hasLength(HmsClient.transientRetries));
      },
    );

    test('a real conflict is not retried', () async {
      final t = FakeTransport((c) async => _conflict('Order is stopped'));
      await expectLater(
        client(t).request('POST', '/ipd/mar/o1/administer', body: const {}),
        throwsA(
          isA<ApiException>().having(
            (e) => e.detail,
            'detail',
            'Order is stopped',
          ),
        ),
      );
      expect(t.calls, hasLength(1));
      expect(waits, isEmpty);
    });
  });

  group('sync engine', () {
    late Session session;
    late Outbox outbox;
    late DateTime now;

    setUp(() async {
      session = Session(MemoryTokenStore());
      await session.save(accessToken: 'tok', refreshToken: 'ref');
      outbox = Outbox();
      now = DateTime.utc(2026, 12, 27, 8);
    });

    OutboxOp queue() => outbox.enqueue(
      entity: 'queue_entry',
      method: 'POST',
      path: '/opd/queue',
      payload: {'patient_id': 'p1', 'branch_id': 'b1'},
      dedupeKey: 'k1',
      baseVersion: 0,
    );

    SyncEngine engine(FakeTransport t) => SyncEngine(
      transport: t,
      session: session,
      outbox: outbox,
      clock: () => now,
    );

    test('transient 409: kept with backoff (no conflict), then the same '
        'key succeeds', () async {
      final op = queue();
      var n = 0;
      final t = FakeTransport(
        (c) async =>
            ++n == 1 ? _conflict(_inProgress) : json({'id': 'q1'}, status: 201),
      );
      final e = engine(t);
      final first = await e.sync();
      expect(first.conflicts, isEmpty);
      expect(first.failed, 1);
      expect(op.status, OpStatus.failed);
      expect(op.conflictReason, isNull);
      expect(op.transientConflicts, 1);
      expect(op.nextAttemptAt!.isAfter(now), isTrue);
      final l = lookupAppLocalizations(const Locale('en'));
      expect(humanError(l, op), l.errStillProcessing);

      // backoff not elapsed: not re-sent
      await e.sync();
      expect(t.calls, hasLength(1));

      now = now.add(const Duration(minutes: 1));
      final second = await e.sync();
      expect(second.pushed, 1);
      expect(outbox.total, 0);
      expect(t.calls, hasLength(2));
      expect(t.calls.last.headers!['Idempotency-Key'], op.id);
    });

    test('Retry-After on a transient 409 is honoured', () async {
      final op = queue();
      final t = FakeTransport(
        (c) async => _conflict(_inProgress, headers: {'retry-after': '120'}),
      );
      await engine(t).sync();
      expect(
        op.nextAttemptAt!.difference(now),
        greaterThanOrEqualTo(const Duration(seconds: 120)),
      );
    });

    test('bounded: parked as Action required after the limit', () async {
      final op = queue();
      final t = FakeTransport((c) async => _conflict(_inProgress));
      final e = engine(t);
      for (var i = 0; i <= Outbox.maxTransientConflicts; i++) {
        await e.sync();
        now = now.add(const Duration(hours: 1));
      }
      expect(t.calls, hasLength(Outbox.maxTransientConflicts + 1));
      expect(op.status, OpStatus.conflicted);
      expect(op.conflictReason, ConflictReason.maxAttempts);
      // no further automatic sends
      await e.sync();
      expect(t.calls, hasLength(Outbox.maxTransientConflicts + 1));
      // "Retry now" gives a fresh budget, same key
      expect(outbox.retryNow(op), isTrue);
      expect(op.transientConflicts, 0);
    });

    test('a real 409 still opens the conflict screen', () async {
      final op = queue();
      final t = FakeTransport((c) async => _conflict('row changed underneath'));
      final result = await engine(t).sync();
      expect(result.conflicts.single.kind, ConflictKind.versionMismatch);
      expect(op.status, OpStatus.conflicted);
      expect(op.transientConflicts, 0);
    });

    test('the transient counter survives a restart', () {
      final op = queue()..transientConflicts = 3;
      final restored = OutboxOp.fromJson(op.toJson());
      expect(restored.transientConflicts, 3);
      expect(
        OutboxOp.fromJson(queue().toJson()..remove('transientConflicts'))
            .transientConflicts,
        0,
      );
    });
  });
}
