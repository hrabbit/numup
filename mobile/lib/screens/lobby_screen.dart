/// Screen 2 — LAN Room Lobby (matches Screen 2 graphical UI mockup).

import 'package:flutter/material.dart';
import 'package:qr_flutter/qr_flutter.dart';

import '../core/models.dart';
import '../net/game_session.dart';
import '../services/sound_service.dart';
import '../theme/numup_theme.dart';

class LobbyScreen extends StatefulWidget {
  final GameSession session;
  final SoundService sound;

  const LobbyScreen({super.key, required this.session, required this.sound});

  @override
  State<LobbyScreen> createState() => _LobbyScreenState();
}

class _LobbyScreenState extends State<LobbyScreen> {
  void _showQrDialog(GameStateSnapshot snap) {
    final uri = widget.session.qrJoinUri;
    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: NumUpColors.surface,
        title: const Text('Join via LAN / QR'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            if (uri != null)
              Container(
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(12),
                ),
                child: SizedBox(
                  width: 180,
                  height: 180,
                  child: QrImageView(data: uri, size: 180),
                ),
              ),
            const SizedBox(height: 12),
            Text(
              'IP: ${widget.session.lanAddress ?? 'Local'}  •  Port: ${widget.session.lanPort ?? '-'}',
              style: const TextStyle(fontWeight: FontWeight.w700, color: NumUpColors.sky),
            ),
            const SizedBox(height: 6),
            const Text(
              'Players on the same Wi-Fi will also see this table automatically under Nearby Games.',
              textAlign: TextAlign.center,
              style: TextStyle(fontSize: 12, color: NumUpColors.muted),
            ),
          ],
        ),
        actions: [
          FilledButton(onPressed: () => Navigator.pop(ctx), child: const Text('Done')),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final snap = widget.session.state!;
    final s = snap.settings;
    final isHost = snap.isHost;

    return Container(
      decoration: numUpTableBackground(),
      child: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 520),
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  // Top Bar
                  Row(
                    children: [
                      TextButton.icon(
                        onPressed: () => widget.session.leave(),
                        icon: const Icon(Icons.arrow_back_ios, size: 16),
                        label: const Text('Leave'),
                      ),
                      Expanded(
                        child: Text(
                          snap.roomName,
                          textAlign: TextAlign.center,
                          style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800),
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                      if (isHost && !widget.session.isSolo)
                        IconButton.filledTonal(
                          onPressed: () => _showQrDialog(snap),
                          icon: const Icon(Icons.qr_code_2),
                          tooltip: 'LAN IP & QR Code',
                        )
                      else
                        const SizedBox(width: 48),
                    ],
                  ),
                  const SizedBox(height: 6),

                  // Rule Pills
                  Wrap(
                    alignment: WrapAlignment.center,
                    spacing: 6,
                    runSpacing: 6,
                    children: [
                      _chip(s.layoutLabel),
                      _chip(s.roundSeconds > 0 ? '${s.roundSeconds}s Clock' : 'Unlimited'),
                      _chip(s.replacementSeconds > 0 ? 'Replace: ${s.replacementSeconds}s' : 'Replace: ∞'),
                      _chip('First to ${s.targetScore}'),
                    ],
                  ),
                  const SizedBox(height: 12),

                  // 2-Column Seat Grid
                  Expanded(
                    child: GridView.builder(
                      itemCount: s.maxPlayers,
                      gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
                        crossAxisCount: 2,
                        mainAxisSpacing: 10,
                        crossAxisSpacing: 10,
                        childAspectRatio: 1.35,
                      ),
                      itemBuilder: (_, idx) {
                        if (idx < snap.players.length) {
                          final p = snap.players[idx];
                          return Container(
                            padding: const EdgeInsets.all(10),
                            decoration: BoxDecoration(
                              color: NumUpColors.surface,
                              borderRadius: BorderRadius.circular(14),
                              border: Border.all(color: NumUpColors.border),
                            ),
                            child: Stack(
                              children: [
                                if (isHost && p.isBot)
                                  Positioned(
                                    top: -6,
                                    right: -6,
                                    child: IconButton(
                                      icon: const Icon(Icons.close, size: 16, color: NumUpColors.muted),
                                      onPressed: () => widget.session.removeBot(p.playerId),
                                    ),
                                  ),
                                Center(
                                  child: Column(
                                    mainAxisSize: MainAxisSize.min,
                                    children: [
                                      Icon(
                                        p.isBot
                                            ? Icons.smart_toy
                                            : (p.playerId == snap.hostId
                                                ? Icons.workspace_premium
                                                : Icons.smartphone),
                                        color: p.playerId == snap.hostId
                                            ? NumUpColors.amber
                                            : (p.isBot ? NumUpColors.sky : NumUpColors.emerald),
                                        size: 28,
                                      ),
                                      const SizedBox(height: 4),
                                      Text(
                                        p.name,
                                        style: const TextStyle(fontWeight: FontWeight.w800),
                                        overflow: TextOverflow.ellipsis,
                                      ),
                                      const SizedBox(height: 4),
                                      if (isHost && p.isBot)
                                        PopupMenuButton<BotSkill>(
                                          color: NumUpColors.surfaceAlt,
                                          onSelected: (skill) {
                                            widget.sound.cardSnap();
                                            widget.session.updateBotSkill(p.playerId, skill);
                                          },
                                          itemBuilder: (_) => BotSkill.values
                                              .map((sk) => PopupMenuItem<BotSkill>(
                                                    value: sk,
                                                    child: Row(
                                                      children: [
                                                        Icon(
                                                          sk == p.skill ? Icons.check : Icons.smart_toy,
                                                          size: 15,
                                                          color: sk == p.skill ? NumUpColors.emerald : NumUpColors.sky,
                                                        ),
                                                        const SizedBox(width: 8),
                                                        Text(botSkillLabel(sk)),
                                                      ],
                                                    ),
                                                  ))
                                              .toList(),
                                          child: Container(
                                            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                                            decoration: BoxDecoration(
                                              color: NumUpColors.amber.withValues(alpha: 0.14),
                                              borderRadius: BorderRadius.circular(999),
                                              border: Border.all(color: NumUpColors.amber.withValues(alpha: 0.5)),
                                            ),
                                            child: Row(
                                              mainAxisSize: MainAxisSize.min,
                                              children: [
                                                Flexible(
                                                  child: Text(
                                                    botSkillLabel(p.skill),
                                                    overflow: TextOverflow.ellipsis,
                                                    style: const TextStyle(
                                                      fontSize: 11,
                                                      color: NumUpColors.amber,
                                                      fontWeight: FontWeight.w700,
                                                    ),
                                                  ),
                                                ),
                                                const Icon(Icons.arrow_drop_down, size: 15, color: NumUpColors.amber),
                                              ],
                                            ),
                                          ),
                                        )
                                      else
                                        Text(
                                          p.isBot
                                              ? botSkillLabel(p.skill)
                                              : (p.playerId == snap.hostId ? 'Host' : 'Ready ✓'),
                                          style: TextStyle(
                                            fontSize: 11,
                                            color: p.isBot ? NumUpColors.amber : NumUpColors.emerald,
                                            fontWeight: FontWeight.w600,
                                          ),
                                        ),
                                    ],
                                  ),
                                ),
                              ],
                            ),
                          );
                        }

                        // Open Seat with inline Bot Skill picker
                        return Container(
                          padding: const EdgeInsets.all(8),
                          decoration: BoxDecoration(
                            color: NumUpColors.bgDeep.withValues(alpha: 0.5),
                            borderRadius: BorderRadius.circular(14),
                            border: Border.all(color: NumUpColors.border, style: BorderStyle.solid),
                          ),
                          child: Column(
                            mainAxisAlignment: MainAxisAlignment.center,
                            children: [
                              const Text('+ Open Seat', style: TextStyle(color: NumUpColors.muted, fontSize: 12)),
                              if (isHost) ...[
                                const SizedBox(height: 6),
                                PopupMenuButton<BotSkill>(
                                  color: NumUpColors.surfaceAlt,
                                  onSelected: (skill) {
                                    widget.sound.cardSnap();
                                    widget.session.addBot(skill);
                                  },
                                  itemBuilder: (_) => BotSkill.values
                                      .map((sk) => PopupMenuItem<BotSkill>(
                                            value: sk,
                                            child: Row(
                                              children: [
                                                const Icon(Icons.smart_toy, size: 16, color: NumUpColors.sky),
                                                const SizedBox(width: 8),
                                                Text(botSkillLabel(sk)),
                                              ],
                                            ),
                                          ))
                                      .toList(),
                                  child: Container(
                                    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                                    decoration: BoxDecoration(
                                      color: NumUpColors.surfaceAlt,
                                      borderRadius: BorderRadius.circular(999),
                                      border: Border.all(color: NumUpColors.sky.withValues(alpha: 0.6)),
                                    ),
                                    child: const Row(
                                      mainAxisSize: MainAxisSize.min,
                                      children: [
                                        Text(
                                          '+ Add Bot',
                                          style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: NumUpColors.sky),
                                        ),
                                        SizedBox(width: 2),
                                        Icon(Icons.arrow_drop_down, size: 18, color: NumUpColors.sky),
                                      ],
                                    ),
                                  ),
                                ),
                              ],
                            ],
                          ),
                        );
                      },
                    ),
                  ),

                  // Host Table Settings Panel
                  if (isHost) ...[
                    const SizedBox(height: 8),
                    Container(
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        color: NumUpColors.surface,
                        borderRadius: BorderRadius.circular(14),
                        border: Border.all(color: NumUpColors.border),
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const Text('Table Settings', style: TextStyle(fontWeight: FontWeight.w800)),
                          const SizedBox(height: 8),
                          Row(
                            children: [
                              Expanded(
                                child: _dropdown<TableLayoutType>(
                                  label: 'Layout',
                                  value: s.tableLayout,
                                  items: const [
                                    DropdownMenuItem(value: TableLayoutType.nnOpN, child: Text('NN op N')),
                                    DropdownMenuItem(value: TableLayoutType.nnOpNOpN, child: Text('NN op N op N')),
                                  ],
                                  onChanged: (v) => widget.session.updateSettings(s.copyWith(tableLayout: v)),
                                ),
                              ),
                              const SizedBox(width: 8),
                              Expanded(
                                child: _dropdown<int>(
                                  label: 'Round Timer',
                                  value: s.roundSeconds,
                                  items: const [
                                    DropdownMenuItem(value: 0, child: Text('Unlimited')),
                                    DropdownMenuItem(value: 45, child: Text('45s')),
                                    DropdownMenuItem(value: 60, child: Text('60s')),
                                    DropdownMenuItem(value: 90, child: Text('90s')),
                                    DropdownMenuItem(value: 120, child: Text('120s')),
                                  ],
                                  onChanged: (v) => widget.session.updateSettings(s.copyWith(roundSeconds: v)),
                                ),
                              ),
                            ],
                          ),
                          const SizedBox(height: 8),
                          Row(
                            children: [
                              Expanded(
                                child: _dropdown<int>(
                                  label: 'Replace Timer',
                                  value: s.replacementSeconds,
                                  items: const [
                                    DropdownMenuItem(value: 0, child: Text('Unlimited')),
                                    DropdownMenuItem(value: 10, child: Text('10s')),
                                    DropdownMenuItem(value: 15, child: Text('15s')),
                                    DropdownMenuItem(value: 30, child: Text('30s')),
                                    DropdownMenuItem(value: 60, child: Text('60s')),
                                  ],
                                  onChanged: (v) => widget.session.updateSettings(s.copyWith(replacementSeconds: v)),
                                ),
                              ),
                              const SizedBox(width: 8),
                              Expanded(
                                child: _dropdown<int>(
                                  label: 'Target Score',
                                  value: s.targetScore,
                                  items: const [
                                    DropdownMenuItem(value: 10, child: Text('10 pts')),
                                    DropdownMenuItem(value: 15, child: Text('15 pts')),
                                    DropdownMenuItem(value: 20, child: Text('20 pts')),
                                  ],
                                  onChanged: (v) => widget.session.updateSettings(s.copyWith(targetScore: v)),
                                ),
                              ),
                            ],
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 10),
                    SizedBox(
                      height: 50,
                      child: FilledButton(
                        style: FilledButton.styleFrom(
                          backgroundColor: NumUpColors.sky,
                          foregroundColor: NumUpColors.bgDeep,
                          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                        ),
                        onPressed: snap.players.length >= 2
                            ? () {
                                widget.sound.cardSlide();
                                widget.session.startGame();
                              }
                            : null,
                        child: const Text('START GAME', style: TextStyle(fontWeight: FontWeight.w900, fontSize: 16)),
                      ),
                    ),
                  ] else
                    const Padding(
                      padding: EdgeInsets.all(14),
                      child: Text(
                        'Waiting for host to start the game…',
                        textAlign: TextAlign.center,
                        style: TextStyle(color: NumUpColors.muted),
                      ),
                    ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }

  Widget _chip(String text) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
        decoration: BoxDecoration(
          color: NumUpColors.surfaceAlt,
          borderRadius: BorderRadius.circular(999),
          border: Border.all(color: NumUpColors.border),
        ),
        child: Text(text, style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600)),
      );

  Widget _dropdown<T>({
    required String label,
    required T value,
    required List<DropdownMenuItem<T>> items,
    required void Function(T?) onChanged,
  }) {
    return InputDecorator(
      decoration: InputDecoration(
        labelText: label,
        contentPadding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      ),
      child: DropdownButtonHideUnderline(
        child: DropdownButton<T>(
          value: value,
          isDense: true,
          isExpanded: true,
          dropdownColor: NumUpColors.surfaceAlt,
          items: items,
          onChanged: onChanged,
        ),
      ),
    );
  }
}
