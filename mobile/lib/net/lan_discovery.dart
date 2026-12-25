/// Cross-platform mDNS / Bonjour LAN room discovery & advertising via bonsoir.

import 'dart:async';

import 'package:bonsoir/bonsoir.dart';

const String kNumUpMdnsType = '_numup._tcp';

class DiscoveredLanRoom {
  final String id;
  final String name;
  final String host;
  final int port;
  final int players;
  final int maxPlayers;
  final String layout;

  const DiscoveredLanRoom({
    required this.id,
    required this.name,
    required this.host,
    required this.port,
    required this.players,
    required this.maxPlayers,
    required this.layout,
  });

  String get wsUrl => 'ws://$host:$port/ws';
}

class LanDiscoveryService {
  BonsoirDiscovery? _discovery;
  BonsoirBroadcast? _broadcast;
  final Map<String, DiscoveredLanRoom> _rooms = {};
  final _roomsController = StreamController<List<DiscoveredLanRoom>>.broadcast();

  Stream<List<DiscoveredLanRoom>> get roomsStream => _roomsController.stream;
  List<DiscoveredLanRoom> get currentRooms => _rooms.values.toList();

  Future<void> startBrowsing() async {
    await stopBrowsing();
    try {
      final disc = BonsoirDiscovery(type: kNumUpMdnsType);
      await disc.ready;
      disc.eventStream?.listen((event) {
        final svc = event.service;
        if (svc == null) return;
        if (event.type == BonsoirDiscoveryEventType.discoveryServiceFound) {
          svc.resolve(disc.serviceResolver);
        } else if (event.type == BonsoirDiscoveryEventType.discoveryServiceResolved) {
          final resolved = svc as ResolvedBonsoirService;
          final host = resolved.host;
          if (host != null && host.isNotEmpty) {
            final attrs = resolved.attributes;
            _rooms[resolved.name] = DiscoveredLanRoom(
              id: resolved.name,
              name: attrs['roomName'] ?? resolved.name,
              host: host,
              port: resolved.port,
              players: int.tryParse(attrs['players'] ?? '1') ?? 1,
              maxPlayers: int.tryParse(attrs['maxPlayers'] ?? '4') ?? 4,
              layout: attrs['layout'] ?? 'NN op N',
            );
            _roomsController.add(currentRooms);
          }
        } else if (event.type == BonsoirDiscoveryEventType.discoveryServiceLost) {
          _rooms.remove(svc.name);
          _roomsController.add(currentRooms);
        }
      });
      await disc.start();
      _discovery = disc;
    } catch (_) {
      // Gracefully degrade on platforms/sandboxes where mDNS is unavailable
    }
  }

  Future<void> stopBrowsing() async {
    try {
      await _discovery?.stop();
    } catch (_) {}
    _discovery = null;
    _rooms.clear();
  }

  Future<void> startAdvertising({
    required String roomName,
    required int port,
    required int players,
    required int maxPlayers,
    required String layout,
  }) async {
    await stopAdvertising();
    try {
      final service = BonsoirService(
        name: roomName,
        type: kNumUpMdnsType,
        port: port,
        attributes: {
          'roomName': roomName,
          'players': '$players',
          'maxPlayers': '$maxPlayers',
          'layout': layout,
        },
      );
      final bcast = BonsoirBroadcast(service: service);
      await bcast.ready;
      await bcast.start();
      _broadcast = bcast;
    } catch (_) {
      // QR / manual IP join still works even if mDNS is blocked on Wi-Fi
    }
  }

  Future<void> stopAdvertising() async {
    try {
      await _broadcast?.stop();
    } catch (_) {}
    _broadcast = null;
  }

  Future<void> dispose() async {
    await stopBrowsing();
    await stopAdvertising();
    await _roomsController.close();
  }
}
