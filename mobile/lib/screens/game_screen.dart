/// Screens 3 & 4 — Zero-Scroll Portrait Active Play, Table Replacement,
/// Round Results & Optional Discard, and Game Over.

import 'dart:async';
import 'dart:math' as math;

import 'package:confetti/confetti.dart';
import 'package:flutter/material.dart';

import '../core/models.dart';
import '../core/solver.dart';
import '../net/game_session.dart';
import '../services/profile_service.dart';
import '../services/sound_service.dart';
import '../theme/numup_theme.dart';
import '../widgets/playing_card_widget.dart';

class GameScreen extends StatefulWidget {
  final GameSession session;
  final SoundService sound;
  final ProfileService profile;

  const GameScreen({
    super.key,
    required this.session,
    required this.sound,
    required this.profile,
  });

  @override
  State<GameScreen> createState() => _GameScreenState();
}

class _GameScreenState extends State<GameScreen> {
  final List<String> _equationCardIds = [];
  final Set<String> _cycleDiscardIds = {};
  late final ConfettiController _confetti;

  Timer? _clockTimer;
  double? _displayTimeLeft;
  DateTime _clockAnchor = DateTime.now();
  double _anchorLeft = 0;
  int _lastTickSecond = -1;
  String? _lastRoundKey;
  bool _recordedVictory = false;

  @override
  void initState() {
    super.initState();
    _confetti = ConfettiController(duration: const Duration(milliseconds: 1400));
    widget.session.addListener(_onSessionChange);
    _onSessionChange();
  }

  @override
  void dispose() {
    widget.session.removeListener(_onSessionChange);
    _clockTimer?.cancel();
    _confetti.dispose();
    super.dispose();
  }

  void _onSessionChange() {
    final snap = widget.session.state;
    if (snap == null) return;

    final key = '${snap.phase.name}_${snap.roundNumber}';
    if (key != _lastRoundKey) {
      _lastRoundKey = key;
      _equationCardIds.clear();
      _cycleDiscardIds.clear();
      _lastTickSecond = -1;

      if (snap.phase == GamePhase.solving) {
        _recordedVictory = false;
        widget.sound.cardSlide();
      } else if (snap.phase == GamePhase.cycling) {
        final me = snap.me;
        if (me != null) {
          if (me.fullHandDelta == 1) {
            widget.sound.allInFanfare();
            _confetti.play();
          } else if (me.distance == 0) {
            widget.sound.exactChime();
            _confetti.play();
          } else if (me.timedOut || me.fullHandDelta == -1) {
            widget.sound.timeoutBuzz();
          }
        }
      } else if (snap.phase == GamePhase.gameOver && !_recordedVictory) {
        _recordedVictory = true;
        final won = snap.winnerIds.contains(snap.viewerId);
        widget.profile.recordGame(won: won);
        if (won) {
          widget.sound.allInFanfare();
          _confetti.play();
        }
      }
    }

    _syncClock(snap);
    if (mounted) setState(() {});
  }

  void _syncClock(GameStateSnapshot snap) {
    _clockTimer?.cancel();
    final unlimited = (snap.phase == GamePhase.solving && snap.settings.roundSeconds == 0) ||
        (snap.phase == GamePhase.replacing && snap.settings.replacementSeconds == 0);
    if (unlimited || snap.timeLeft == null) {
      _displayTimeLeft = null;
      return;
    }
    _clockAnchor = DateTime.now();
    _anchorLeft = snap.timeLeft!;
    _displayTimeLeft = _anchorLeft;

    _clockTimer = Timer.periodic(const Duration(milliseconds: 250), (_) {
      final elapsed = DateTime.now().difference(_clockAnchor).inMilliseconds / 1000.0;
      final rem = math.max(0.0, _anchorLeft - elapsed);
      final sec = rem.ceil();
      if (sec <= 10 && sec > 0 && sec != _lastTickSecond) {
        _lastTickSecond = sec;
        widget.sound.tick();
      }
      if (mounted) setState(() => _displayTimeLeft = rem);
    });
  }

  void _insertOrMove(String cardId, int targetIdx) {
    final existing = _equationCardIds.indexOf(cardId);
    if (existing != -1) {
      _equationCardIds.removeAt(existing);
      if (targetIdx > existing) targetIdx--;
    }
    final clamped = targetIdx.clamp(0, _equationCardIds.length);
    _equationCardIds.insert(clamped, cardId);
    widget.sound.cardSnap();
    setState(() {});
  }

  void _returnToHand(String cardId) {
    if (_equationCardIds.remove(cardId)) {
      widget.sound.cardSlide();
      setState(() {});
    }
  }

  void _showScoresSheet(GameStateSnapshot snap) {
    final sorted = List.of(snap.players)..sort((a, b) => b.score.compareTo(a.score));
    showModalBottomSheet(
      context: context,
      backgroundColor: NumUpColors.surface,
      builder: (_) => Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(
              'Scoreboard (First to ${snap.settings.targetScore})',
              style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800),
            ),
            const SizedBox(height: 12),
            for (final p in sorted)
              Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: Column(
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Text(
                          '${p.name}${p.isBot ? ' (${botSkillLabel(p.skill)})' : ''}',
                          style: const TextStyle(fontWeight: FontWeight.w700),
                        ),
                        Text('${p.score} pts', style: const TextStyle(fontWeight: FontWeight.w800, color: NumUpColors.sky)),
                      ],
                    ),
                    const SizedBox(height: 4),
                    LinearProgressIndicator(
                      value: (p.score / snap.settings.targetScore).clamp(0.0, 1.0),
                      backgroundColor: NumUpColors.bgDeep,
                      color: NumUpColors.emerald,
                    ),
                  ],
                ),
              ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final snap = widget.session.state!;
    final me = snap.me;
    final myHand = me?.hand ?? const <CardItem>[];
    final handById = {for (final c in myHand) c.id: c};
    _equationCardIds.removeWhere((id) => !handById.containsKey(id));

    return Container(
      decoration: numUpTableBackground(),
      child: SafeArea(
        child: Stack(
          children: [
            LayoutBuilder(
              builder: (context, constraints) {
                final maxW = math.min(constraints.maxWidth, 560.0);
                // Compute exact 2:3 card width so 6 cards fit on ONE row with zero scroll!
                final cardW = ((maxW - 54) / 6.3).clamp(40.0, 66.0);

                return Center(
                  child: SizedBox(
                    width: maxW,
                    height: constraints.maxHeight,
                    child: Padding(
                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                      child: Column(
                        children: [
                          _buildTopHud(snap),
                          const SizedBox(height: 6),

                          if (snap.phase == GamePhase.cycling)
                            Expanded(child: _buildCyclingView(snap, myHand, cardW))
                          else if (snap.phase == GamePhase.gameOver)
                            Expanded(child: _buildGameOverView(snap))
                          else ...[
                            // Table Equation + Target Hero (always visible!)
                            _buildTableSection(snap, cardW),
                            const SizedBox(height: 6),

                            // Middle Action Zone: SOLVING or REPLACING
                            Expanded(
                              child: snap.phase == GamePhase.solving
                                  ? _buildSolvingSection(snap, me, myHand, handById, cardW)
                                  : _buildReplacingSection(snap, cardW),
                            ),
                            const SizedBox(height: 6),

                            // Bottom Single-Row Hand Tray (always visible!)
                            _buildHandTray(snap, me, myHand, cardW),
                          ],
                        ],
                      ),
                    ),
                  ),
                );
              },
            ),

            // Confetti celebration overlay
            Align(
              alignment: Alignment.topCenter,
              child: ConfettiWidget(
                confettiController: _confetti,
                blastDirectionality: BlastDirectionality.explosive,
                shouldLoop: false,
                colors: const [
                  NumUpColors.sky,
                  NumUpColors.emerald,
                  NumUpColors.amber,
                  NumUpColors.violet,
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildTopHud(GameStateSnapshot snap) {
    final isUnlimited = (snap.phase == GamePhase.solving && snap.settings.roundSeconds == 0) ||
        (snap.phase == GamePhase.replacing && snap.settings.replacementSeconds == 0);
    final clockTxt = isUnlimited
        ? '∞'
        : (_displayTimeLeft != null ? '${_displayTimeLeft!.ceil()}s' : '--');
    final rem = _displayTimeLeft ?? 99;
    final clockColor = !isUnlimited && rem <= 8
        ? NumUpColors.red
        : (!isUnlimited && rem <= 15 ? NumUpColors.amber : NumUpColors.sky);

    return Row(
      children: [
        _hudPill('Rnd ${snap.roundNumber}', NumUpColors.surfaceAlt, NumUpColors.text),
        const SizedBox(width: 6),
        _hudPill('⏱ $clockTxt', NumUpColors.surface, clockColor, borderColor: clockColor),
        const Spacer(),
        InkWell(
          onTap: () => _showScoresSheet(snap),
          borderRadius: BorderRadius.circular(999),
          child: _hudPill('🏆 Scores', NumUpColors.surface, NumUpColors.amber),
        ),
        const SizedBox(width: 4),
        IconButton(
          visualDensity: VisualDensity.compact,
          onPressed: () => widget.session.leave(),
          icon: const Icon(Icons.exit_to_app, size: 20, color: NumUpColors.muted),
          tooltip: 'Leave Game',
        ),
      ],
    );
  }

  Widget _hudPill(String text, Color bg, Color fg, {Color? borderColor}) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: borderColor ?? NumUpColors.border),
      ),
      child: Text(text, style: TextStyle(color: fg, fontWeight: FontWeight.w800, fontSize: 12)),
    );
  }

  Widget _buildTableSection(GameStateSnapshot snap, double cardW) {
    final isMyReplace = snap.phase == GamePhase.replacing && snap.activeReplacer == snap.viewerId;
    final tableCardW = (cardW * 0.92).clamp(36.0, 56.0);

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
      decoration: BoxDecoration(
        color: NumUpColors.surface,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: NumUpColors.border),
      ),
      child: Column(
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              const Text(
                'TABLE EQUATION',
                style: TextStyle(fontSize: 11, fontWeight: FontWeight.w800, color: NumUpColors.muted, letterSpacing: 0.8),
              ),
              Text(
                snap.phase.name.toUpperCase(),
                style: const TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: NumUpColors.sky),
              ),
            ],
          ),
          const SizedBox(height: 6),
          Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Flexible(
                child: Wrap(
                  spacing: 4,
                  alignment: WrapAlignment.center,
                  children: [
                    for (final slot in snap.tableSlots)
                      DragTarget<String>(
                        onWillAcceptWithDetails: (d) =>
                            isMyReplace && slot.legalTarget && d.data == 'PENDING_DRAW',
                        onAcceptWithDetails: (_) {
                          widget.sound.cardSnap();
                          widget.session.placeReplacement(slot.index);
                        },
                        builder: (_, cand, __) => PlayingCardWidget(
                          card: slot.card,
                          width: tableCardW,
                          stackDepth: slot.stackDepth,
                          legalDropTarget: isMyReplace && slot.legalTarget,
                          elevated: cand.isNotEmpty,
                          onTap: (isMyReplace && slot.legalTarget)
                              ? () {
                                  widget.sound.cardSnap();
                                  widget.session.placeReplacement(slot.index);
                                }
                              : null,
                        ),
                      ),
                  ],
                ),
              ),
              const Padding(
                padding: EdgeInsets.symmetric(horizontal: 8),
                child: Text('=', style: TextStyle(fontSize: 24, fontWeight: FontWeight.w900, color: NumUpColors.muted)),
              ),
              // Dominant Glowing TARGET Hero Box
              AnimatedSwitcher(
                duration: const Duration(milliseconds: 220),
                transitionBuilder: (child, anim) => ScaleTransition(scale: anim, child: child),
                child: Container(
                  key: ValueKey(snap.target),
                  constraints: const BoxConstraints(minWidth: 74),
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                  decoration: BoxDecoration(
                    gradient: LinearGradient(
                      colors: [
                        NumUpColors.sky.withValues(alpha: 0.24),
                        NumUpColors.skyDark.withValues(alpha: 0.12),
                      ],
                    ),
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(color: NumUpColors.sky, width: 2),
                    boxShadow: [
                      BoxShadow(color: NumUpColors.sky.withValues(alpha: 0.25), blurRadius: 16),
                    ],
                  ),
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Text('TARGET', style: TextStyle(fontSize: 9, fontWeight: FontWeight.w800, color: NumUpColors.sky, letterSpacing: 1.0)),
                      Text(
                        '${snap.target ?? '--'}',
                        style: const TextStyle(fontSize: 28, fontWeight: FontWeight.w900, height: 1.05),
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildSolvingSection(
    GameStateSnapshot snap,
    PlayerView? me,
    List<CardItem> myHand,
    Map<String, CardItem> handById,
    double cardW,
  ) {
    final alreadySubmitted = me?.submitted ?? false;
    final staged = _equationCardIds.map((id) => handById[id]).whereType<CardItem>().toList();
    final parsed = parseAndEvaluateCards(staged, snap.settings.divisionRule);
    final isExact = parsed.isValid && parsed.value == snap.target;
    final isAllIn = parsed.isValid && myHand.isNotEmpty && staged.length == myHand.length;
    final dist = parsed.isValid && snap.target != null ? (parsed.value! - snap.target!).abs() : null;

    final totalBorder = isExact
        ? NumUpColors.emerald
        : (parsed.isValid ? NumUpColors.sky : (staged.isEmpty ? NumUpColors.border : NumUpColors.amber));

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
      decoration: BoxDecoration(
        color: NumUpColors.surface,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: NumUpColors.border),
      ),
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              const Text(
                'YOUR EQUATION',
                style: TextStyle(fontSize: 11, fontWeight: FontWeight.w800, color: NumUpColors.muted, letterSpacing: 0.8),
              ),
              if (isAllIn)
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
                  decoration: BoxDecoration(
                    color: NumUpColors.amber.withValues(alpha: 0.2),
                    borderRadius: BorderRadius.circular(999),
                    border: Border.all(color: NumUpColors.amber),
                  ),
                  child: const Text(
                    'ALL-IN (+1 / −1)',
                    style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: NumUpColors.amber),
                  ),
                ),
            ],
          ),
          const SizedBox(height: 6),
          Expanded(
            child: Row(
              children: [
                // Drag & Drop Equation Staging Area
                Expanded(
                  child: DragTarget<String>(
                    onWillAcceptWithDetails: (d) => !alreadySubmitted && d.data != 'PENDING_DRAW',
                    onAcceptWithDetails: (d) => _insertOrMove(d.data, _equationCardIds.length),
                    builder: (_, cand, __) => Container(
                      alignment: Alignment.center,
                      padding: const EdgeInsets.all(6),
                      decoration: BoxDecoration(
                        color: cand.isNotEmpty
                            ? NumUpColors.sky.withValues(alpha: 0.1)
                            : NumUpColors.bgDeep,
                        borderRadius: BorderRadius.circular(12),
                        border: Border.all(
                          color: cand.isNotEmpty ? NumUpColors.sky : NumUpColors.border,
                          width: 1.5,
                        ),
                      ),
                      child: alreadySubmitted
                          ? const Text(
                              'Locked in! Waiting for others…',
                              style: TextStyle(color: NumUpColors.emerald, fontWeight: FontWeight.w700),
                            )
                          : staged.isEmpty
                              ? const Text(
                                  'Drag or tap cards below\nAdjacent digits combine (4 + 7 → 47)',
                                  textAlign: TextAlign.center,
                                  style: TextStyle(color: NumUpColors.muted, fontSize: 12),
                                )
                              : Wrap(
                                  spacing: 4,
                                  runSpacing: 4,
                                  alignment: WrapAlignment.center,
                                  children: [
                                    for (var i = 0; i < staged.length; i++)
                                      _buildStagedCard(staged[i], i, (cardW * 0.92).clamp(36.0, 56.0)),
                                  ],
                                ),
                    ),
                  ),
                ),
                const Padding(
                  padding: EdgeInsets.symmetric(horizontal: 6),
                  child: Text('=', style: TextStyle(fontSize: 22, fontWeight: FontWeight.w900, color: NumUpColors.muted)),
                ),
                // Prominent Live YOUR TOTAL Hero Box
                Container(
                  constraints: const BoxConstraints(minWidth: 74),
                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
                  decoration: BoxDecoration(
                    color: isExact
                        ? NumUpColors.emerald.withValues(alpha: 0.15)
                        : NumUpColors.bgDeep,
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(color: totalBorder, width: 2),
                  ),
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Text('YOUR TOTAL', style: TextStyle(fontSize: 8.5, fontWeight: FontWeight.w800, color: NumUpColors.muted)),
                      Text(
                        parsed.isValid ? '${parsed.value}' : (staged.isEmpty ? '—' : '?'),
                        style: TextStyle(
                          fontSize: 24,
                          fontWeight: FontWeight.w900,
                          color: isExact ? NumUpColors.emerald : NumUpColors.text,
                        ),
                      ),
                      Text(
                        isExact
                            ? 'EXACT!'
                            : (dist != null ? 'Off by $dist' : (staged.isEmpty ? 'Add cards' : (parsed.error ?? ''))),
                        style: TextStyle(
                          fontSize: 9.5,
                          fontWeight: FontWeight.w700,
                          color: isExact ? NumUpColors.emerald : (dist != null ? NumUpColors.sky : NumUpColors.amber),
                        ),
                        textAlign: TextAlign.center,
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 6),
          Row(
            children: [
              Expanded(
                child: OutlinedButton(
                  onPressed: (alreadySubmitted || staged.isEmpty)
                      ? null
                      : () {
                          widget.sound.cardSlide();
                          setState(() => _equationCardIds.clear());
                        },
                  child: const Text('Clear'),
                ),
              ),
              const SizedBox(width: 6),
              Expanded(
                child: OutlinedButton(
                  onPressed: alreadySubmitted
                      ? null
                      : () => widget.session.submitEquation(const [], passTurn: true),
                  child: const Text('Pass'),
                ),
              ),
              const SizedBox(width: 6),
              Expanded(
                flex: 2,
                child: FilledButton(
                  style: FilledButton.styleFrom(
                    backgroundColor: NumUpColors.sky,
                    foregroundColor: NumUpColors.bgDeep,
                  ),
                  onPressed: (alreadySubmitted || !parsed.isValid)
                      ? null
                      : () {
                          widget.sound.cardSnap();
                          widget.session.submitEquation(List.of(_equationCardIds));
                        },
                  child: const Text('Lock In', style: TextStyle(fontWeight: FontWeight.w900)),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildStagedCard(CardItem card, int idx, double width) {
    return DragTarget<String>(
      onWillAcceptWithDetails: (d) => d.data != card.id && d.data != 'PENDING_DRAW',
      onAcceptWithDetails: (d) => _insertOrMove(d.data, idx),
      builder: (_, cand, __) => Draggable<String>(
        data: card.id,
        feedback: Material(
          color: Colors.transparent,
          child: PlayingCardWidget(card: card, width: width * 1.08, elevated: true),
        ),
        childWhenDragging: Opacity(
          opacity: 0.35,
          child: PlayingCardWidget(card: card, width: width),
        ),
        child: PlayingCardWidget(
          card: card,
          width: width,
          legalDropTarget: cand.isNotEmpty,
          onTap: () => _returnToHand(card.id),
        ),
      ),
    );
  }

  Widget _buildReplacingSection(GameStateSnapshot snap, double cardW) {
    final isMine = snap.activeReplacer == snap.viewerId;
    final activeP = snap.players.where((p) => p.playerId == snap.activeReplacer).firstOrNull;
    final pending = snap.pendingDrawCard;

    return Container(
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: NumUpColors.surface,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: isMine ? NumUpColors.emerald : NumUpColors.border),
      ),
      child: Center(
        child: !isMine
            ? Text(
                'Waiting for ${activeP?.name ?? 'player'} to replace a table card…',
                style: const TextStyle(color: NumUpColors.muted, fontWeight: FontWeight.w600),
              )
            : pending == null
                ? Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Text(
                        'Your Turn! (${snap.activeReplacementsLeft} replacement${snap.activeReplacementsLeft > 1 ? 's' : ''} left)',
                        style: const TextStyle(fontWeight: FontWeight.w800, color: NumUpColors.emerald),
                      ),
                      const SizedBox(height: 10),
                      Row(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          FilledButton.tonal(
                            onPressed: () {
                              widget.sound.cardSlide();
                              widget.session.drawReplacement(CardType.number);
                            },
                            child: const Text('Draw Number'),
                          ),
                          const SizedBox(width: 10),
                          FilledButton.tonal(
                            onPressed: () {
                              widget.sound.cardSlide();
                              widget.session.drawReplacement(CardType.operatorCard);
                            },
                            child: const Text('Draw Operator'),
                          ),
                        ],
                      ),
                    ],
                  )
                : Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Text(
                        'Drag onto a green Table slot above (or tap slot):',
                        style: TextStyle(fontSize: 12, color: NumUpColors.emerald, fontWeight: FontWeight.w700),
                      ),
                      const SizedBox(height: 8),
                      Draggable<String>(
                        data: 'PENDING_DRAW',
                        feedback: Material(
                          color: Colors.transparent,
                          child: PlayingCardWidget(card: pending, width: cardW * 1.1, elevated: true),
                        ),
                        child: FlipRevealCard(card: pending, width: cardW),
                      ),
                    ],
                  ),
      ),
    );
  }

  Widget _buildHandTray(
    GameStateSnapshot snap,
    PlayerView? me,
    List<CardItem> myHand,
    double cardW,
  ) {
    final canDrag = snap.phase == GamePhase.solving && !(me?.submitted ?? false);
    final stagedSet = _equationCardIds.toSet();
    final visible = canDrag
        ? myHand.where((c) => !stagedSet.contains(c.id)).toList()
        : myHand;

    return DragTarget<String>(
      onWillAcceptWithDetails: (d) => canDrag && stagedSet.contains(d.data),
      onAcceptWithDetails: (d) => _returnToHand(d.data),
      builder: (_, cand, __) => Container(
        width: double.infinity,
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 8),
        decoration: BoxDecoration(
          color: NumUpColors.surface,
          borderRadius: BorderRadius.circular(14),
          border: Border.all(color: cand.isNotEmpty ? NumUpColors.sky : NumUpColors.border),
        ),
        child: Column(
          children: [
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                const Text(
                  'YOUR HAND',
                  style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: NumUpColors.muted, letterSpacing: 0.8),
                ),
                Text(
                  canDrag ? 'Drag up or tap to place' : 'Inspect hand for next Target',
                  style: const TextStyle(fontSize: 10, color: NumUpColors.muted),
                ),
              ],
            ),
            const SizedBox(height: 6),
            SizedBox(
              height: cardW * 1.5,
              child: Row(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  for (final c in visible)
                    Padding(
                      padding: const EdgeInsets.symmetric(horizontal: 2.5),
                      child: canDrag
                          ? Draggable<String>(
                              data: c.id,
                              feedback: Material(
                                color: Colors.transparent,
                                child: PlayingCardWidget(card: c, width: cardW * 1.08, elevated: true),
                              ),
                              childWhenDragging: Opacity(
                                opacity: 0.3,
                                child: PlayingCardWidget(card: c, width: cardW),
                              ),
                              child: PlayingCardWidget(
                                card: c,
                                width: cardW,
                                onTap: () => _insertOrMove(c.id, _equationCardIds.length),
                              ),
                            )
                          : PlayingCardWidget(card: c, width: cardW),
                    ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildCyclingView(GameStateSnapshot snap, List<CardItem> myHand, double cardW) {
    final sorted = List.of(snap.players)
      ..sort((a, b) => (a.distance ?? 999999).compareTo(b.distance ?? 999999));
    final me = snap.me;
    final ready = me?.cycledReady ?? false;
    final nSel = _cycleDiscardIds.where((id) => myHand.any((c) => c.id == id && c.type == CardType.number)).length;
    final oSel = _cycleDiscardIds.where((id) => myHand.any((c) => c.id == id && c.type == CardType.operatorCard)).length;

    return Column(
      children: [
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Text('ROUND ${snap.roundNumber} RESULTS', style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w900)),
            _hudPill('Target: ${snap.target}', NumUpColors.surface, NumUpColors.sky, borderColor: NumUpColors.sky),
          ],
        ),
        const SizedBox(height: 8),
        Expanded(
          child: ListView.separated(
            itemCount: sorted.length,
            separatorBuilder: (_, __) => const SizedBox(height: 6),
            itemBuilder: (_, idx) {
              final p = sorted[idx];
              final isExact = p.distance == 0;
              return Container(
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                decoration: BoxDecoration(
                  color: NumUpColors.surface,
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(
                    color: isExact ? NumUpColors.emerald : NumUpColors.border,
                    width: isExact ? 1.8 : 1,
                  ),
                ),
                child: Row(
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(p.name, style: const TextStyle(fontWeight: FontWeight.w800)),
                          Text(
                            p.equation ?? 'Passed',
                            style: const TextStyle(color: NumUpColors.muted, fontSize: 12),
                          ),
                        ],
                      ),
                    ),
                    Wrap(
                      spacing: 4,
                      children: [
                        if (p.fullHandDelta == 1) _badge('ALL-IN +1', NumUpColors.emerald),
                        if (p.fullHandDelta == -1) _badge('ALL-IN −1', NumUpColors.red),
                        if (p.timedOut) _badge('TIME UP −1', NumUpColors.red),
                        if (p.lastRoundPoints > 0)
                          _badge('+${p.lastRoundPoints} pts', isExact ? NumUpColors.emerald : NumUpColors.sky),
                      ],
                    ),
                  ],
                ),
              );
            },
          ),
        ),
        const SizedBox(height: 8),
        Container(
          width: double.infinity,
          padding: const EdgeInsets.all(10),
          decoration: BoxDecoration(
            color: NumUpColors.amber.withValues(alpha: 0.1),
            borderRadius: BorderRadius.circular(12),
            border: Border.all(color: NumUpColors.amber.withValues(alpha: 0.6)),
          ),
          child: Text(
            myHand.isEmpty
                ? 'No unused cards left — tap Refill Hand to draw fresh cards!'
                : 'OPTIONAL DISCARD — Tap up to 1 Number & 1 Operator ($nSel/1 N • $oSel/1 Op)',
            style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: NumUpColors.amber),
            textAlign: TextAlign.center,
          ),
        ),
        const SizedBox(height: 8),
        if (myHand.isNotEmpty)
          SizedBox(
            height: cardW * 1.55,
            child: Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                for (final c in myHand)
                  Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 3),
                    child: PlayingCardWidget(
                      card: c,
                      width: cardW,
                      selectedDiscard: _cycleDiscardIds.contains(c.id),
                      onTap: ready
                          ? null
                          : () {
                              widget.sound.cardSnap();
                              setState(() {
                                if (_cycleDiscardIds.contains(c.id)) {
                                  _cycleDiscardIds.remove(c.id);
                                } else {
                                  _cycleDiscardIds.removeWhere((id) =>
                                      myHand.any((m) => m.id == id && m.type == c.type));
                                  _cycleDiscardIds.add(c.id);
                                }
                              });
                            },
                    ),
                  ),
              ],
            ),
          ),
        const SizedBox(height: 8),
        SizedBox(
          width: double.infinity,
          height: 48,
          child: FilledButton(
            style: FilledButton.styleFrom(
              backgroundColor: NumUpColors.sky,
              foregroundColor: NumUpColors.bgDeep,
            ),
            onPressed: ready
                ? null
                : () {
                    widget.sound.cardSlide();
                    widget.session.submitCycle(_cycleDiscardIds.toList());
                  },
            child: Text(
              ready
                  ? 'Waiting for other players…'
                  : _cycleDiscardIds.isEmpty
                      ? 'Keep Remaining & Refill Hand'
                      : 'Discard ${_cycleDiscardIds.length} & Refill Hand',
              style: const TextStyle(fontWeight: FontWeight.w900),
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildGameOverView(GameStateSnapshot snap) {
    final winners = snap.players.where((p) => snap.winnerIds.contains(p.playerId)).toList();
    final sorted = List.of(snap.players)..sort((a, b) => b.score.compareTo(a.score));

    return Column(
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        const Text('🏆', style: TextStyle(fontSize: 48)),
        Text(
          'Winner: ${winners.map((w) => w.name).join(' & ')}!',
          style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w900, color: NumUpColors.emerald),
          textAlign: TextAlign.center,
        ),
        const SizedBox(height: 12),
        Expanded(
          child: ListView.separated(
            itemCount: sorted.length,
            separatorBuilder: (_, __) => const SizedBox(height: 6),
            itemBuilder: (_, idx) {
              final p = sorted[idx];
              return ListTile(
                tileColor: NumUpColors.surface,
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(12),
                  side: const BorderSide(color: NumUpColors.border),
                ),
                title: Text(p.name, style: const TextStyle(fontWeight: FontWeight.w800)),
                trailing: Text('${p.score} pts', style: const TextStyle(fontWeight: FontWeight.w900, color: NumUpColors.sky)),
              );
            },
          ),
        ),
        const SizedBox(height: 12),
        Wrap(
          spacing: 10,
          runSpacing: 10,
          alignment: WrapAlignment.center,
          children: [
            if (snap.isHost) ...[
              FilledButton(
                style: FilledButton.styleFrom(backgroundColor: NumUpColors.sky, foregroundColor: NumUpColors.bgDeep),
                onPressed: () => widget.session.startGame(),
                child: const Text('Play Again', style: TextStyle(fontWeight: FontWeight.w900)),
              ),
              FilledButton.tonal(
                onPressed: () => widget.session.backToLobby(),
                child: const Text('Back to Lobby'),
              ),
            ],
            OutlinedButton(
              onPressed: () => widget.session.leave(),
              child: const Text('Quit to Foyer'),
            ),
          ],
        ),
      ],
    );
  }

  Widget _badge(String text, Color color) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 3),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.16),
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: color),
      ),
      child: Text(text, style: TextStyle(color: color, fontSize: 10.5, fontWeight: FontWeight.w800)),
    );
  }
}
