/// Core immutable data models for NumUp Flutter app.

enum CardType { number, operatorCard }

enum BotSkill { novice, casual, expert }

enum GamePhase { lobby, solving, cycling, replacing, gameOver }

enum TableLayoutType { nnOpN, nnOpNOpN }

enum DivisionRule { exact, round }

enum ReplacementOrder { loserLast, winnerLast }

String botSkillLabel(BotSkill? skill) {
  return switch (skill) {
    BotSkill.novice => 'Novice (Kid)',
    BotSkill.casual => 'Casual',
    BotSkill.expert => 'Expert (Adult)',
    null => 'Human',
  };
}

String prettyOp(String op) {
  return switch (op) {
    '+' => '+',
    '-' => '−',
    '*' => '×',
    '/' => '÷',
    _ => op,
  };
}

class CardItem {
  final String id;
  final CardType type;
  final String value; // '0'..'9' for number, '+', '-', '*', '/' for operator

  const CardItem({
    required this.id,
    required this.type,
    required this.value,
  });

  int get digit => int.parse(value);
  String get displaySymbol => type == CardType.operatorCard ? prettyOp(value) : value;

  Map<String, dynamic> toJson() => {
        'id': id,
        'type': type == CardType.number ? 'N' : 'OP',
        'value': value,
      };

  factory CardItem.fromJson(Map<String, dynamic> json) => CardItem(
        id: json['id'] as String,
        type: json['type'] == 'N' ? CardType.number : CardType.operatorCard,
        value: json['value'].toString(),
      );
}

class GameSettings {
  final int maxPlayers;
  final TableLayoutType tableLayout;
  final int roundSeconds; // 0 = Unlimited
  final int replacementSeconds; // 0 = Unlimited (default 30)
  final DivisionRule divisionRule;
  final int targetScore;
  final ReplacementOrder replacementOrder;

  const GameSettings({
    this.maxPlayers = 4,
    this.tableLayout = TableLayoutType.nnOpN,
    this.roundSeconds = 60,
    this.replacementSeconds = 30,
    this.divisionRule = DivisionRule.exact,
    this.targetScore = 15,
    this.replacementOrder = ReplacementOrder.loserLast,
  });

  GameSettings copyWith({
    int? maxPlayers,
    TableLayoutType? tableLayout,
    int? roundSeconds,
    int? replacementSeconds,
    DivisionRule? divisionRule,
    int? targetScore,
    ReplacementOrder? replacementOrder,
  }) {
    return GameSettings(
      maxPlayers: maxPlayers ?? this.maxPlayers,
      tableLayout: tableLayout ?? this.tableLayout,
      roundSeconds: roundSeconds ?? this.roundSeconds,
      replacementSeconds: replacementSeconds ?? this.replacementSeconds,
      divisionRule: divisionRule ?? this.divisionRule,
      targetScore: targetScore ?? this.targetScore,
      replacementOrder: replacementOrder ?? this.replacementOrder,
    );
  }

  String get layoutLabel =>
      tableLayout == TableLayoutType.nnOpN ? 'NN op N' : 'NN op N op N';

  Map<String, dynamic> toJson() => {
        'maxPlayers': maxPlayers,
        'tableLayout': tableLayout.name,
        'roundSeconds': roundSeconds,
        'replacementSeconds': replacementSeconds,
        'divisionRule': divisionRule.name,
        'targetScore': targetScore,
        'replacementOrder': replacementOrder.name,
      };

  factory GameSettings.fromJson(Map<String, dynamic> json) => GameSettings(
        maxPlayers: (json['maxPlayers'] as num?)?.toInt() ?? 4,
        tableLayout: TableLayoutType.values.firstWhere(
          (e) => e.name == json['tableLayout'],
          orElse: () => TableLayoutType.nnOpN,
        ),
        roundSeconds: (json['roundSeconds'] as num?)?.toInt() ?? 60,
        replacementSeconds: (json['replacementSeconds'] as num?)?.toInt() ?? 30,
        divisionRule: DivisionRule.values.firstWhere(
          (e) => e.name == json['divisionRule'],
          orElse: () => DivisionRule.exact,
        ),
        targetScore: (json['targetScore'] as num?)?.toInt() ?? 15,
        replacementOrder: ReplacementOrder.values.firstWhere(
          (e) => e.name == json['replacementOrder'],
          orElse: () => ReplacementOrder.loserLast,
        ),
      );
}

class TableSlotView {
  final int index;
  final CardType type;
  final CardItem card;
  final int stackDepth;
  final bool legalTarget;

  const TableSlotView({
    required this.index,
    required this.type,
    required this.card,
    required this.stackDepth,
    required this.legalTarget,
  });

  Map<String, dynamic> toJson() => {
        'index': index,
        'type': type == CardType.number ? 'N' : 'OP',
        'card': card.toJson(),
        'stackDepth': stackDepth,
        'legalTarget': legalTarget,
      };

  factory TableSlotView.fromJson(Map<String, dynamic> json) => TableSlotView(
        index: (json['index'] as num).toInt(),
        type: json['type'] == 'N' ? CardType.number : CardType.operatorCard,
        card: CardItem.fromJson(json['card'] as Map<String, dynamic>),
        stackDepth: (json['stackDepth'] as num).toInt(),
        legalTarget: json['legalTarget'] as bool? ?? false,
      );
}

class PlayerView {
  final String playerId;
  final String name;
  final bool isBot;
  final BotSkill? skill;
  final int score;
  final bool submitted;
  final bool cycledReady;
  final int lastRoundPoints;
  final bool usedFullHand;
  final int fullHandDelta;
  final bool timedOut;
  final bool disconnected;
  final String? equation;
  final int? value;
  final int? distance;
  final List<CardItem>? hand;
  final int handCount;

  const PlayerView({
    required this.playerId,
    required this.name,
    required this.isBot,
    this.skill,
    required this.score,
    required this.submitted,
    required this.cycledReady,
    required this.lastRoundPoints,
    required this.usedFullHand,
    required this.fullHandDelta,
    required this.timedOut,
    this.disconnected = false,
    this.equation,
    this.value,
    this.distance,
    this.hand,
    required this.handCount,
  });

  Map<String, dynamic> toJson() => {
        'playerId': playerId,
        'name': name,
        'isBot': isBot,
        'skill': skill?.name,
        'score': score,
        'submitted': submitted,
        'cycledReady': cycledReady,
        'lastRoundPoints': lastRoundPoints,
        'usedFullHand': usedFullHand,
        'fullHandDelta': fullHandDelta,
        'timedOut': timedOut,
        'disconnected': disconnected,
        'equation': equation,
        'value': value,
        'distance': distance,
        'hand': hand?.map((c) => c.toJson()).toList(),
        'handCount': handCount,
      };

  factory PlayerView.fromJson(Map<String, dynamic> json) => PlayerView(
        playerId: json['playerId'] as String,
        name: json['name'] as String,
        isBot: json['isBot'] as bool? ?? false,
        skill: json['skill'] == null
            ? null
            : BotSkill.values.firstWhere(
                (e) => e.name == json['skill'],
                orElse: () => BotSkill.casual,
              ),
        score: (json['score'] as num?)?.toInt() ?? 0,
        submitted: json['submitted'] as bool? ?? false,
        cycledReady: json['cycledReady'] as bool? ?? false,
        lastRoundPoints: (json['lastRoundPoints'] as num?)?.toInt() ?? 0,
        usedFullHand: json['usedFullHand'] as bool? ?? false,
        fullHandDelta: (json['fullHandDelta'] as num?)?.toInt() ?? 0,
        timedOut: json['timedOut'] as bool? ?? false,
        disconnected: json['disconnected'] as bool? ?? false,
        equation: json['equation'] as String?,
        value: (json['value'] as num?)?.toInt(),
        distance: (json['distance'] as num?)?.toInt(),
        hand: (json['hand'] as List?)
            ?.map((e) => CardItem.fromJson(e as Map<String, dynamic>))
            .toList(),
        handCount: (json['handCount'] as num?)?.toInt() ?? 0,
      );
}

class GameStateSnapshot {
  final String roomId;
  final String roomName;
  final String hostId;
  final String viewerId;
  final GamePhase phase;
  final int roundNumber;
  final int? target;
  final double? timeLeft;
  final GameSettings settings;
  final List<TableSlotView> tableSlots;
  final List<PlayerView> players;
  final String? activeReplacer;
  final int activeReplacementsLeft;
  final CardItem? pendingDrawCard;
  final List<String> winnerIds;
  final List<String> activityLog;
  final int numDeckLeft;
  final int opDeckLeft;
  final bool abandoned;
  final String? alertMessage;
  final int alertSeq;

  const GameStateSnapshot({
    required this.roomId,
    required this.roomName,
    required this.hostId,
    required this.viewerId,
    required this.phase,
    required this.roundNumber,
    required this.target,
    required this.timeLeft,
    required this.settings,
    required this.tableSlots,
    required this.players,
    required this.activeReplacer,
    required this.activeReplacementsLeft,
    required this.pendingDrawCard,
    required this.winnerIds,
    required this.activityLog,
    required this.numDeckLeft,
    required this.opDeckLeft,
    this.abandoned = false,
    this.alertMessage,
    this.alertSeq = 0,
  });

  PlayerView? get me {
    for (final p in players) {
      if (p.playerId == viewerId) return p;
    }
    return null;
  }

  bool get isHost => hostId == viewerId;

  Map<String, dynamic> toJson() => {
        'roomId': roomId,
        'roomName': roomName,
        'hostId': hostId,
        'viewerId': viewerId,
        'phase': phase.name,
        'roundNumber': roundNumber,
        'target': target,
        'timeLeft': timeLeft,
        'settings': settings.toJson(),
        'tableSlots': tableSlots.map((s) => s.toJson()).toList(),
        'players': players.map((p) => p.toJson()).toList(),
        'activeReplacer': activeReplacer,
        'activeReplacementsLeft': activeReplacementsLeft,
        'pendingDrawCard': pendingDrawCard?.toJson(),
        'winnerIds': winnerIds,
        'activityLog': activityLog,
        'numDeckLeft': numDeckLeft,
        'opDeckLeft': opDeckLeft,
        'abandoned': abandoned,
        'alertMessage': alertMessage,
        'alertSeq': alertSeq,
      };

  factory GameStateSnapshot.fromJson(Map<String, dynamic> json) => GameStateSnapshot(
        roomId: json['roomId'] as String? ?? '',
        roomName: json['roomName'] as String? ?? 'NumUp',
        hostId: json['hostId'] as String? ?? '',
        viewerId: json['viewerId'] as String? ?? '',
        phase: GamePhase.values.firstWhere(
          (e) => e.name == json['phase'],
          orElse: () => GamePhase.lobby,
        ),
        roundNumber: (json['roundNumber'] as num?)?.toInt() ?? 0,
        target: (json['target'] as num?)?.toInt(),
        timeLeft: (json['timeLeft'] as num?)?.toDouble(),
        settings: GameSettings.fromJson(
          (json['settings'] as Map<String, dynamic>?) ?? const {},
        ),
        tableSlots: ((json['tableSlots'] as List?) ?? const [])
            .map((e) => TableSlotView.fromJson(e as Map<String, dynamic>))
            .toList(),
        players: ((json['players'] as List?) ?? const [])
            .map((e) => PlayerView.fromJson(e as Map<String, dynamic>))
            .toList(),
        activeReplacer: json['activeReplacer'] as String?,
        activeReplacementsLeft: (json['activeReplacementsLeft'] as num?)?.toInt() ?? 0,
        pendingDrawCard: json['pendingDrawCard'] == null
            ? null
            : CardItem.fromJson(json['pendingDrawCard'] as Map<String, dynamic>),
        winnerIds: ((json['winnerIds'] as List?) ?? const []).cast<String>(),
        activityLog: ((json['activityLog'] as List?) ?? const []).cast<String>(),
        numDeckLeft: (json['numDeckLeft'] as num?)?.toInt() ?? 60,
        opDeckLeft: (json['opDeckLeft'] as num?)?.toInt() ?? 44,
        abandoned: json['abandoned'] as bool? ?? false,
        alertMessage: json['alertMessage'] as String?,
        alertSeq: (json['alertSeq'] as num?)?.toInt() ?? 0,
      );
}
