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
  bool _passConfirmArmed = false;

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
      _passConfirmArmed = false;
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
      isScrollControlled: true,
      useSafeArea: true,
      showDragHandle: true,
      builder: (_) => SafeArea(
        top: false,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 4, 16, 28),
          child: ConstrainedBox(
            constraints: BoxConstraints(
              maxHeight: MediaQuery.of(context).size.height * 0.65,
            ),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  'Scoreboard (First to ${snap.settings.targetScore})',
                  style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800),
                ),
                const SizedBox(height: 12),
                Flexible(
                  child: SingleChildScrollView(
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        for (final p in sorted) _buildScoreRowCard(snap, p),
                      ],
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildScoreRowCard(GameStateSnapshot snap, PlayerView p, {bool compact = false}) {
    String status = '';
    Color statusColor = NumUpColors.muted;
    if (snap.phase == GamePhase.solving) {
      status = p.submitted ? '✓ Locked' : 'Thinking…';
      statusColor = p.submitted ? NumUpColors.emerald : NumUpColors.sky;
    } else if (snap.phase == GamePhase.replacing && snap.activeReplacer == p.playerId) {
      status = 'Replacing…';
      statusColor = NumUpColors.amber;
    }

    return Container(
      margin: EdgeInsets.only(bottom: compact ? 5 : 8),
      padding: EdgeInsets.symmetric(horizontal: compact ? 8 : 10, vertical: compact ? 5 : 8),
      decoration: BoxDecoration(
        color: NumUpColors.bgDeep,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(
          color: p.disconnected ? NumUpColors.amber.withValues(alpha: 0.6) : NumUpColors.border,
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  p.name,
                  style: TextStyle(fontWeight: FontWeight.w800, fontSize: compact ? 12 : 13.5),
                  overflow: TextOverflow.ellipsis,
                ),
              ),
              Text(
                '${p.score} pts',
                style: TextStyle(
                  fontWeight: FontWeight.w900,
                  fontSize: compact ? 12 : 13.5,
                  color: NumUpColors.sky,
                ),
              ),
            ],
          ),
          if (status.isNotEmpty || p.isBot)
            Padding(
              padding: const EdgeInsets.only(top: 1),
              child: Row(
                children: [
                  Expanded(
                    child: Text(
                      p.isBot ? botSkillLabel(p.skill) : 'Player',
                      style: const TextStyle(fontSize: 10, color: NumUpColors.muted),
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                  if (status.isNotEmpty) ...[
                    const SizedBox(width: 4),
                    Text(
                      status,
                      style: TextStyle(fontSize: 10, fontWeight: FontWeight.w700, color: statusColor),
                    ),
                  ],
                ],
              ),
            ),
          const SizedBox(height: 4),
          ClipRRect(
            borderRadius: BorderRadius.circular(999),
            child: LinearProgressIndicator(
              minHeight: compact ? 4 : 5,
              value: (p.score / snap.settings.targetScore).clamp(0.0, 1.0),
              backgroundColor: NumUpColors.surfaceAlt,
              color: NumUpColors.emerald,
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildScoreSidebar(GameStateSnapshot snap) {
    final sorted = List.of(snap.players)..sort((a, b) => b.score.compareTo(a.score));
    final latestLog = snap.activityLog.isNotEmpty ? snap.activityLog.last : null;

    return Container(
      padding: const EdgeInsets.all(8),
      decoration: BoxDecoration(
        color: NumUpColors.surface,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: NumUpColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              const Expanded(
                child: Text(
                  '🏆 SCORES',
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w900, letterSpacing: 0.5),
                ),
              ),
              const SizedBox(width: 4),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                decoration: BoxDecoration(
                  color: NumUpColors.bgDeep,
                  borderRadius: BorderRadius.circular(999),
                  border: Border.all(color: NumUpColors.border),
                ),
                child: Text(
                  'Goal ${snap.settings.targetScore}',
                  style: const TextStyle(fontSize: 9.5, color: NumUpColors.muted, fontWeight: FontWeight.w700),
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          Expanded(
            child: ListView(
              children: [
                for (final p in sorted) _buildScoreRowCard(snap, p, compact: true),
              ],
            ),
          ),
          if (latestLog != null)
            Container(
              margin: const EdgeInsets.only(top: 4),
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 5),
              decoration: BoxDecoration(
                color: NumUpColors.bgDeep,
                borderRadius: BorderRadius.circular(8),
                border: Border.all(color: NumUpColors.border),
              ),
              child: Text(
                latestLog,
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(fontSize: 10.5, color: NumUpColors.muted),
              ),
            ),
        ],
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
                final isLandscape =
                    constraints.maxWidth > constraints.maxHeight && constraints.maxWidth >= 600;

                if (isLandscape) {
                  // 70% Left Play Stack | 30% Right Always-Visible Scoreboard
                  final sidebarW = (constraints.maxWidth * 0.29).clamp(190.0, 290.0);
                  final leftW = constraints.maxWidth - sidebarW - 26;
                  final availH = constraints.maxHeight - 12;
                  // Height-aware 2:3 card sizing so Table + Equation + Hand NEVER clip on short phones!
                  final cardWByWidth = (leftW - 110) / 6.6;
                  final cardWByHeight = ((availH - 120) / 3.0) / 1.5;
                  final cardW = math.min(cardWByWidth, cardWByHeight).clamp(32.0, 62.0);

                  return Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Expanded(
                          child: Column(
                            children: [
                              _buildTopHud(snap, showScoresButton: false),
                              const SizedBox(height: 4),
                              if (snap.phase == GamePhase.cycling)
                                Expanded(child: _buildCyclingView(snap, myHand, cardW, landscape: true))
                              else if (snap.phase == GamePhase.gameOver)
                                Expanded(child: _buildGameOverView(snap, landscape: true))
                              else ...[
                                _buildTableSection(snap, cardW, compact: true),
                                const SizedBox(height: 4),
                                Expanded(
                                  child: snap.phase == GamePhase.solving
                                      ? _buildSolvingSection(
                                          snap,
                                          me,
                                          myHand,
                                          handById,
                                          cardW,
                                          landscape: true,
                                        )
                                      : _buildReplacingSection(snap, cardW),
                                ),
                                const SizedBox(height: 4),
                                _buildHandTray(snap, me, myHand, cardW, compact: true),
                              ],
                            ],
                          ),
                        ),
                        const SizedBox(width: 8),
                        SizedBox(
                          width: sidebarW,
                          child: _buildScoreSidebar(snap),
                        ),
                      ],
                    ),
                  );
                }

                // Portrait zero-scroll layout
                final maxW = math.min(constraints.maxWidth, 560.0);
                final cardW = ((maxW - 54) / 6.3).clamp(40.0, 66.0);

                return Center(
                  child: SizedBox(
                    width: maxW,
                    height: constraints.maxHeight,
                    child: Padding(
                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                      child: Column(
                        children: [
                          _buildTopHud(snap, showScoresButton: true),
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

  Widget _buildTopHud(GameStateSnapshot snap, {bool showScoresButton = true}) {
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
        if (showScoresButton)
          InkWell(
            onTap: () => _showScoresSheet(snap),
            borderRadius: BorderRadius.circular(999),
            child: _hudPill('🏆 Scores', NumUpColors.surface, NumUpColors.amber),
          )
        else
          _hudPill(snap.phase.name.toUpperCase(), NumUpColors.surface, NumUpColors.sky),
        const SizedBox(width: 4),
        IconButton(
          visualDensity: VisualDensity.compact,
          padding: EdgeInsets.zero,
          constraints: const BoxConstraints(minWidth: 32, minHeight: 32),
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

  Widget _buildTableSection(GameStateSnapshot snap, double cardW, {bool compact = false}) {
    final isMyReplace = snap.phase == GamePhase.replacing && snap.activeReplacer == snap.viewerId;
    final tableCardW = (cardW * 0.92).clamp(32.0, 56.0);

    return Container(
      padding: EdgeInsets.symmetric(horizontal: 10, vertical: compact ? 4 : 8),
      decoration: BoxDecoration(
        color: NumUpColors.surface,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: NumUpColors.border),
      ),
      child: Column(
        children: [
          if (!compact) ...[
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
          ],
          Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              if (compact)
                const Padding(
                  padding: EdgeInsets.only(right: 8),
                  child: Text(
                    'TABLE',
                    style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: NumUpColors.muted),
                  ),
                ),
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
              Padding(
                padding: EdgeInsets.symmetric(horizontal: compact ? 6 : 8),
                child: Text(
                  '=',
                  style: TextStyle(
                    fontSize: compact ? 20 : 24,
                    fontWeight: FontWeight.w900,
                    color: NumUpColors.muted,
                  ),
                ),
              ),
              // Dominant Glowing TARGET Hero Box
              AnimatedSwitcher(
                duration: const Duration(milliseconds: 220),
                transitionBuilder: (child, anim) => ScaleTransition(scale: anim, child: child),
                child: Container(
                  key: ValueKey(snap.target),
                  constraints: BoxConstraints(minWidth: compact ? 64 : 74),
                  padding: EdgeInsets.symmetric(horizontal: compact ? 8 : 10, vertical: compact ? 3 : 6),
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
                      const Text('TARGET', style: TextStyle(fontSize: 8.5, fontWeight: FontWeight.w800, color: NumUpColors.sky, letterSpacing: 1.0)),
                      Text(
                        '${snap.target ?? '--'}',
                        style: TextStyle(fontSize: compact ? 22 : 28, fontWeight: FontWeight.w900, height: 1.05),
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
    double cardW, {
    bool landscape = false,
  }) {
    final alreadySubmitted = me?.submitted ?? false;
    final staged = _equationCardIds.map((id) => handById[id]).whereType<CardItem>().toList();
    final parsed = parseAndEvaluateCards(staged, snap.settings.divisionRule);
    final isExact = parsed.isValid && parsed.value == snap.target;
    final isAllIn = parsed.isValid && myHand.isNotEmpty && staged.length == myHand.length;
    final dist = parsed.isValid && snap.target != null ? (parsed.value! - snap.target!).abs() : null;

    final totalBorder = isExact
        ? NumUpColors.emerald
        : (parsed.isValid ? NumUpColors.sky : (staged.isEmpty ? NumUpColors.border : NumUpColors.amber));

    final stagedCardW = (cardW * 0.92).clamp(32.0, 56.0);

    return Container(
      padding: EdgeInsets.symmetric(horizontal: 10, vertical: landscape ? 5 : 8),
      decoration: BoxDecoration(
        color: NumUpColors.surface,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: NumUpColors.border),
      ),
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          if (!landscape || isAllIn) ...[
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                const Text(
                  'YOUR EQUATION',
                  style: TextStyle(fontSize: 10.5, fontWeight: FontWeight.w800, color: NumUpColors.muted, letterSpacing: 0.8),
                ),
                if (isAllIn)
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 1),
                    decoration: BoxDecoration(
                      color: NumUpColors.amber.withValues(alpha: 0.2),
                      borderRadius: BorderRadius.circular(999),
                      border: Border.all(color: NumUpColors.amber),
                    ),
                    child: const Text(
                      'ALL-IN (+1 / −1)',
                      style: TextStyle(fontSize: 9.5, fontWeight: FontWeight.w800, color: NumUpColors.amber),
                    ),
                  ),
              ],
            ),
            SizedBox(height: landscape ? 3 : 6),
          ],
          Expanded(
            child: Row(
              children: [
                // Drag & Drop Equation Staging Area (with Clear button inside the card window)
                Expanded(
                  child: DragTarget<String>(
                    onWillAcceptWithDetails: (d) => !alreadySubmitted && d.data != 'PENDING_DRAW',
                    onAcceptWithDetails: (d) => _insertOrMove(d.data, _equationCardIds.length),
                    builder: (_, cand, __) => Container(
                      padding: const EdgeInsets.all(4),
                      decoration: BoxDecoration(
                        color: cand.isNotEmpty
                            ? NumUpColors.sky.withValues(alpha: 0.1)
                            : NumUpColors.bgDeep,
                        borderRadius: BorderRadius.circular(12),
                        border: Border.all(
                          color: alreadySubmitted
                              ? NumUpColors.emerald.withValues(alpha: 0.7)
                              : (cand.isNotEmpty ? NumUpColors.sky : NumUpColors.border),
                          width: 1.5,
                        ),
                      ),
                      child: Stack(
                        children: [
                          Center(
                            child: staged.isEmpty
                                ? Text(
                                    alreadySubmitted
                                        ? 'Passed — waiting for others…'
                                        : (landscape
                                            ? 'Drag or tap cards below (4 + 7 → 47)'
                                            : 'Drag or tap cards below\nAdjacent digits combine (4 + 7 → 47)'),
                                    textAlign: TextAlign.center,
                                    style: TextStyle(
                                      color: alreadySubmitted ? NumUpColors.amber : NumUpColors.muted,
                                      fontSize: 11.5,
                                      fontWeight: alreadySubmitted ? FontWeight.w700 : FontWeight.normal,
                                    ),
                                  )
                                : Wrap(
                                    spacing: 4,
                                    runSpacing: 4,
                                    alignment: WrapAlignment.center,
                                    children: [
                                      for (var i = 0; i < staged.length; i++)
                                        alreadySubmitted
                                            ? Opacity(
                                                opacity: 0.85,
                                                child: PlayingCardWidget(
                                                  card: staged[i],
                                                  width: stagedCardW,
                                                ),
                                              )
                                            : _buildStagedCard(staged[i], i, stagedCardW),
                                    ],
                                  ),
                          ),
                          if (alreadySubmitted)
                            Positioned(
                              top: 2,
                              right: 4,
                              child: Container(
                                padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
                                decoration: BoxDecoration(
                                  color: NumUpColors.emerald.withValues(alpha: 0.18),
                                  borderRadius: BorderRadius.circular(999),
                                  border: Border.all(color: NumUpColors.emerald),
                                ),
                                child: const Text(
                                  '✓ Locked In',
                                  style: TextStyle(
                                    fontSize: 9.5,
                                    fontWeight: FontWeight.w800,
                                    color: NumUpColors.emerald,
                                  ),
                                ),
                              ),
                            )
                          else if (staged.isNotEmpty)
                            Positioned(
                              top: 2,
                              right: 2,
                              child: Material(
                                color: Colors.transparent,
                                child: InkWell(
                                  borderRadius: BorderRadius.circular(999),
                                  onTap: () {
                                    widget.sound.cardSlide();
                                    setState(() {
                                      _equationCardIds.clear();
                                      _passConfirmArmed = false;
                                    });
                                  },
                                  child: Container(
                                    padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
                                    decoration: BoxDecoration(
                                      color: NumUpColors.surfaceAlt.withValues(alpha: 0.92),
                                      borderRadius: BorderRadius.circular(999),
                                      border: Border.all(color: NumUpColors.border),
                                    ),
                                    child: const Row(
                                      mainAxisSize: MainAxisSize.min,
                                      children: [
                                        Icon(Icons.close, size: 12, color: NumUpColors.muted),
                                        SizedBox(width: 2),
                                        Text(
                                          'Clear',
                                          style: TextStyle(
                                            fontSize: 10,
                                            fontWeight: FontWeight.w700,
                                            color: NumUpColors.text,
                                          ),
                                        ),
                                      ],
                                    ),
                                  ),
                                ),
                              ),
                            ),
                        ],
                      ),
                    ),
                  ),
                ),
                Padding(
                  padding: EdgeInsets.symmetric(horizontal: landscape ? 5 : 6),
                  child: Text('=', style: TextStyle(fontSize: landscape ? 18 : 22, fontWeight: FontWeight.w900, color: NumUpColors.muted)),
                ),
                // Prominent Live YOUR TOTAL Hero Box
                Container(
                  constraints: BoxConstraints(minWidth: landscape ? 66 : 74),
                  padding: EdgeInsets.symmetric(horizontal: landscape ? 6 : 8, vertical: landscape ? 3 : 6),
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
                      const Text('YOUR TOTAL', style: TextStyle(fontSize: 8, fontWeight: FontWeight.w800, color: NumUpColors.muted)),
                      Text(
                        parsed.isValid ? '${parsed.value}' : (staged.isEmpty ? '—' : '?'),
                        style: TextStyle(
                          fontSize: landscape ? 20 : 24,
                          fontWeight: FontWeight.w900,
                          color: isExact ? NumUpColors.emerald : NumUpColors.text,
                        ),
                      ),
                      Text(
                        isExact
                            ? 'EXACT!'
                            : (dist != null ? 'Off by $dist' : (staged.isEmpty ? 'Add cards' : (parsed.error ?? ''))),
                        style: TextStyle(
                          fontSize: 9,
                          fontWeight: FontWeight.w700,
                          color: isExact ? NumUpColors.emerald : (dist != null ? NumUpColors.sky : NumUpColors.amber),
                        ),
                        textAlign: TextAlign.center,
                      ),
                    ],
                  ),
                ),
                // In landscape, place Lock In / Pass right alongside YOUR TOTAL to save vertical space!
                if (landscape) ...[
                  const SizedBox(width: 6),
                  SizedBox(
                    width: 96,
                    child: Column(
                      mainAxisAlignment: MainAxisAlignment.center,
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        SizedBox(
                          height: 32,
                          child: FilledButton(
                            style: FilledButton.styleFrom(
                              backgroundColor: NumUpColors.sky,
                              foregroundColor: NumUpColors.bgDeep,
                              padding: const EdgeInsets.symmetric(horizontal: 6),
                            ),
                            onPressed: (alreadySubmitted || !parsed.isValid)
                                ? null
                                : () {
                                    widget.sound.cardSnap();
                                    setState(() => _passConfirmArmed = false);
                                    widget.session.submitEquation(List.of(_equationCardIds));
                                  },
                            child: const Text('Lock In', style: TextStyle(fontWeight: FontWeight.w900, fontSize: 12)),
                          ),
                        ),
                        const SizedBox(height: 5),
                        SizedBox(
                          height: 28,
                          child: _buildPassButton(alreadySubmitted: alreadySubmitted, compact: true),
                        ),
                      ],
                    ),
                  ),
                ],
              ],
            ),
          ),
          if (!landscape) ...[
            const SizedBox(height: 6),
            Row(
              children: [
                Expanded(
                  child: _buildPassButton(alreadySubmitted: alreadySubmitted, compact: false),
                ),
                const SizedBox(width: 8),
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
                            setState(() => _passConfirmArmed = false);
                            widget.session.submitEquation(List.of(_equationCardIds));
                          },
                    child: const Text('Lock In', style: TextStyle(fontWeight: FontWeight.w900)),
                  ),
                ),
              ],
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildPassButton({required bool alreadySubmitted, required bool compact}) {
    final armed = _passConfirmArmed && !alreadySubmitted;
    return TapRegion(
      onTapOutside: (_) {
        if (_passConfirmArmed) {
          setState(() => _passConfirmArmed = false);
        }
      },
      child: OutlinedButton(
        style: OutlinedButton.styleFrom(
          backgroundColor: armed ? NumUpColors.red : null,
          foregroundColor: armed ? Colors.white : null,
          side: armed ? const BorderSide(color: NumUpColors.red, width: 1.5) : null,
          padding: EdgeInsets.symmetric(horizontal: compact ? 4 : 8),
        ),
        onPressed: alreadySubmitted
            ? null
            : () {
                if (!_passConfirmArmed) {
                  widget.sound.cardSnap();
                  setState(() => _passConfirmArmed = true);
                } else {
                  setState(() => _passConfirmArmed = false);
                  widget.session.submitEquation(const [], passTurn: true);
                }
              },
        child: FittedBox(
          fit: BoxFit.scaleDown,
          child: Text(
            armed ? 'Confirm Pass' : 'Pass',
            maxLines: 1,
            style: TextStyle(
              fontSize: compact ? 11 : null,
              fontWeight: armed ? FontWeight.w800 : null,
            ),
          ),
        ),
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
        child: SingleChildScrollView(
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
                      Wrap(
                        spacing: 8,
                        runSpacing: 8,
                        alignment: WrapAlignment.center,
                        children: [
                          FilledButton.tonal(
                            onPressed: () {
                              widget.sound.cardSlide();
                              widget.session.drawReplacement(CardType.number);
                            },
                            child: const Text('Draw Number'),
                          ),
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
      ),
    );
  }

  Widget _buildHandTray(
    GameStateSnapshot snap,
    PlayerView? me,
    List<CardItem> myHand,
    double cardW, {
    bool compact = false,
  }) {
    final canDrag = snap.phase == GamePhase.solving && !(me?.submitted ?? false);
    final stagedSet = _equationCardIds.toSet();
    // Keep locked-in cards out of the hand tray for the entire SOLVING phase
    final visible = snap.phase == GamePhase.solving
        ? myHand.where((c) => !stagedSet.contains(c.id)).toList()
        : myHand;

    return DragTarget<String>(
      onWillAcceptWithDetails: (d) => canDrag && stagedSet.contains(d.data),
      onAcceptWithDetails: (d) => _returnToHand(d.data),
      builder: (_, cand, __) => Container(
        width: double.infinity,
        padding: EdgeInsets.symmetric(horizontal: 8, vertical: compact ? 4 : 8),
        decoration: BoxDecoration(
          color: NumUpColors.surface,
          borderRadius: BorderRadius.circular(14),
          border: Border.all(color: cand.isNotEmpty ? NumUpColors.sky : NumUpColors.border),
        ),
        child: Column(
          children: [
            if (!compact) ...[
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  const Text(
                    'YOUR HAND',
                    style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: NumUpColors.muted, letterSpacing: 0.8),
                  ),
                  const SizedBox(width: 8),
                  Flexible(
                    child: Text(
                      canDrag ? 'Drag up or tap to place' : 'Inspect hand for next Target',
                      overflow: TextOverflow.ellipsis,
                      textAlign: TextAlign.end,
                      style: const TextStyle(fontSize: 10, color: NumUpColors.muted),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 6),
            ],
            SizedBox(
              height: cardW * 1.5,
              child: Row(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  if (compact)
                    const Padding(
                      padding: EdgeInsets.only(right: 8),
                      child: Text(
                        'HAND',
                        style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: NumUpColors.muted),
                      ),
                    ),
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

  Widget _buildCyclingView(
    GameStateSnapshot snap,
    List<CardItem> myHand,
    double cardW, {
    bool landscape = false,
  }) {
    final sorted = List.of(snap.players)
      ..sort((a, b) => (a.distance ?? 999999).compareTo(b.distance ?? 999999));
    final me = snap.me;
    final ready = me?.cycledReady ?? false;
    final nSel = _cycleDiscardIds.where((id) => myHand.any((c) => c.id == id && c.type == CardType.number)).length;
    final oSel = _cycleDiscardIds.where((id) => myHand.any((c) => c.id == id && c.type == CardType.operatorCard)).length;

    final resultsHeader = Row(
      mainAxisAlignment: MainAxisAlignment.spaceBetween,
      children: [
        Flexible(
          child: Text(
            'ROUND ${snap.roundNumber} RESULTS',
            overflow: TextOverflow.ellipsis,
            style: TextStyle(fontSize: landscape ? 13.5 : 16, fontWeight: FontWeight.w900),
          ),
        ),
        const SizedBox(width: 6),
        _hudPill('Target: ${snap.target}', NumUpColors.surface, NumUpColors.sky, borderColor: NumUpColors.sky),
      ],
    );

    final resultsList = ListView.separated(
      itemCount: sorted.length,
      separatorBuilder: (_, __) => const SizedBox(height: 6),
      itemBuilder: (_, idx) {
        final p = sorted[idx];
        final isExact = p.distance == 0;
        return Container(
          padding: EdgeInsets.symmetric(horizontal: landscape ? 9 : 12, vertical: landscape ? 7 : 10),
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
                    Text(
                      p.name,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(fontWeight: FontWeight.w800, fontSize: landscape ? 12.5 : 14),
                    ),
                    Text(
                      p.equation ?? 'Passed',
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(color: NumUpColors.muted, fontSize: 11.5),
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
    );

    final discardCardW = landscape ? cardW.clamp(32.0, 40.0) : cardW;
    final discardBanner = Container(
      width: double.infinity,
      padding: EdgeInsets.all(landscape ? 6 : 10),
      decoration: BoxDecoration(
        color: NumUpColors.amber.withValues(alpha: 0.1),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: NumUpColors.amber.withValues(alpha: 0.6)),
      ),
      child: Text(
        myHand.isEmpty
            ? 'No unused cards left — tap Refill Hand to draw fresh cards!'
            : 'OPTIONAL DISCARD — Tap up to 1 Number & 1 Operator ($nSel/1 N • $oSel/1 Op)',
        style: TextStyle(
          fontSize: landscape ? 10.5 : 12,
          fontWeight: FontWeight.w700,
          color: NumUpColors.amber,
        ),
        textAlign: TextAlign.center,
      ),
    );

    final discardCards = myHand.isNotEmpty
        ? Wrap(
            alignment: WrapAlignment.center,
            spacing: 5,
            runSpacing: 5,
            children: [
              for (final c in myHand)
                PlayingCardWidget(
                  card: c,
                  width: discardCardW,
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
            ],
          )
        : const SizedBox.shrink();

    final refillButton = SizedBox(
      width: double.infinity,
      height: landscape ? 40 : 48,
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
    );

    if (landscape) {
      return Row(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Expanded(
            flex: 5,
            child: Column(
              children: [
                resultsHeader,
                const SizedBox(height: 6),
                Expanded(child: resultsList),
              ],
            ),
          ),
          const SizedBox(width: 8),
          Expanded(
            flex: 5,
            child: Column(
              children: [
                discardBanner,
                const SizedBox(height: 6),
                Expanded(
                  child: Center(
                    child: SingleChildScrollView(child: discardCards),
                  ),
                ),
                const SizedBox(height: 6),
                refillButton,
              ],
            ),
          ),
        ],
      );
    }

    return Column(
      children: [
        resultsHeader,
        const SizedBox(height: 8),
        Expanded(child: resultsList),
        const SizedBox(height: 8),
        discardBanner,
        const SizedBox(height: 8),
        if (myHand.isNotEmpty) ...[
          discardCards,
          const SizedBox(height: 8),
        ],
        refillButton,
      ],
    );
  }

  Widget _buildGameOverView(GameStateSnapshot snap, {bool landscape = false}) {
    final winners = snap.players.where((p) => snap.winnerIds.contains(p.playerId)).toList();
    final sorted = List.of(snap.players)..sort((a, b) => b.score.compareTo(a.score));

    return Column(
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Text('🏆', style: TextStyle(fontSize: landscape ? 24 : 36)),
            const SizedBox(width: 8),
            Flexible(
              child: Text(
                'Winner: ${winners.map((w) => w.name).join(' & ')}!',
                style: TextStyle(
                  fontSize: landscape ? 17 : 21,
                  fontWeight: FontWeight.w900,
                  color: NumUpColors.emerald,
                ),
                overflow: TextOverflow.ellipsis,
              ),
            ),
          ],
        ),
        const SizedBox(height: 6),
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Expanded(
              child: Text(
                'FINAL STANDINGS • RND ${snap.roundNumber} HANDS',
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(
                  fontSize: 11,
                  fontWeight: FontWeight.w800,
                  color: NumUpColors.muted,
                  letterSpacing: 0.5,
                ),
              ),
            ),
            if (snap.target != null) ...[
              const SizedBox(width: 6),
              _hudPill(
                'Final Target: ${snap.target}',
                NumUpColors.surface,
                NumUpColors.sky,
                borderColor: NumUpColors.sky,
              ),
            ],
          ],
        ),
        const SizedBox(height: 8),
        Expanded(
          child: ListView.separated(
            itemCount: sorted.length,
            separatorBuilder: (_, __) => const SizedBox(height: 6),
            itemBuilder: (_, idx) {
              final p = sorted[idx];
              final isWinner = snap.winnerIds.contains(p.playerId);
              final isExact = p.distance == 0;
              return Container(
                padding: EdgeInsets.symmetric(
                  horizontal: landscape ? 10 : 12,
                  vertical: landscape ? 7 : 10,
                ),
                decoration: BoxDecoration(
                  color: NumUpColors.surface,
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(
                    color: isWinner
                        ? NumUpColors.emerald
                        : (isExact ? NumUpColors.sky : NumUpColors.border),
                    width: isWinner ? 1.8 : 1,
                  ),
                ),
                child: Row(
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              Flexible(
                                child: Text(
                                  p.name,
                                  overflow: TextOverflow.ellipsis,
                                  style: const TextStyle(fontWeight: FontWeight.w800),
                                ),
                              ),
                              if (isWinner) ...[
                                const SizedBox(width: 6),
                                _badge('WINNER', NumUpColors.emerald),
                              ],
                            ],
                          ),
                          const SizedBox(height: 2),
                          Text(
                            'Last hand: ${p.equation ?? 'Passed'}',
                            overflow: TextOverflow.ellipsis,
                            style: const TextStyle(color: NumUpColors.muted, fontSize: 12),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(width: 8),
                    Column(
                      crossAxisAlignment: CrossAxisAlignment.end,
                      children: [
                        Text(
                          '${p.score} pts',
                          style: const TextStyle(
                            fontWeight: FontWeight.w900,
                            fontSize: 14,
                            color: NumUpColors.sky,
                          ),
                        ),
                        const SizedBox(height: 3),
                        Wrap(
                          spacing: 4,
                          children: [
                            if (p.fullHandDelta == 1) _badge('ALL-IN +1', NumUpColors.emerald),
                            if (p.fullHandDelta == -1) _badge('ALL-IN −1', NumUpColors.red),
                            if (p.timedOut) _badge('TIME UP −1', NumUpColors.red),
                            if (p.lastRoundPoints > 0)
                              _badge(
                                '+${p.lastRoundPoints} pts',
                                isExact ? NumUpColors.emerald : NumUpColors.sky,
                              ),
                          ],
                        ),
                      ],
                    ),
                  ],
                ),
              );
            },
          ),
        ),
        const SizedBox(height: 8),
        Wrap(
          spacing: 10,
          runSpacing: 8,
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
