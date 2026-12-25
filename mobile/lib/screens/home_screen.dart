/// Screen 1 — Home / Foyer (matches Screen 1 graphical UI mockup).

import 'dart:io' show Platform;

import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter/material.dart';

import '../core/app_version.dart';
import '../net/game_session.dart';
import '../net/lan_discovery.dart';
import '../services/profile_service.dart';
import '../services/sound_service.dart';
import '../theme/numup_theme.dart';
import 'qr_scanner_screen.dart';

class HomeScreen extends StatefulWidget {
  final ProfileService profile;
  final SoundService sound;
  final LanDiscoveryService discovery;
  final GameSession session;

  const HomeScreen({
    super.key,
    required this.profile,
    required this.sound,
    required this.discovery,
    required this.session,
  });

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  List<DiscoveredLanRoom> _nearby = [];

  @override
  void initState() {
    super.initState();
    widget.discovery.startBrowsing();
    widget.discovery.roomsStream.listen((rooms) {
      if (mounted) setState(() => _nearby = rooms);
    });
  }

  Future<void> _editNameDialog() async {
    final ctrl = TextEditingController(text: widget.profile.playerName);
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: NumUpColors.surface,
        title: const Text('Player Name'),
        content: TextField(
          controller: ctrl,
          autofocus: true,
          maxLength: 20,
          textInputAction: TextInputAction.done,
          onSubmitted: (_) => Navigator.pop(ctx, true),
          decoration: const InputDecoration(hintText: 'Enter your name'),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Save')),
        ],
      ),
    );
    if (ok == true) {
      await widget.profile.setPlayerName(ctrl.text);
    }
  }

  Future<void> _connectLan(String host, int port) async {
    try {
      await widget.session.joinLanRoom(
        host: host,
        port: port,
        playerName: widget.profile.playerName,
      );
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Could not connect to $host:$port — $e')),
        );
      }
    }
  }

  Future<void> _scanQrAndJoin() async {
    final result = await Navigator.push<(String, int)>(
      context,
      MaterialPageRoute(builder: (_) => const QrScannerScreen()),
    );
    if (result != null && mounted) {
      await _connectLan(result.$1, result.$2);
    }
  }

  Future<void> _joinManualDialog() async {
    final hostCtrl = TextEditingController();
    final portCtrl = TextEditingController();
    final canScan = !kIsWeb && (Platform.isAndroid || Platform.isIOS);
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: NumUpColors.surface,
        title: const Text('Join LAN Game'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            if (canScan) ...[
              SizedBox(
                width: double.infinity,
                child: FilledButton.icon(
                  style: FilledButton.styleFrom(
                    backgroundColor: NumUpColors.sky,
                    foregroundColor: NumUpColors.bgDeep,
                  ),
                  onPressed: () {
                    Navigator.pop(ctx, false);
                    _scanQrAndJoin();
                  },
                  icon: const Icon(Icons.qr_code_scanner),
                  label: const Text('Scan Host QR Code', style: TextStyle(fontWeight: FontWeight.w800)),
                ),
              ),
              const SizedBox(height: 12),
              const Text('— or enter manually —', style: TextStyle(fontSize: 12, color: NumUpColors.muted)),
              const SizedBox(height: 10),
            ],
            TextField(
              controller: hostCtrl,
              decoration: const InputDecoration(
                labelText: 'Host IP (or numup://ip:port)',
                hintText: 'e.g. 192.168.1.42',
              ),
            ),
            const SizedBox(height: 10),
            TextField(
              controller: portCtrl,
              keyboardType: TextInputType.number,
              textInputAction: TextInputAction.done,
              onSubmitted: (_) => Navigator.pop(ctx, true),
              decoration: const InputDecoration(
                labelText: 'Port',
                hintText: 'Shown on Host QR screen',
              ),
            ),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Join')),
        ],
      ),
    );
    if (ok == true && mounted) {
      final rawHost = hostCtrl.text.trim();
      final parsedUri = parseNumUpJoinUri(rawHost);
      if (parsedUri != null) {
        await _connectLan(parsedUri.$1, parsedUri.$2);
        return;
      }
      final port = int.tryParse(portCtrl.text.trim());
      if (rawHost.isEmpty || port == null) return;
      await _connectLan(rawHost, port);
    }
  }

  void _showRulesSheet() {
    showModalBottomSheet(
      context: context,
      backgroundColor: NumUpColors.surface,
      isScrollControlled: true,
      useSafeArea: true,
      showDragHandle: true,
      builder: (ctx) => SafeArea(
        top: false,
        child: ConstrainedBox(
          constraints: BoxConstraints(
            maxHeight: MediaQuery.of(ctx).size.height * 0.72,
          ),
          child: const SingleChildScrollView(
            padding: EdgeInsets.fromLTRB(20, 4, 20, 28),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                Text('How to Play NumUp', style: TextStyle(fontSize: 20, fontWeight: FontWeight.w800)),
                SizedBox(height: 12),
                Text('• Hand: Always 4 Number cards (0–9) + 2 Operator cards (+, −, ×, ÷).'),
                SizedBox(height: 6),
                Text('• Solve Simultaneously: Build an equation (≥1 operator, strict BODMAS/PEMDAS, negatives allowed, adjacent digits form compound numbers) closest to the Table Target.'),
                SizedBox(height: 6),
                Text('• Scoring (First to 15): Exact = +3 pts • Closest = +1 pt • All-In (all 6 cards) = +1 bonus if you win / −1 pt if you miss • Time Up = −1 pt (all scores floor at 0).'),
                SizedBox(height: 6),
                Text('• Optional Discard: Discard up to 1 unused Number & 1 unused Operator before drawing back up to 4N/2O.'),
                SizedBox(height: 6),
                Text('• Table Replace: Winners go first (2 cards on Exact), furthest-from-target goes last (catch-up!). Draw face-up and cover a matching slot.'),
                SizedBox(height: 8),
              ],
            ),
          ),
        ),
      ),
    );
  }

  void _showSettingsSheet() {
    showModalBottomSheet(
      context: context,
      backgroundColor: NumUpColors.surface,
      isScrollControlled: true,
      useSafeArea: true,
      showDragHandle: true,
      builder: (_) => SafeArea(
        top: false,
        child: ListenableBuilder(
          listenable: widget.profile,
          builder: (_, __) => SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(20, 4, 20, 28),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Text('Audio & Haptics', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w800)),
                const SizedBox(height: 8),
                SwitchListTile(
                  title: const Text('Sound Effects'),
                  value: widget.profile.soundEnabled,
                  onChanged: (v) {
                    widget.profile.setSound(v);
                    widget.sound.soundEnabled = v;
                  },
                ),
                SwitchListTile(
                  title: const Text('Haptic Feedback'),
                  value: widget.profile.hapticsEnabled,
                  onChanged: (v) {
                    widget.profile.setHaptics(v);
                    widget.sound.hapticsEnabled = v;
                  },
                ),
                const SizedBox(height: 8),
                const Text(
                  'NumUp v$kAppVersion',
                  style: TextStyle(fontSize: 11.5, color: NumUpColors.muted),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: numUpTableBackground(),
      child: SafeArea(
        child: LayoutBuilder(
          builder: (context, constraints) {
            final compact = constraints.maxHeight < 580;
            final nearbyWidget = _nearby.isEmpty
                ? Container(
                    width: double.infinity,
                    alignment: Alignment.center,
                    padding: const EdgeInsets.all(14),
                    decoration: BoxDecoration(
                      color: NumUpColors.surface.withValues(alpha: 0.55),
                      borderRadius: BorderRadius.circular(12),
                      border: Border.all(color: NumUpColors.border),
                    ),
                    child: const Text(
                      'Scanning local Wi-Fi for hosted NumUp tables…',
                      style: TextStyle(color: NumUpColors.muted, fontSize: 13),
                    ),
                  )
                : ListView.separated(
                    shrinkWrap: compact,
                    physics: compact ? const NeverScrollableScrollPhysics() : null,
                    itemCount: _nearby.length,
                    separatorBuilder: (_, __) => const SizedBox(height: 8),
                    itemBuilder: (_, idx) {
                      final r = _nearby[idx];
                      return Container(
                        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                        decoration: BoxDecoration(
                          color: NumUpColors.surface,
                          borderRadius: BorderRadius.circular(12),
                          border: Border.all(color: NumUpColors.border),
                        ),
                        child: Row(
                          children: [
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(r.name, style: const TextStyle(fontWeight: FontWeight.w700)),
                                  Text(
                                    '${r.players}/${r.maxPlayers} Players • ${r.layout}',
                                    style: const TextStyle(color: NumUpColors.muted, fontSize: 12),
                                  ),
                                ],
                              ),
                            ),
                            FilledButton(
                              style: FilledButton.styleFrom(
                                backgroundColor: NumUpColors.sky,
                                foregroundColor: NumUpColors.bgDeep,
                              ),
                              onPressed: () => _connectLan(r.host, r.port),
                              child: const Text('Join'),
                            ),
                          ],
                        ),
                      );
                    },
                  );

            final content = Center(
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 460),
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(20, 12, 20, 16),
                  child: Column(
                    mainAxisSize: compact ? MainAxisSize.min : MainAxisSize.max,
                    children: [
                      const SizedBox(height: 8),
                      // NumUp Logo
                      Container(
                        padding: const EdgeInsets.all(10),
                        decoration: BoxDecoration(
                          color: Colors.white,
                          borderRadius: BorderRadius.circular(20),
                          boxShadow: [
                            BoxShadow(
                              color: NumUpColors.sky.withValues(alpha: 0.22),
                              blurRadius: 24,
                            ),
                          ],
                        ),
                        child: Image.asset(
                          'assets/images/numup_logo.png',
                          height: compact ? 64 : 86,
                          errorBuilder: (_, __, ___) => const Text(
                            'NumUp',
                            style: TextStyle(
                              fontSize: 32,
                              fontWeight: FontWeight.w900,
                              color: NumUpColors.bgDeep,
                            ),
                          ),
                        ),
                      ),
                      const SizedBox(height: 18),

                      // Player Profile Card
                      ListenableBuilder(
                        listenable: widget.profile,
                        builder: (_, __) => InkWell(
                          onTap: _editNameDialog,
                          borderRadius: BorderRadius.circular(14),
                          child: Container(
                            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                            decoration: BoxDecoration(
                              color: NumUpColors.surface,
                              borderRadius: BorderRadius.circular(14),
                              border: Border.all(color: NumUpColors.border),
                            ),
                            child: Row(
                              children: [
                                const CircleAvatar(
                                  backgroundColor: NumUpColors.skyDark,
                                  child: Icon(Icons.person, color: Colors.white),
                                ),
                                const SizedBox(width: 12),
                                Expanded(
                                  child: Row(
                                    children: [
                                      Flexible(
                                        child: Text(
                                          widget.profile.playerName,
                                          style: const TextStyle(
                                            fontSize: 17,
                                            fontWeight: FontWeight.w700,
                                          ),
                                          overflow: TextOverflow.ellipsis,
                                        ),
                                      ),
                                      const SizedBox(width: 6),
                                      const Icon(Icons.edit, size: 15, color: NumUpColors.muted),
                                    ],
                                  ),
                                ),
                                Container(
                                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                                  decoration: BoxDecoration(
                                    color: NumUpColors.bgDeep,
                                    borderRadius: BorderRadius.circular(999),
                                    border: Border.all(color: NumUpColors.emerald.withValues(alpha: 0.5)),
                                  ),
                                  child: Text(
                                    '${widget.profile.gamesWon}W / ${widget.profile.gamesPlayed}G',
                                    style: const TextStyle(
                                      color: NumUpColors.emerald,
                                      fontWeight: FontWeight.w700,
                                      fontSize: 13,
                                    ),
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ),
                      ),
                      const SizedBox(height: 16),

                      // Primary Action Buttons
                      SizedBox(
                        width: double.infinity,
                        height: 52,
                        child: FilledButton.icon(
                          style: FilledButton.styleFrom(
                            backgroundColor: NumUpColors.sky,
                            foregroundColor: NumUpColors.bgDeep,
                            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                          ),
                          onPressed: () {
                            widget.sound.cardSnap();
                            widget.session.hostLanRoom(
                              playerName: widget.profile.playerName,
                              roomName: "${widget.profile.playerName}'s Table",
                              discovery: widget.discovery,
                            );
                          },
                          icon: const Icon(Icons.add_circle_outline),
                          label: const Text('HOST LAN GAME', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 15)),
                        ),
                      ),
                      const SizedBox(height: 10),
                      SizedBox(
                        width: double.infinity,
                        height: 50,
                        child: OutlinedButton.icon(
                          style: OutlinedButton.styleFrom(
                            backgroundColor: NumUpColors.surface,
                            foregroundColor: NumUpColors.text,
                            side: const BorderSide(color: NumUpColors.border),
                            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                          ),
                          onPressed: _joinManualDialog,
                          icon: const Icon(Icons.wifi_find, color: NumUpColors.sky),
                          label: const Text('JOIN LAN GAME', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 15)),
                        ),
                      ),
                      const SizedBox(height: 10),
                      SizedBox(
                        width: double.infinity,
                        height: 50,
                        child: OutlinedButton.icon(
                          style: OutlinedButton.styleFrom(
                            backgroundColor: NumUpColors.emeraldDark.withValues(alpha: 0.2),
                            foregroundColor: NumUpColors.emerald,
                            side: BorderSide(color: NumUpColors.emerald.withValues(alpha: 0.5)),
                            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                          ),
                          onPressed: () {
                            widget.sound.cardSnap();
                            widget.session.startSolo(playerName: widget.profile.playerName);
                          },
                          icon: const Icon(Icons.smart_toy_outlined),
                          label: const Text('SOLO VS BOTS', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 15)),
                        ),
                      ),
                      const SizedBox(height: 18),

                      // Nearby Games on Wi-Fi (mDNS)
                      Row(
                        children: [
                          const Text(
                            'NEARBY GAMES ON WI-FI',
                            style: TextStyle(
                              fontSize: 12,
                              fontWeight: FontWeight.w700,
                              letterSpacing: 1.0,
                              color: NumUpColors.muted,
                            ),
                          ),
                          const SizedBox(width: 8),
                          Container(
                            width: 8,
                            height: 8,
                            decoration: const BoxDecoration(
                              color: NumUpColors.sky,
                              shape: BoxShape.circle,
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 8),
                      if (compact) nearbyWidget else Expanded(child: nearbyWidget),

                      // Bottom Bar (Rules & Settings)
                      const Divider(color: NumUpColors.border, height: 18),
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceEvenly,
                        children: [
                          TextButton.icon(
                            onPressed: _showRulesSheet,
                            icon: const Icon(Icons.menu_book_outlined, size: 18),
                            label: const Text('Rules'),
                          ),
                          TextButton.icon(
                            onPressed: _showSettingsSheet,
                            icon: const Icon(Icons.settings_outlined, size: 18),
                            label: const Text('Settings / Sound'),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
              ),
            );

            return compact ? SingleChildScrollView(child: content) : content;
          },
        ),
      ),
    );
  }
}
