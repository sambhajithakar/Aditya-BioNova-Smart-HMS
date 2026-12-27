/// [ProcessRegistry] backed by Dart's process-wide `IsolateNameServer`:
/// every Flutter engine in the Android process (the app UI and a
/// WorkManager worker) shares it. A claim is a named `SendPort`; a ping
/// with a reply port tells a live holder from a stale name left behind by
/// an isolate that died, which is then removed.
library;

import 'dart:async';
import 'dart:isolate';
import 'dart:ui' show IsolateNameServer;

import 'background_sync.dart';

const String _ping = 'hms.ping';
const String _pong = 'hms.pong';

class IsolateNameRegistry implements ProcessRegistry {
  final Map<String, ReceivePort> _mine = {};

  @override
  bool claim(String name, {void Function(Object? message)? onMessage}) {
    if (_mine.containsKey(name)) return true;
    final port = ReceivePort();
    if (!IsolateNameServer.registerPortWithName(port.sendPort, name)) {
      port.close();
      return false;
    }
    _mine[name] = port;
    port.listen((message) {
      if (message is List &&
          message.length == 2 &&
          message[0] == _ping &&
          message[1] is SendPort) {
        (message[1] as SendPort).send(_pong);
        return;
      }
      onMessage?.call(message);
    });
    return true;
  }

  @override
  Future<bool> isAlive(
    String name, {
    Duration timeout = const Duration(seconds: 2),
  }) async {
    if (_mine.containsKey(name)) return true;
    final target = IsolateNameServer.lookupPortByName(name);
    if (target == null) return false;
    final reply = ReceivePort();
    try {
      target.send([_ping, reply.sendPort]);
      await reply.first.timeout(timeout);
      return true;
    } on TimeoutException {
      // The holder died without releasing: drop the stale name.
      if (IsolateNameServer.lookupPortByName(name) == target) {
        IsolateNameServer.removePortNameMapping(name);
      }
      return false;
    } finally {
      reply.close();
    }
  }

  @override
  bool isClaimed(String name) =>
      IsolateNameServer.lookupPortByName(name) != null;

  @override
  bool send(String name, Object? message) {
    final target = IsolateNameServer.lookupPortByName(name);
    if (target == null) return false;
    target.send(message);
    return true;
  }

  @override
  void release(String name) {
    final port = _mine.remove(name);
    if (port == null) return;
    if (IsolateNameServer.lookupPortByName(name) == port.sendPort) {
      IsolateNameServer.removePortNameMapping(name);
    }
    port.close();
  }
}
