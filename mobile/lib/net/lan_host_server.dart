/// Local LAN WebSocket host server running directly on the host phone/tablet/desktop.

import 'dart:async';
import 'dart:convert';
import 'dart:io';

import '../core/game_engine.dart';
import '../core/models.dart';

class LanHostServer {
  final NumUpGameEngine engine;
  final void Function(GameStateSnapshot hostSnapshot) onHostState;

  HttpServer? _server;
  Timer? _ticker;
  final Map<String, WebSocket> _guestSockets = {};
  int _guestSeq = 0;

  LanHostServer({
    required this.engine,
    required this.onHostState,
  });

  int get port => _server?.port ?? 0;
  bool get isRunning => _server != null;

  /// Start the authoritative LAN WebSocket server.
  /// Pass [bindAddress] = InternetAddress.loopbackIPv4 for tests or anyIPv4 for Wi-Fi LAN.
  Future<int> start({
    InternetAddress? bindAddress,
    int port = 0,
  }) async {
    final addr = bindAddress ?? InternetAddress.anyIPv4;
    _server = await HttpServer.bind(addr, port);
    _server!.listen(_handleRequest);
    _ticker = Timer.periodic(const Duration(milliseconds: 500), (_) {
      if (engine.tick(DateTime.now())) {
        broadcastAll();
      }
    });
    return _server!.port;
  }

  /// Return the best non-loopback IPv4 address on this device for QR / manual LAN join.
  static Future<String> resolveLocalIpv4() async {
    try {
      final interfaces = await NetworkInterface.list(
        type: InternetAddressType.IPv4,
        includeLoopback: false,
      );
      for (final iface in interfaces) {
        for (final addr in iface.addresses) {
          if (!addr.isLoopback && !addr.address.startsWith('169.254.')) {
            return addr.address;
          }
        }
      }
    } catch (_) {}
    return '127.0.0.1';
  }

  Future<void> _handleRequest(HttpRequest req) async {
    if (req.uri.path == '/ws' && WebSocketTransformer.isUpgradeRequest(req)) {
      final name = (req.uri.queryParameters['name'] ?? 'Guest').trim();
      final ws = await WebSocketTransformer.upgrade(req);
      // Active WebSocket heartbeat: detects silent Wi-Fi drops / app kills within ~5-10s
      ws.pingInterval = const Duration(seconds: 5);
      _guestSeq++;
      final pid = 'guest_$_guestSeq';
      try {
        engine.addHumanPlayer(pid, name.isEmpty ? 'Guest $_guestSeq' : name);
      } catch (e) {
        ws.add(jsonEncode({'error': e.toString()}));
        await ws.close();
        return;
      }

      _guestSockets[pid] = ws;
      broadcastAll();

      ws.listen(
        (raw) => _handleGuestMessage(pid, raw),
        onDone: () {
          _guestSockets.remove(pid);
          engine.handlePlayerDisconnect(pid);
          broadcastAll();
        },
        onError: (_) {
          _guestSockets.remove(pid);
          engine.handlePlayerDisconnect(pid);
          broadcastAll();
        },
      );
      return;
    }

    req.response.statusCode = HttpStatus.notFound;
    await req.response.close();
  }

  void _handleGuestMessage(String pid, dynamic raw) {
    try {
      final msg = jsonDecode(raw as String) as Map<String, dynamic>;
      final action = msg['action'] as String?;
      switch (action) {
        case 'submit':
          final ids = ((msg['cardIds'] as List?) ?? const []).cast<String>();
          final pass = msg['pass'] as bool? ?? false;
          engine.submitEquation(pid, ids, passTurn: pass);
          break;
        case 'cycle':
          final ids = ((msg['discardIds'] as List?) ?? const []).cast<String>();
          engine.submitCycle(pid, ids);
          break;
        case 'draw_replacement':
          final pt = msg['pileType'] == 'OP' ? CardType.operatorCard : CardType.number;
          engine.drawReplacement(pid, pt);
          break;
        case 'place_replacement':
          final slot = (msg['slotIndex'] as num).toInt();
          engine.placeReplacement(pid, slot);
          break;
        default:
          _sendError(pid, 'Unknown action: $action');
          return;
      }
      broadcastAll();
    } catch (e) {
      _sendError(pid, e.toString().replaceFirst('Bad state: ', ''));
    }
  }

  void _sendError(String pid, String message) {
    final ws = _guestSockets[pid];
    if (ws != null && ws.readyState == WebSocket.open) {
      ws.add(jsonEncode({'type': 'error', 'error': message}));
    }
  }

  void broadcastAll() {
    onHostState(engine.snapshotFor(engine.hostId));
    for (final entry in List.of(_guestSockets.entries)) {
      final ws = entry.value;
      if (ws.readyState == WebSocket.open) {
        final snap = engine.snapshotFor(entry.key);
        ws.add(jsonEncode({'type': 'state', 'state': snap.toJson()}));
      }
    }
  }

  Future<void> stop() async {
    _ticker?.cancel();
    _ticker = null;
    engine.abandoned = true;
    broadcastAll();
    for (final ws in _guestSockets.values) {
      try {
        await ws.close();
      } catch (_) {}
    }
    _guestSockets.clear();
    await _server?.close(force: true);
    _server = null;
  }
}
