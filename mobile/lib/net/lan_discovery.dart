// Cross-platform mDNS / Bonjour LAN room discovery & advertising via bonsoir 7.x.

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
      await disc.initialize();
      disc.eventStream?.listen((event) {
        switch (event) {
          case BonsoirDiscoveryServiceFoundEvent():
            event.service.resolve(disc.serviceResolver);
          case BonsoirDiscoveryServiceResolvedEvent():
            final svc = event.service;
            final attrs = svc.attributes;
            // Prefer explicit IPv4 attribute over .local mDNS hostname (more reliable on Android)
            final ipAttr = attrs['ip'];
            final host = (ipAttr != null && ipAttr.isNotEmpty) ? ipAttr : svc.hostname;
            if (host != null && host.isNotEmpty) {
              _rooms[svc.name] = DiscoveredLanRoom(
                id: svc.name,
                name: attrs['roomName'] ?? svc.name,
                host: host,
                port: svc.port,
                players: int.tryParse(attrs['players'] ?? '1') ?? 1,
                maxPlayers: int.tryParse(attrs['maxPlayers'] ?? '4') ?? 4,
                layout: attrs['layout'] ?? 'NN op N',
              );
              _roomsController.add(currentRooms);
            }
          case BonsoirDiscoveryServiceLostEvent():
            _rooms.remove(event.service.name);
            _roomsController.add(currentRooms);
          default:
            break;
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
    required String ipAddress,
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
          'ip': ipAddress,
          'players': '$players',
          'maxPlayers': '$maxPlayers',
          'layout': layout,
        },
      );
      final bcast = BonsoirBroadcast(service: service);
      await bcast.initialize();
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
