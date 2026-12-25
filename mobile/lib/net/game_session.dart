/// Unified ChangeNotifier session controller for Solo vs Bots, LAN Host, and LAN Guest.

import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:wakelock_plus/wakelock_plus.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

import '../core/game_engine.dart';
import '../core/models.dart';
import 'lan_discovery.dart';
import 'lan_host_server.dart';

class GameSession extends ChangeNotifier {
  NumUpGameEngine? _hostEngine;
  LanHostServer? _hostServer;
  LanDiscoveryService? _discovery;
  WebSocketChannel? _guestChannel;
  StreamSubscription? _guestSub;

  GameStateSnapshot? _state;
  String? _lanAddress;
  int? _lanPort;
  String? _lastError;
  bool _isSolo = false;

  GameStateSnapshot? get state => _state;
  String? get lanAddress => _lanAddress;
  int? get lanPort => _lanPort;
  String? get lastError => _lastError;
  bool get isSolo => _isSolo;
  bool get isHostingLan => _hostServer != null;
  String? get qrJoinUri =>
      (_lanAddress != null && _lanPort != null) ? 'numup://$_lanAddress:$_lanPort' : null;

  void clearError() {
    _lastError = null;
    notifyListeners();
  }

  Future<void> startSolo({
    required String playerName,
    GameSettings settings = const GameSettings(),
    List<BotSkill> bots = const [BotSkill.casual, BotSkill.expert],
  }) async {
    await leave();
    _isSolo = true;
    final engine = NumUpGameEngine(
      roomId: 'SOLO',
      roomName: "$playerName's Table",
      hostId: 'host',
      hostName: playerName,
      settings: settings,
    );
    for (final b in bots) {
      if (engine.playerCount < settings.maxPlayers) {
        engine.addBot('host', b);
      }
    }
    _hostEngine = engine;
    _hostServer = LanHostServer(
      engine: engine,
      onHostState: _applySnapshot,
    );
    await _hostServer!.start(bindAddress: InternetAddress.loopbackIPv4, port: 0);
    _applySnapshot(engine.snapshotFor('host'));
  }

  Future<void> hostLanRoom({
    required String playerName,
    required String roomName,
    required LanDiscoveryService discovery,
    GameSettings settings = const GameSettings(),
    InternetAddress? bindAddress,
  }) async {
    await leave();
    _isSolo = false;
    _discovery = discovery;
    final engine = NumUpGameEngine(
      roomId: DateTime.now().millisecondsSinceEpoch.toRadixString(36).toUpperCase().substring(2),
      roomName: roomName.trim().isEmpty ? "$playerName's Table" : roomName.trim(),
      hostId: 'host',
      hostName: playerName,
      settings: settings,
    );
    _hostEngine = engine;
    _hostServer = LanHostServer(
      engine: engine,
      onHostState: _applySnapshot,
    );
    _lanPort = await _hostServer!.start(bindAddress: bindAddress ?? InternetAddress.anyIPv4, port: 0);
    _lanAddress = bindAddress == InternetAddress.loopbackIPv4
        ? '127.0.0.1'
        : await LanHostServer.resolveLocalIpv4();

    await discovery.startAdvertising(
      roomName: engine.roomName,
      ipAddress: _lanAddress!,
      port: _lanPort!,
      players: engine.playerCount,
      maxPlayers: settings.maxPlayers,
      layout: settings.layoutLabel,
    );
    try {
      await WakelockPlus.enable();
    } catch (_) {}

    _applySnapshot(engine.snapshotFor('host'));
  }

  Future<void> joinLanRoom({
    required String host,
    required int port,
    required String playerName,
  }) async {
    await leave();
    _isSolo = false;
    final uri = Uri(
      scheme: 'ws',
      host: host,
      port: port,
      path: '/ws',
      queryParameters: {'name': playerName},
    );
    final channel = WebSocketChannel.connect(uri);
    await channel.ready;
    _guestChannel = channel;
    _guestSub = channel.stream.listen(
      (raw) {
        try {
          final msg = jsonDecode(raw as String) as Map<String, dynamic>;
          if (msg['type'] == 'state' && msg['state'] != null) {
            _applySnapshot(GameStateSnapshot.fromJson(msg['state'] as Map<String, dynamic>));
          } else if (msg['error'] != null) {
            _lastError = msg['error'].toString();
            notifyListeners();
          }
        } catch (_) {}
      },
      onDone: () {
        if (_state != null) {
          final wasAbandoned = _state!.abandoned;
          _state = null;
          _lastError = wasAbandoned
              ? 'Host closed the room.'
              : 'Lost connection to the host!';
          notifyListeners();
        }
      },
      onError: (_) {
        _state = null;
        _lastError = 'Connection to host was interrupted.';
        notifyListeners();
      },
    );
    try {
      await WakelockPlus.enable();
    } catch (_) {}
  }

  void _applySnapshot(GameStateSnapshot snap) {
    _state = snap;
    notifyListeners();
  }

  // ---- Host-Only Lobby Controls ----
  void updateSettings(GameSettings next) => _hostAction(() {
        _hostEngine!.updateSettings('host', next);
      });

  void addBot(BotSkill skill) => _hostAction(() {
        _hostEngine!.addBot('host', skill);
      });

  void removeBot(String botId) => _hostAction(() {
        _hostEngine!.removeBot('host', botId);
      });

  void updateBotSkill(String botId, BotSkill skill) => _hostAction(() {
        _hostEngine!.updateBotSkill('host', botId, skill);
      });

  void startGame() => _hostAction(() {
        _hostEngine!.startGame('host');
      });

  void backToLobby() => _hostAction(() {
        _hostEngine!.backToLobby('host');
      });

  // ---- Player Gameplay Actions (Host or Guest) ----
  void submitEquation(List<String> cardIds, {bool passTurn = false}) {
    if (_hostEngine != null) {
      _hostAction(() => _hostEngine!.submitEquation('host', cardIds, passTurn: passTurn));
    } else {
      _guestChannel?.sink.add(jsonEncode({
        'action': 'submit',
        'cardIds': cardIds,
        'pass': passTurn,
      }));
    }
  }

  void submitCycle(List<String> discardIds) {
    if (_hostEngine != null) {
      _hostAction(() => _hostEngine!.submitCycle('host', discardIds));
    } else {
      _guestChannel?.sink.add(jsonEncode({
        'action': 'cycle',
        'discardIds': discardIds,
      }));
    }
  }

  void drawReplacement(CardType pileType) {
    if (_hostEngine != null) {
      _hostAction(() => _hostEngine!.drawReplacement('host', pileType));
    } else {
      _guestChannel?.sink.add(jsonEncode({
        'action': 'draw_replacement',
        'pileType': pileType == CardType.operatorCard ? 'OP' : 'N',
      }));
    }
  }

  void placeReplacement(int slotIndex) {
    if (_hostEngine != null) {
      _hostAction(() => _hostEngine!.placeReplacement('host', slotIndex));
    } else {
      _guestChannel?.sink.add(jsonEncode({
        'action': 'place_replacement',
        'slotIndex': slotIndex,
      }));
    }
  }

  void _hostAction(void Function() fn) {
    try {
      fn();
      _lastError = null;
      _hostServer?.broadcastAll();
    } catch (e) {
      _lastError = e.toString().replaceFirst('Bad state: ', '');
      notifyListeners();
    }
  }

  Future<void> leave() async {
    await _guestSub?.cancel();
    _guestSub = null;
    await _guestChannel?.sink.close();
    _guestChannel = null;
    await _discovery?.stopAdvertising();
    _discovery = null;
    await _hostServer?.stop();
    _hostServer = null;
    _hostEngine = null;
    _lanAddress = null;
    _lanPort = null;
    _state = null;
    _lastError = null;
    try {
      await WakelockPlus.disable();
    } catch (_) {}
    notifyListeners();
  }
}
