/// Authoritative NumUp game engine (2-6 players, FFA & Solo vs Bots).
/// Mirrors all balanced rules: 4N/2O hands, NN op N / NN op N op N layouts,
/// Exact (+3) / Closest (+1) / All-In (+1 / -1) / Time-Up (-1) floored at 0,
/// optional 1N/1O discard before refill, and loser-last table replacement.

import 'dart:math';

import 'models.dart';
import 'solver.dart';

const List<String> _botNames = [
  'Ada',
  'Euler',
  'Gauss',
  'Hypatia',
  'Noether',
  'Pascal',
  'Ramanujan',
  'Turing',
  'Fermat',
  'Newton',
];

const Map<String, int> _defaultOpDeckCounts = {
  '+': 14,
  '-': 14,
  '*': 10,
  '/': 6,
};

class _Deck {
  final Random rng;
  final List<CardItem> drawPile;
  final List<CardItem> discardPile = [];

  _Deck(List<CardItem> cards, this.rng) : drawPile = List.of(cards) {
    drawPile.shuffle(rng);
  }

  CardItem? draw(List<CardItem> Function()? reclaimFn) {
    if (drawPile.isEmpty) {
      if (reclaimFn != null) {
        discardPile.addAll(reclaimFn());
      }
      if (discardPile.isEmpty) return null;
      drawPile.addAll(discardPile);
      discardPile.clear();
      drawPile.shuffle(rng);
    }
    return drawPile.removeLast();
  }

  void discard(CardItem c) => discardPile.add(c);
  void discardAll(Iterable<CardItem> cards) => discardPile.addAll(cards);
}

class _InternalPlayer {
  final String playerId;
  String name;
  bool isBot;
  BotSkill? skill;
  int score = 0;
  List<CardItem> hand = [];
  bool submitted = false;
  List<CardItem> submissionCards = [];
  String? submissionEquation;
  int? submissionValue;
  int? submissionDistance;
  int lastRoundPoints = 0;
  bool usedFullHand = false;
  int fullHandDelta = 0;
  bool timedOut = false;
  bool disconnected = false;
  bool cycledReady = false;

  _InternalPlayer({
    required this.playerId,
    required this.name,
    this.isBot = false,
    this.skill,
  });
}

class NumUpGameEngine {
  final String roomId;
  String roomName;
  final String hostId;
  GameSettings settings;
  final Random _rng;

  GamePhase phase = GamePhase.lobby;
  int roundNumber = 0;
  int? target;
  DateTime? roundDeadline;
  DateTime? replacementDeadline;

  final List<_InternalPlayer> _players = [];
  late _Deck _numDeck;
  late _Deck _opDeck;
  List<CardType> _slotTypes = [];
  List<List<CardItem>> _tableStacks = [];

  final List<(String, int)> _replacementQueue = [];
  CardItem? _pendingDrawCard;
  List<String> _winnerIds = [];
  final List<String> _activityLog = [];

  int _cardSeq = 0;
  int _botSeq = 0;
  bool abandoned = false;
  String? _alertMessage;
  int _alertSeq = 0;

  NumUpGameEngine({
    required this.roomId,
    required this.roomName,
    required String hostId,
    required String hostName,
    GameSettings? settings,
    int? seed,
  })  : hostId = hostId,
        settings = settings ?? const GameSettings(),
        _rng = Random(seed) {
    _players.add(_InternalPlayer(playerId: hostId, name: hostName));
    _log('$hostName created the room.');
  }

  List<String> get playerIds => _players.map((p) => p.playerId).toList();
  int get playerCount => _players.length;

  void _log(String msg) {
    _activityLog.add(msg);
    if (_activityLog.length > 30) {
      _activityLog.removeRange(0, _activityLog.length - 30);
    }
  }

  _InternalPlayer? _findPlayer(String playerId) {
    for (final p in _players) {
      if (p.playerId == playerId) return p;
    }
    return null;
  }

  void updateSettings(String requesterId, GameSettings next) {
    if (requesterId != hostId) throw StateError('Only host can change settings.');
    if (phase != GamePhase.lobby) throw StateError('Settings locked during game.');
    settings = next;
  }

  void addHumanPlayer(String playerId, String name) {
    if (_findPlayer(playerId) != null) return;
    if (phase != GamePhase.lobby) throw StateError('Game already in progress.');
    if (_players.length >= settings.maxPlayers) throw StateError('Room is full.');
    _players.add(_InternalPlayer(playerId: playerId, name: name.trim().isEmpty ? 'Player' : name.trim()));
    _log('$name joined the table.');
  }

  void addBot(String requesterId, BotSkill skill) {
    if (requesterId != hostId) throw StateError('Only host can add bots.');
    if (phase != GamePhase.lobby) throw StateError('Can only add bots in lobby.');
    if (_players.length >= settings.maxPlayers) throw StateError('Room is full.');
    _botSeq++;
    final used = _players.map((p) => p.name).toSet();
    final base = _botNames.firstWhere(
      (n) => !used.contains('Bot $n'),
      orElse: () => 'CPU $_botSeq',
    );
    final bName = base.startsWith('CPU') ? base : 'Bot $base';
    _players.add(_InternalPlayer(
      playerId: 'bot_$_botSeq',
      name: bName,
      isBot: true,
      skill: skill,
    ));
    _log('Added $bName (${botSkillLabel(skill)}).');
  }

  void removeBot(String requesterId, String botId) {
    if (requesterId != hostId) throw StateError('Only host can remove bots.');
    if (phase != GamePhase.lobby) throw StateError('Can only remove bots in lobby.');
    _players.removeWhere((p) => p.isBot && p.playerId == botId);
  }

  void updateBotSkill(String requesterId, String botId, BotSkill skill) {
    if (requesterId != hostId) throw StateError('Only host can change bot difficulty.');
    if (phase != GamePhase.lobby) throw StateError('Can only change bot difficulty in lobby.');
    final bot = _findPlayer(botId);
    if (bot == null || !bot.isBot) throw StateError('Bot not found.');
    bot.skill = skill;
    _log('${bot.name} set to ${botSkillLabel(skill)}.');
  }

  void _raiseAlert(String msg) {
    _alertSeq++;
    _alertMessage = msg;
    _log(msg);
  }

  void handlePlayerDisconnect(String playerId) {
    final p = _findPlayer(playerId);
    if (p == null || p.isBot) return;
    if (playerId == hostId) {
      abandoned = true;
      _raiseAlert('Host disconnected — game ended.');
      return;
    }
    if (phase == GamePhase.lobby) {
      _players.removeWhere((pl) => pl.playerId == playerId);
      _raiseAlert('${p.name} disconnected from the lobby.');
    } else {
      final oldName = p.name;
      p.isBot = true;
      p.disconnected = true;
      p.skill = BotSkill.casual;
      p.name = '$oldName (Bot)';
      _raiseAlert('$oldName disconnected — AI took over their seat.');
      if (phase == GamePhase.solving && !p.submitted) {
        _botSolve(p);
        if (_players.every((pl) => pl.submitted)) resolveRound();
      } else if (phase == GamePhase.cycling && !p.cycledReady) {
        _botCycleAndRefill(p);
        p.cycledReady = true;
        if (_players.every((pl) => pl.cycledReady)) _beginReplacementPhase();
      } else if (phase == GamePhase.replacing) {
        _advanceBotReplacements();
      }
    }
  }

  String _nextCardId(String prefix) {
    _cardSeq++;
    return '${prefix}_$_cardSeq';
  }

  void _initDecks() {
    final nums = <CardItem>[];
    for (var d = 0; d < 10; d++) {
      for (var c = 0; c < 6; c++) {
        nums.add(CardItem(id: _nextCardId('n'), type: CardType.number, value: '$d'));
      }
    }
    final ops = <CardItem>[];
    _defaultOpDeckCounts.forEach((op, count) {
      for (var c = 0; c < count; c++) {
        ops.add(CardItem(id: _nextCardId('o'), type: CardType.operatorCard, value: op));
      }
    });
    _numDeck = _Deck(nums, _rng);
    _opDeck = _Deck(ops, _rng);
  }

  List<CardItem> _reclaimBuried(CardType type) {
    final out = <CardItem>[];
    for (var i = 0; i < _slotTypes.length; i++) {
      if (_slotTypes[i] == type && _tableStacks[i].length > 1) {
        out.addAll(_tableStacks[i].sublist(0, _tableStacks[i].length - 1));
        _tableStacks[i] = [_tableStacks[i].last];
      }
    }
    return out;
  }

  void _refillPlayer(_InternalPlayer p) {
    var nCount = p.hand.where((c) => c.type == CardType.number).length;
    var oCount = p.hand.where((c) => c.type == CardType.operatorCard).length;
    while (nCount < 4) {
      final card = _numDeck.draw(() => _reclaimBuried(CardType.number));
      if (card == null) break;
      p.hand.add(card);
      nCount++;
    }
    while (oCount < 2) {
      final card = _opDeck.draw(() => _reclaimBuried(CardType.operatorCard));
      if (card == null) break;
      p.hand.add(card);
      oCount++;
    }
  }

  int? _evalTable({int? overrideIdx, CardItem? overrideCard}) {
    if (_tableStacks.isEmpty) return null;
    final vals = [for (final st in _tableStacks) st.last.value];
    if (overrideIdx != null && overrideCard != null) {
      vals[overrideIdx] = overrideCard.value;
    }
    if (settings.tableLayout == TableLayoutType.nnOpN) {
      final a = int.parse(vals[0]) * 10 + int.parse(vals[1]);
      final b = int.parse(vals[3]);
      return evaluateBodmas([a, b], [vals[2]], settings.divisionRule);
    } else {
      final a = int.parse(vals[0]) * 10 + int.parse(vals[1]);
      final b = int.parse(vals[3]);
      final c = int.parse(vals[5]);
      return evaluateBodmas([a, b, c], [vals[2], vals[4]], settings.divisionRule);
    }
  }

  int _initTable() {
    _slotTypes = settings.tableLayout == TableLayoutType.nnOpN
        ? [CardType.number, CardType.number, CardType.operatorCard, CardType.number]
        : [
            CardType.number,
            CardType.number,
            CardType.operatorCard,
            CardType.number,
            CardType.operatorCard,
            CardType.number,
          ];
    _tableStacks = [for (var i = 0; i < _slotTypes.length; i++) <CardItem>[]];

    for (var attempt = 0; attempt < 200; attempt++) {
      for (var i = 0; i < _tableStacks.length; i++) {
        if (_tableStacks[i].isNotEmpty) {
          if (_slotTypes[i] == CardType.number) {
            _numDeck.discardAll(_tableStacks[i]);
          } else {
            _opDeck.discardAll(_tableStacks[i]);
          }
          _tableStacks[i].clear();
        }
      }
      for (var i = 0; i < _slotTypes.length; i++) {
        final card = _slotTypes[i] == CardType.number
            ? _numDeck.draw(null)
            : _opDeck.draw(null);
        if (card == null) throw StateError('Deck exhausted during deal');
        _tableStacks[i].add(card);
      }
      final v = _evalTable();
      if (v != null) return v;
    }
    throw StateError('Failed to generate valid starting table');
  }

  void startGame(String requesterId) {
    if (requesterId != hostId) throw StateError('Only host can start.');
    if (_players.length < 2) throw StateError('Need at least 2 players.');
    _initDecks();
    roundNumber = 0;
    _winnerIds = [];
    replacementDeadline = null;
    for (final p in _players) {
      p.score = 0;
      p.hand = [];
      p.lastRoundPoints = 0;
      _refillPlayer(p);
    }
    target = _initTable();
    _log('Game started!');
    _startSolvingRound();
  }

  void backToLobby(String requesterId) {
    if (requesterId != hostId) throw StateError('Only host can return to lobby.');
    phase = GamePhase.lobby;
    roundDeadline = null;
    replacementDeadline = null;
    _winnerIds = [];
    _log('Returned to lobby.');
  }

  void _startSolvingRound() {
    roundNumber++;
    phase = GamePhase.solving;
    roundDeadline = settings.roundSeconds > 0
        ? DateTime.now().add(Duration(seconds: settings.roundSeconds))
        : null;
    replacementDeadline = null;
    _pendingDrawCard = null;
    for (final p in _players) {
      p.submitted = false;
      p.submissionCards = [];
      p.submissionEquation = null;
      p.submissionValue = null;
      p.submissionDistance = null;
      p.lastRoundPoints = 0;
      p.usedFullHand = false;
      p.fullHandDelta = 0;
      p.timedOut = false;
      p.cycledReady = false;
    }
    for (final p in _players) {
      if (p.isBot) _botSolve(p);
    }
    _log('Round $roundNumber — Target is $target!');
  }

  void _botSolve(_InternalPlayer p) {
    final solver = BodmasSolver.forBot(p.skill ?? BotSkill.casual, settings.divisionRule);
    final nums = p.hand.where((c) => c.type == CardType.number).map((c) => c.digit).toList();
    final ops = p.hand.where((c) => c.type == CardType.operatorCard).map((c) => c.value).toList();

    var sol = solver.solve(nums, ops, target!);
    // Expert bots check for risk-free Exact Full-Hand All-In!
    if (p.skill == BotSkill.expert) {
      final fh = solver.solve(nums, ops, target!, requireFullHand: true);
      if (fh != null && fh.exact) sol = fh;
    }

    p.submitted = true;
    if (sol == null) {
      p.submissionEquation = 'Passed';
      return;
    }

    final availN = p.hand.where((c) => c.type == CardType.number).toList();
    final availO = p.hand.where((c) => c.type == CardType.operatorCard).toList();
    final used = <CardItem>[];

    CardItem? takeN(int d) {
      final idx = availN.indexWhere((c) => c.digit == d);
      return idx >= 0 ? availN.removeAt(idx) : null;
    }

    CardItem? takeO(String op) {
      final idx = availO.indexWhere((c) => c.value == op);
      return idx >= 0 ? availO.removeAt(idx) : null;
    }

    for (var i = 0; i < sol.operands.length; i++) {
      for (final ch in sol.operands[i].toString().split('')) {
        final ci = takeN(int.parse(ch));
        if (ci != null) used.add(ci);
      }
      if (i < sol.ops.length) {
        final co = takeO(sol.ops[i]);
        if (co != null) used.add(co);
      }
    }

    final parsed = parseAndEvaluateCards(used, settings.divisionRule);
    p.submissionCards = used;
    p.submissionValue = parsed.value;
    p.submissionEquation = parsed.equation ?? sol.equation;
    p.submissionDistance = parsed.value != null ? (parsed.value! - target!).abs() : null;
  }

  void submitEquation(String playerId, List<String> cardIds, {bool passTurn = false}) {
    if (phase != GamePhase.solving) throw StateError('Not in solving phase.');
    final p = _findPlayer(playerId);
    if (p == null || p.isBot) throw StateError('Player not found.');
    if (p.submitted) return;

    if (passTurn || cardIds.isEmpty) {
      p.submitted = true;
      p.submissionEquation = 'Passed';
      _log('${p.name} locked in.');
    } else {
      final handMap = {for (final c in p.hand) c.id: c};
      if (cardIds.toSet().length != cardIds.length) {
        throw StateError('Duplicate card used.');
      }
      final chosen = <CardItem>[];
      for (final id in cardIds) {
        final c = handMap[id];
        if (c == null) throw StateError('Card not in hand.');
        chosen.add(c);
      }
      final parsed = parseAndEvaluateCards(chosen, settings.divisionRule);
      if (!parsed.isValid) throw StateError(parsed.error!);

      p.submitted = true;
      p.submissionCards = chosen;
      p.submissionValue = parsed.value;
      p.submissionEquation = parsed.equation;
      p.submissionDistance = (parsed.value! - target!).abs();
      _log('${p.name} locked in.');
    }

    if (_players.every((pl) => pl.submitted)) {
      resolveRound();
    }
  }

  void resolveRound() {
    if (phase != GamePhase.solving) return;
    roundDeadline = null;

    // Unsubmitted humans ran out of time -> -1 pt penalty (floored at 0)
    for (final p in _players) {
      if (!p.submitted) {
        p.submitted = true;
        p.timedOut = true;
        p.submissionEquation = 'Time Up';
        p.score = max(0, p.score - 1);
        p.lastRoundPoints -= 1;
        _log('${p.name} ran out of time (−1 pt)!');
      }
    }

    final validDists = _players
        .map((p) => p.submissionDistance)
        .whereType<int>()
        .toSet()
        .toList()
      ..sort();

    final roundWinners = <String>{};
    if (validDists.isNotEmpty) {
      final bestD = validDists.first;
      if (bestD == 0) {
        for (final p in _players) {
          if (p.submissionDistance == 0) {
            p.score += 3;
            p.lastRoundPoints += 3;
            roundWinners.add(p.playerId);
          }
        }
        final names = _players.where((p) => roundWinners.contains(p.playerId)).map((p) => p.name).join(', ');
        _log('Exact match (+3 pts): $names!');
      } else {
        for (final p in _players) {
          if (p.submissionDistance == bestD) {
            p.score += 1;
            p.lastRoundPoints += 1;
            roundWinners.add(p.playerId);
          }
        }
        final names = _players.where((p) => roundWinners.contains(p.playerId)).map((p) => p.name).join(', ');
        _log('Closest (+1 pt, off by $bestD): $names!');
      }
    }

    // Full-Hand ("All-In") +1 bonus if won / -1 penalty (floored at 0) if missed
    for (final p in _players) {
      if (p.hand.isNotEmpty &&
          p.submissionCards.length == p.hand.length &&
          p.submissionValue != null) {
        p.usedFullHand = true;
        if (roundWinners.contains(p.playerId)) {
          p.score += 1;
          p.lastRoundPoints += 1;
          p.fullHandDelta = 1;
          _log('${p.name} won All-In (+1 bonus pt)!');
        } else {
          p.score = max(0, p.score - 1);
          p.lastRoundPoints -= 1;
          p.fullHandDelta = -1;
          _log('${p.name} missed All-In (−1 pt)!');
        }
      }
    }

    // Check victory
    final maxScore = _players.map((p) => p.score).reduce(max);
    if (maxScore >= settings.targetScore) {
      phase = GamePhase.gameOver;
      _winnerIds = _players.where((p) => p.score == maxScore).map((p) => p.playerId).toList();
      final wNames = _players.where((p) => _winnerIds.contains(p.playerId)).map((p) => p.name).join(' & ');
      _log('Game Over! Winner: $wNames ($maxScore pts)!');
      return;
    }

    // Discard used cards before CYCLING
    for (final p in _players) {
      final usedIds = p.submissionCards.map((c) => c.id).toSet();
      final keep = <CardItem>[];
      for (final c in p.hand) {
        if (usedIds.contains(c.id)) {
          if (c.type == CardType.number) {
            _numDeck.discard(c);
          } else {
            _opDeck.discard(c);
          }
        } else {
          keep.add(c);
        }
      }
      p.hand = keep;
    }

    phase = GamePhase.cycling;
    for (final p in _players) {
      if (p.isBot) {
        _botCycleAndRefill(p);
        p.cycledReady = true;
      }
    }
    if (_players.every((p) => p.cycledReady)) {
      _beginReplacementPhase();
    }
  }

  void _botCycleAndRefill(_InternalPlayer p) {
    final zeroIdx = p.hand.indexWhere((c) => c.type == CardType.number && c.value == '0');
    if (zeroIdx >= 0) _numDeck.discard(p.hand.removeAt(zeroIdx));
    final divIdx = p.hand.indexWhere((c) => c.type == CardType.operatorCard && c.value == '/');
    if (divIdx >= 0) _opDeck.discard(p.hand.removeAt(divIdx));
    _refillPlayer(p);
  }

  void submitCycle(String playerId, List<String> discardIds) {
    if (phase != GamePhase.cycling) throw StateError('Not in hand refresh phase.');
    final p = _findPlayer(playerId);
    if (p == null || p.isBot || p.cycledReady) return;

    final handMap = {for (final c in p.hand) c.id: c};
    var nDisc = 0;
    var oDisc = 0;
    final toDiscard = <CardItem>[];
    for (final id in discardIds.toSet()) {
      final c = handMap[id];
      if (c == null) throw StateError('Card not in remaining hand.');
      if (c.type == CardType.number) {
        nDisc++;
      } else {
        oDisc++;
      }
      toDiscard.add(c);
    }
    if (nDisc > 1 || oDisc > 1) {
      throw StateError('Discard at most 1 Number and 1 Operator.');
    }
    for (final c in toDiscard) {
      p.hand.remove(c);
      if (c.type == CardType.number) {
        _numDeck.discard(c);
      } else {
        _opDeck.discard(c);
      }
    }
    _refillPlayer(p);
    p.cycledReady = true;

    if (_players.every((pl) => pl.cycledReady)) {
      _beginReplacementPhase();
    }
  }

  void _beginReplacementPhase() {
    phase = GamePhase.replacing;
    _pendingDrawCard = null;
    final ordered = List.of(_players)..shuffle(_rng);
    int distKey(_InternalPlayer p) => p.submissionDistance ?? 1000000000;
    if (settings.replacementOrder == ReplacementOrder.loserLast) {
      ordered.sort((a, b) => distKey(a).compareTo(distKey(b)));
    } else {
      ordered.sort((a, b) => distKey(b).compareTo(distKey(a)));
    }

    _replacementQueue.clear();
    for (final p in ordered) {
      final hitExact = p.submissionDistance == 0;
      final count = _players.length >= 5 ? 1 : (hitExact ? 2 : 1);
      _replacementQueue.add((p.playerId, count));
    }
    _advanceBotReplacements();
  }

  void _advanceBotReplacements() {
    while (_replacementQueue.isNotEmpty) {
      final (pid, rem) = _replacementQueue.first;
      final p = _findPlayer(pid);
      if (p == null || !p.isBot) {
        replacementDeadline = settings.replacementSeconds > 0
            ? DateTime.now().add(Duration(seconds: settings.replacementSeconds))
            : null;
        return;
      }
      _botDoOneReplacement(p);
      if (rem > 1) {
        _replacementQueue[0] = (pid, rem - 1);
      } else {
        _replacementQueue.removeAt(0);
      }
    }
    replacementDeadline = null;
    target = _evalTable() ?? _initTable();
    _startSolvingRound();
  }

  void _botDoOneReplacement(_InternalPlayer p) {
    final topVals = _tableStacks.map((st) => st.last.value).toList();
    final drawOp = topVals.contains('/')
        ? _rng.nextDouble() < 0.55
        : _rng.nextDouble() < 0.30;
    final pileType = drawOp ? CardType.operatorCard : CardType.number;
    final deck = pileType == CardType.number ? _numDeck : _opDeck;
    final slots = [
      for (var i = 0; i < _slotTypes.length; i++)
        if (_slotTypes[i] == pileType) i,
    ];
    final solver = BodmasSolver.forBot(p.skill ?? BotSkill.casual, settings.divisionRule);
    final pNums = p.hand.where((c) => c.type == CardType.number).map((c) => c.digit).toList();
    final pOps = p.hand.where((c) => c.type == CardType.operatorCard).map((c) => c.value).toList();

    for (var attempt = 0; attempt < 8; attempt++) {
      final card = deck.draw(() => _reclaimBuried(pileType));
      if (card == null) return;
      final valid = <(int, int)>[];
      for (final s in slots) {
        final nt = _evalTable(overrideIdx: s, overrideCard: card);
        if (nt != null) valid.add((s, nt));
      }
      if (valid.isEmpty) {
        deck.discard(card);
        continue;
      }
      var bestSlot = valid.first.$1;
      var bestDist = 1000000000;
      for (final (s, nt) in valid) {
        final sol = solver.solve(pNums, pOps, nt);
        final d = sol?.distance ?? 1000000000;
        if (d < bestDist) {
          bestDist = d;
          bestSlot = s;
          if (d == 0) break;
        }
      }
      _tableStacks[bestSlot].add(card);
      target = _evalTable() ?? target;
      _log('${p.name} placed [${card.displaySymbol}] on slot ${bestSlot + 1} (Target → $target).');
      return;
    }
  }

  CardItem drawReplacement(String playerId, CardType pileType) {
    if (phase != GamePhase.replacing || _replacementQueue.isEmpty) {
      throw StateError('Not in replacement phase.');
    }
    if (_replacementQueue.first.$1 != playerId) {
      throw StateError('Not your turn to replace.');
    }
    if (_pendingDrawCard != null) return _pendingDrawCard!;

    final deck = pileType == CardType.number ? _numDeck : _opDeck;
    final slots = [
      for (var i = 0; i < _slotTypes.length; i++)
        if (_slotTypes[i] == pileType) i,
    ];
    for (var attempt = 0; attempt < 12; attempt++) {
      final card = deck.draw(() => _reclaimBuried(pileType));
      if (card == null) throw StateError('Deck empty.');
      if (slots.any((s) => _evalTable(overrideIdx: s, overrideCard: card) != null)) {
        _pendingDrawCard = card;
        return card;
      }
      deck.discard(card);
    }
    throw StateError('No legal card available.');
  }

  void placeReplacement(String playerId, int slotIndex) {
    if (phase != GamePhase.replacing || _replacementQueue.isEmpty) {
      throw StateError('Not in replacement phase.');
    }
    final (currPid, rem) = _replacementQueue.first;
    if (currPid != playerId) throw StateError('Not your turn.');
    final card = _pendingDrawCard;
    if (card == null) throw StateError('Draw a card first.');
    if (slotIndex < 0 || slotIndex >= _slotTypes.length) {
      throw StateError('Invalid table slot.');
    }
    if (_slotTypes[slotIndex] != card.type) {
      throw StateError('Must cover matching card type.');
    }
    final newTarget = _evalTable(overrideIdx: slotIndex, overrideCard: card);
    if (newTarget == null) {
      throw StateError('Invalid division — choose another slot.');
    }

    _tableStacks[slotIndex].add(card);
    _pendingDrawCard = null;
    target = newTarget;
    final p = _findPlayer(playerId);
    _log('${p?.name ?? 'Player'} placed [${card.displaySymbol}] on slot ${slotIndex + 1} (Target → $target).');

    if (rem > 1) {
      _replacementQueue[0] = (currPid, rem - 1);
    } else {
      _replacementQueue.removeAt(0);
    }
    _advanceBotReplacements();
  }

  void autoPlaceTimedOutReplacement() {
    if (phase != GamePhase.replacing || _replacementQueue.isEmpty) return;
    final (currPid, rem) = _replacementQueue.first;
    final p = _findPlayer(currPid);

    var placed = false;
    final pending = _pendingDrawCard;
    if (pending != null) {
      final legal = [
        for (var i = 0; i < _slotTypes.length; i++)
          if (_slotTypes[i] == pending.type &&
              _evalTable(overrideIdx: i, overrideCard: pending) != null)
            i,
      ];
      if (legal.isNotEmpty) {
        final s = legal[_rng.nextInt(legal.length)];
        _tableStacks[s].add(pending);
        _pendingDrawCard = null;
        target = _evalTable() ?? target;
        _log('${p?.name ?? 'Player'} timed out — [${pending.displaySymbol}] placed randomly (Target → $target).');
        placed = true;
      } else {
        if (pending.type == CardType.number) {
          _numDeck.discard(pending);
        } else {
          _opDeck.discard(pending);
        }
        _pendingDrawCard = null;
      }
    }

    if (!placed) {
      final types = [CardType.number, CardType.operatorCard]..shuffle(_rng);
      for (final pt in types) {
        final deck = pt == CardType.number ? _numDeck : _opDeck;
        for (var attempt = 0; attempt < 10; attempt++) {
          final c = deck.draw(() => _reclaimBuried(pt));
          if (c == null) break;
          final legal = [
            for (var i = 0; i < _slotTypes.length; i++)
              if (_slotTypes[i] == pt && _evalTable(overrideIdx: i, overrideCard: c) != null) i,
          ];
          if (legal.isNotEmpty) {
            final s = legal[_rng.nextInt(legal.length)];
            _tableStacks[s].add(c);
            target = _evalTable() ?? target;
            _log('${p?.name ?? 'Player'} timed out — [${c.displaySymbol}] placed randomly (Target → $target).');
            placed = true;
            break;
          }
          deck.discard(c);
        }
        if (placed) break;
      }
    }

    if (rem > 1) {
      _replacementQueue[0] = (currPid, rem - 1);
    } else {
      _replacementQueue.removeAt(0);
    }
    _advanceBotReplacements();
  }

  /// Called periodically (e.g., every 500ms) by host timer. Returns true if state changed.
  bool tick(DateTime now) {
    if (phase == GamePhase.solving && roundDeadline != null && !now.isBefore(roundDeadline!)) {
      resolveRound();
      return true;
    }
    if (phase == GamePhase.replacing &&
        replacementDeadline != null &&
        !now.isBefore(replacementDeadline!)) {
      autoPlaceTimedOutReplacement();
      return true;
    }
    return false;
  }

  GameStateSnapshot snapshotFor(String viewerId) {
    final now = DateTime.now();
    double? timeLeft;
    if (phase == GamePhase.solving && roundDeadline != null) {
      timeLeft = max(0.0, roundDeadline!.difference(now).inMilliseconds / 1000.0);
    } else if (phase == GamePhase.replacing && replacementDeadline != null) {
      timeLeft = max(0.0, replacementDeadline!.difference(now).inMilliseconds / 1000.0);
    }

    final activePid = _replacementQueue.isNotEmpty ? _replacementQueue.first.$1 : null;
    final activeRem = _replacementQueue.isNotEmpty ? _replacementQueue.first.$2 : 0;

    final slots = <TableSlotView>[];
    for (var i = 0; i < _tableStacks.length; i++) {
      final st = _tableStacks[i];
      if (st.isEmpty) continue;
      final legal = _pendingDrawCard != null &&
          activePid == viewerId &&
          _slotTypes[i] == _pendingDrawCard!.type &&
          _evalTable(overrideIdx: i, overrideCard: _pendingDrawCard) != null;
      slots.add(TableSlotView(
        index: i,
        type: _slotTypes[i],
        card: st.last,
        stackDepth: st.length,
        legalTarget: legal,
      ));
    }

    final reveal = phase == GamePhase.cycling ||
        phase == GamePhase.replacing ||
        phase == GamePhase.gameOver;

    final pViews = _players.map((p) {
      final isSelf = p.playerId == viewerId;
      return PlayerView(
        playerId: p.playerId,
        name: p.name,
        isBot: p.isBot,
        skill: p.skill,
        score: p.score,
        submitted: p.submitted,
        cycledReady: p.cycledReady,
        lastRoundPoints: p.lastRoundPoints,
        usedFullHand: p.usedFullHand,
        fullHandDelta: p.fullHandDelta,
        timedOut: p.timedOut,
        disconnected: p.disconnected,
        equation: (reveal || isSelf) ? p.submissionEquation : null,
        value: (reveal || isSelf) ? p.submissionValue : null,
        distance: (reveal || isSelf) ? p.submissionDistance : null,
        hand: isSelf ? List.of(p.hand) : null,
        handCount: p.hand.length,
      );
    }).toList();

    return GameStateSnapshot(
      roomId: roomId,
      roomName: roomName,
      hostId: hostId,
      viewerId: viewerId,
      phase: phase,
      roundNumber: roundNumber,
      target: target,
      timeLeft: timeLeft,
      settings: settings,
      tableSlots: slots,
      players: pViews,
      activeReplacer: activePid,
      activeReplacementsLeft: activeRem,
      pendingDrawCard: activePid == viewerId ? _pendingDrawCard : null,
      winnerIds: List.of(_winnerIds),
      activityLog: _activityLog.length > 10
          ? _activityLog.sublist(_activityLog.length - 10)
          : List.of(_activityLog),
      numDeckLeft: phase == GamePhase.lobby ? 60 : _numDeck.drawPile.length,
      opDeckLeft: phase == GamePhase.lobby ? 44 : _opDeck.drawPile.length,
      abandoned: abandoned,
      alertMessage: _alertMessage,
      alertSeq: _alertSeq,
    );
  }
}
