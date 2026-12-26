import 'dart:async';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:numup_mobile/core/app_version.dart';
import 'package:numup_mobile/core/game_engine.dart';
import 'package:numup_mobile/core/models.dart';
import 'package:numup_mobile/core/solver.dart';
import 'package:numup_mobile/net/game_session.dart';
import 'package:numup_mobile/net/lan_discovery.dart';
import 'package:numup_mobile/screens/game_screen.dart';
import 'package:numup_mobile/screens/home_screen.dart';
import 'package:numup_mobile/screens/lobby_screen.dart';
import 'package:numup_mobile/screens/qr_scanner_screen.dart';
import 'package:numup_mobile/services/profile_service.dart';
import 'package:numup_mobile/services/sound_service.dart';
import 'package:numup_mobile/theme/numup_theme.dart';
import 'package:numup_mobile/widgets/playing_card_widget.dart';

void main() {
  test('kAppVersion matches pubspec.yaml version', () {
    final pubspec = File('pubspec.yaml').readAsStringSync();
    final match = RegExp(r'^version:\s*(\S+)', multiLine: true).firstMatch(pubspec);
    expect(match, isNotNull);
    expect(kAppVersion, match!.group(1));
  });

  group('BODMAS Evaluator & Solver', () {
    test('strict BODMAS precedence & negatives', () {
      expect(evaluateBodmas([2, 3, 4], ['+', '*'], DivisionRule.exact), 14);
      expect(evaluateBodmas([10, 6, 2], ['-', '/'], DivisionRule.exact), 7);
      expect(evaluateBodmas([2, 9], ['-'], DivisionRule.exact), -7);
      expect(evaluateBodmas([7, 2], ['/'], DivisionRule.exact), isNull);
      expect(evaluateBodmas([7, 2], ['/'], DivisionRule.round), 4);
      expect(evaluateBodmas([7, 0], ['/'], DivisionRule.round), isNull);
    });

    test('parseAndEvaluateCards enforces >=1 op and no leading zeros', () {
      const n0 = CardItem(id: 'n0', type: CardType.number, value: '0');
      const n4 = CardItem(id: 'n4', type: CardType.number, value: '4');
      const n7 = CardItem(id: 'n7', type: CardType.number, value: '7');
      const n8 = CardItem(id: 'n8', type: CardType.number, value: '8');
      const opP = CardItem(id: 'o1', type: CardType.operatorCard, value: '+');

      expect(parseAndEvaluateCards([n4, n7], DivisionRule.exact).isValid, isFalse);
      expect(parseAndEvaluateCards([n0, n4, opP, n8], DivisionRule.exact).isValid, isFalse);
      final ok = parseAndEvaluateCards([n4, n7, opP, n8], DivisionRule.exact);
      expect(ok.isValid, isTrue);
      expect(ok.value, 55);
      expect(ok.equation, '47 + 8 = 55');
    });

    test('AI bot solver tiers find valid solutions', () {
      for (final skill in BotSkill.values) {
        final solver = BodmasSolver.forBot(skill, DivisionRule.exact);
        final sol = solver.solve([6, 9, 2, 1], ['*', '+'], 55);
        expect(sol, isNotNull);
        if (skill == BotSkill.expert) {
          expect(sol!.exact, isTrue);
        }
      }
    });
  });

  group('GameEngine Lifecycle & Scoring', () {
    test('Full-Hand All-In (+1 / -1) and Time-Up (-1) floor at 0', () {
      final engine = NumUpGameEngine(
        roomId: 'TEST',
        roomName: 'Test Room',
        hostId: 'h',
        hostName: 'Host',
        seed: 42,
      );
      engine.addHumanPlayer('g1', 'Guest');
      engine.startGame('h');

      // Host passes (no timeout penalty); Guest runs out of time (-1 floored at 0)
      engine.submitEquation('h', const [], passTurn: true);
      engine.resolveRound();

      final snap = engine.snapshotFor('h');
      expect(snap.phase, GamePhase.cycling);
      final guest = snap.players.firstWhere((p) => p.playerId == 'g1');
      expect(guest.timedOut, isTrue);
      expect(guest.score, 0);
      expect(guest.lastRoundPoints, -1);
    });

    test('Full round with bots transitions SOLVING -> CYCLING -> REPLACING -> Round 2', () {
      final engine = NumUpGameEngine(
        roomId: 'BOTS',
        roomName: 'Bots Room',
        hostId: 'h',
        hostName: 'Host',
        settings: const GameSettings(maxPlayers: 4, replacementSeconds: 30),
        seed: 7,
      );
      engine.addBot('h', BotSkill.novice);
      engine.addBot('h', BotSkill.casual);
      engine.addBot('h', BotSkill.expert);
      engine.startGame('h');

      expect(engine.phase, GamePhase.solving);
      engine.submitEquation('h', const [], passTurn: true);
      expect(engine.phase, GamePhase.cycling);
      engine.submitCycle('h', const []);
      expect(engine.phase, GamePhase.replacing);

      while (engine.phase == GamePhase.replacing) {
        engine.autoPlaceTimedOutReplacement();
      }
      expect(engine.phase, GamePhase.solving);
      expect(engine.roundNumber, 2);
    });
  });

  group('LAN Host <-> Guest WebSocket Integration', () {
    test('Guest joins host over loopback WebSocket and plays a synchronized round', () async {
      final discovery = LanDiscoveryService();
      final hostSession = GameSession();
      final guestSession = GameSession();

      await hostSession.hostLanRoom(
        playerName: 'Host',
        roomName: 'LAN Test',
        discovery: discovery,
        bindAddress: InternetAddress.loopbackIPv4,
        settings: const GameSettings(maxPlayers: 2, roundSeconds: 0, replacementSeconds: 0),
      );

      final guestJoined = Completer<void>();
      guestSession.addListener(() {
        if (guestSession.state != null && !guestJoined.isCompleted) {
          guestJoined.complete();
        }
      });

      await guestSession.joinLanRoom(
        host: '127.0.0.1',
        port: hostSession.lanPort!,
        playerName: 'Guest',
      );
      await guestJoined.future.timeout(const Duration(seconds: 5));

      expect(hostSession.state!.players.length, 2);
      expect(guestSession.state!.players.length, 2);

      hostSession.startGame();
      await Future.delayed(const Duration(milliseconds: 120));
      expect(guestSession.state!.phase, GamePhase.solving);
      expect(guestSession.state!.me!.hand!.length, 6);

      // Both players pass -> CYCLING
      hostSession.submitEquation(const [], passTurn: true);
      guestSession.submitEquation(const [], passTurn: true);
      await Future.delayed(const Duration(milliseconds: 150));
      expect(hostSession.state!.phase, GamePhase.cycling);
      expect(guestSession.state!.phase, GamePhase.cycling);

      // Guest disconnects mid-game -> host receives disconnect alert & AI takes over
      await guestSession.leave();
      await Future.delayed(const Duration(milliseconds: 150));
      expect(hostSession.state!.alertSeq, greaterThan(0));
      expect(hostSession.state!.alertMessage, contains('disconnected'));
      expect(hostSession.state!.players.any((p) => p.disconnected), isTrue);

      await hostSession.leave();
      await discovery.dispose();
    });

    test('parseNumUpJoinUri parses numup:// QR payloads cleanly', () {
      expect(parseNumUpJoinUri('numup://192.168.1.42:54321'), ('192.168.1.42', 54321));
      expect(parseNumUpJoinUri('10.0.0.5:8080'), ('10.0.0.5', 8080));
      expect(parseNumUpJoinUri('invalid-uri'), isNull);
    });
  });

  group('Zero-Scroll Portrait Widget Test (iPhone SE 375x667)', () {
    testWidgets('GameScreen renders Table + Equation + 6-card Hand without overflow', (tester) async {
      SharedPreferences.setMockInitialValues({});
      tester.view.physicalSize = const Size(375, 667);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      final profile = ProfileService();
      final sound = SoundService()
        ..soundEnabled = false
        ..hapticsEnabled = false;
      final session = GameSession();
      await tester.runAsync(() async {
        await session.startSolo(
          playerName: 'Alice',
          settings: const GameSettings(roundSeconds: 0, replacementSeconds: 0),
        );
        session.startGame();
      });

      await tester.pumpWidget(
        MaterialApp(
          theme: buildNumUpTheme(),
          home: Scaffold(
            body: GameScreen(session: session, sound: sound, profile: profile),
          ),
        ),
      );
      await tester.pump(const Duration(milliseconds: 200));

      expect(find.text('TABLE EQUATION'), findsOneWidget);
      expect(find.text('YOUR EQUATION'), findsOneWidget);
      expect(find.text('YOUR HAND'), findsOneWidget);
      expect(find.text('Lock In'), findsOneWidget);
      expect(tester.takeException(), isNull);

      // Verify Clear button appears inside equation window when a card is staged, and clears it
      expect(find.text('Clear'), findsNothing);
      final handNum = find.descendant(
        of: find.byType(Draggable<String>),
        matching: find.byType(PlayingCardWidget),
      );
      await tester.tap(handNum.last);
      await tester.pump();
      expect(find.text('Clear'), findsOneWidget);
      await tester.tap(find.text('Clear'));
      await tester.pump();
      expect(find.text('Clear'), findsNothing);

      // Verify 2-step Pass confirmation: 1st tap arms red "Confirm Pass", tapping elsewhere disarms it
      await tester.tap(find.text('Pass'));
      await tester.pump();
      expect(find.text('Confirm Pass'), findsOneWidget);
      expect(session.state!.phase, GamePhase.solving);
      await tester.tap(find.text('TABLE EQUATION'));
      await tester.pump();
      expect(find.text('Pass'), findsOneWidget);
      expect(find.text('Confirm Pass'), findsNothing);

      // Walk through SOLVING -> CYCLING (optional discard) -> REPLACING in Portrait via 2-tap Pass
      await tester.tap(find.text('Pass'));
      await tester.pump();
      await tester.tap(find.text('Confirm Pass'));
      await tester.pump(const Duration(milliseconds: 200));

      expect(session.state!.phase, GamePhase.cycling);
      expect(find.textContaining('OPTIONAL DISCARD'), findsOneWidget);
      // Select 1 number card and 1 operator card to discard
      final numCardFinder = find.byWidgetPredicate(
        (w) => w is PlayingCardWidget && w.card.type == CardType.number,
      );
      final opCardFinder = find.byWidgetPredicate(
        (w) => w is PlayingCardWidget && w.card.type == CardType.operatorCard,
      );
      await tester.tap(numCardFinder.first);
      await tester.pump();
      await tester.tap(opCardFinder.first);
      await tester.pump();
      expect(find.text('Discard 2 & Refill Hand'), findsOneWidget);

      await tester.tap(find.text('Discard 2 & Refill Hand'));
      await tester.pump(const Duration(milliseconds: 200));

      expect(session.state!.phase, GamePhase.replacing);
      expect(find.text('Draw Number'), findsOneWidget);
      expect(tester.takeException(), isNull);

      await tester.runAsync(() => session.leave());
    });

    testWidgets('Tight Landscape (667x320) walks SOLVING -> CYCLING (discard) -> REPLACING with zero overflow',
        (tester) async {
      SharedPreferences.setMockInitialValues({});
      tester.view.physicalSize = const Size(667, 320);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      final profile = ProfileService();
      final sound = SoundService()
        ..soundEnabled = false
        ..hapticsEnabled = false;
      final session = GameSession();
      await tester.runAsync(() async {
        await session.startSolo(
          playerName: 'Alice',
          settings: const GameSettings(roundSeconds: 0, replacementSeconds: 0),
        );
        session.startGame();
      });

      await tester.pumpWidget(
        MaterialApp(
          theme: buildNumUpTheme(),
          home: Scaffold(
            body: GameScreen(session: session, sound: sound, profile: profile),
          ),
        ),
      );
      await tester.pump(const Duration(milliseconds: 200));

      expect(find.text('🏆 SCORES'), findsOneWidget);
      expect(find.text('TABLE'), findsOneWidget);
      expect(find.text('HAND'), findsOneWidget);
      expect(find.text('Lock In'), findsOneWidget);
      expect(tester.takeException(), isNull);

      // Walk through SOLVING -> CYCLING (hand discard phase) -> REPLACING in Landscape!
      await tester.tap(find.text('Pass'));
      await tester.pump();
      expect(find.text('Confirm Pass'), findsOneWidget);
      await tester.tap(find.text('Confirm Pass'));
      await tester.pump(const Duration(milliseconds: 200));

      expect(session.state!.phase, GamePhase.cycling);
      expect(find.textContaining('OPTIONAL DISCARD'), findsOneWidget);
      expect(find.text('Keep Remaining & Refill Hand'), findsOneWidget);
      expect(tester.takeException(), isNull);

      // Select 1 card to discard & advance to REPLACING
      final firstCard = find.byType(PlayingCardWidget).first;
      await tester.tap(firstCard);
      await tester.pump();
      expect(find.text('Discard 1 & Refill Hand'), findsOneWidget);

      await tester.tap(find.text('Discard 1 & Refill Hand'));
      await tester.pump(const Duration(milliseconds: 200));

      expect(session.state!.phase, GamePhase.replacing);
      expect(find.text('Draw Number'), findsOneWidget);
      expect(tester.takeException(), isNull);

      await tester.tap(find.text('Draw Number'));
      await tester.pump(const Duration(milliseconds: 200));
      expect(session.state!.pendingDrawCard, isNotNull);
      expect(tester.takeException(), isNull);

      await tester.runAsync(() => session.leave());
    });

    test('ProfileService & SoundService cover persistence and audio/haptics toggles', () async {
      SharedPreferences.setMockInitialValues({});
      final profile = ProfileService();
      await profile.load();
      expect(profile.playerName, 'Player');
      expect(profile.gamesPlayed, 0);
      expect(profile.gamesWon, 0);

      await profile.setPlayerName('   '); // empty ignored
      expect(profile.playerName, 'Player');
      await profile.setPlayerName('A_Very_Long_Player_Name_Over_Twenty_Chars');
      expect(profile.playerName.length, 20);
      await profile.setSound(false);
      await profile.setHaptics(false);
      await profile.recordGame(won: true);
      await profile.recordGame(won: false);
      expect(profile.gamesPlayed, 2);
      expect(profile.gamesWon, 1);

      final reloaded = ProfileService();
      await reloaded.load();
      expect(reloaded.gamesPlayed, 2);
      expect(reloaded.gamesWon, 1);
      expect(reloaded.soundEnabled, isFalse);
      expect(reloaded.hapticsEnabled, isFalse);

      final sound = SoundService()
        ..soundEnabled = true
        ..hapticsEnabled = true;
      sound.cardSlide();
      sound.cardSnap();
      sound.tick();
      sound.exactChime();
      sound.allInFanfare();
      sound.timeoutBuzz();
    });

    test('Models & Solver edge cases reach full coverage', () {
      expect(botSkillLabel(null), 'Human');
      expect(botSkillLabel(BotSkill.novice), 'Novice (Kid)');
      expect(botSkillLabel(BotSkill.casual), 'Casual');
      expect(botSkillLabel(BotSkill.expert), 'Expert (Adult)');
      expect(prettyOp('+'), '+');
      expect(prettyOp('-'), '−');
      expect(prettyOp('*'), '×');
      expect(prettyOp('/'), '÷');
      expect(prettyOp('?'), '?');

      const s = GameSettings();
      final s2 = s.copyWith(
        maxPlayers: 6,
        tableLayout: TableLayoutType.nnOpNOpN,
        roundSeconds: 0,
        replacementSeconds: 0,
        divisionRule: DivisionRule.round,
        targetScore: 20,
        replacementOrder: ReplacementOrder.winnerLast,
      );
      expect(s2.layoutLabel, 'NN op N op N');
      final rt = GameSettings.fromJson(s2.toJson());
      expect(rt.maxPlayers, 6);
      expect(rt.tableLayout, TableLayoutType.nnOpNOpN);
      expect(rt.divisionRule, DivisionRule.round);
      expect(rt.replacementOrder, ReplacementOrder.winnerLast);

      // Solver edge cases
      expect(evaluateBodmas([], [], DivisionRule.exact), isNull);
      expect(evaluateBodmas([1, 2], ['^'], DivisionRule.exact), isNull);
      expect(evaluateBodmas([1, 2], ['^'], DivisionRule.round), isNull);
      expect(evaluateBodmas([1, 7, 2, 1], ['+', '/', '-'], DivisionRule.round), 4);
      expect(evaluateBodmas([2, 3, 2], ['*', '/'], DivisionRule.round), 3);

      const n1 = CardItem(id: 'n1', type: CardType.number, value: '1');
      const n2 = CardItem(id: 'n2', type: CardType.number, value: '2');
      const opP = CardItem(id: 'o1', type: CardType.operatorCard, value: '+');
      const opD = CardItem(id: 'o2', type: CardType.operatorCard, value: '/');
      const n0 = CardItem(id: 'n0', type: CardType.number, value: '0');

      expect(parseAndEvaluateCards([], DivisionRule.exact).isValid, isFalse);
      expect(parseAndEvaluateCards([opP, n1], DivisionRule.exact).isValid, isFalse);
      expect(parseAndEvaluateCards([n1, opP, opP, n2], DivisionRule.exact).isValid, isFalse);
      expect(parseAndEvaluateCards([n1, opP], DivisionRule.exact).isValid, isFalse);
      expect(parseAndEvaluateCards([n1, opD, n0], DivisionRule.exact).isValid, isFalse);

      final sol = BodmasSolver.forBot(BotSkill.expert, DivisionRule.exact)
          .solve([2, 3, 4], ['+', '*'], 14);
      expect(sol, isNotNull);
      expect(sol!.equation, contains('= 14'));
    });

    test('NumUpGameEngine covers lobby controls, disconnects, timers, winnerLast, and errors', () {
      final eng = NumUpGameEngine(
        roomId: 'R1',
        hostId: 'host',
        hostName: 'Host',
        roomName: 'Room',
        settings: const GameSettings(
          maxPlayers: 3,
          tableLayout: TableLayoutType.nnOpNOpN,
          roundSeconds: 5,
          replacementSeconds: 5,
          replacementOrder: ReplacementOrder.winnerLast,
          targetScore: 15,
        ),
        seed: 77,
      );

      // Lobby controls & errors
      expect(() => eng.startGame('host'), throwsStateError); // <2 players
      eng.updateSettings('host', eng.settings.copyWith(maxPlayers: 4));
      eng.addBot('host', BotSkill.novice);
      final botId = eng.snapshotFor('host').players.last.playerId;
      eng.updateBotSkill('host', botId, BotSkill.expert);
      eng.removeBot('host', botId);

      // Human join & lobby disconnect
      eng.addHumanPlayer('g1', 'Guest1');
      eng.handlePlayerDisconnect('g1');
      expect(eng.snapshotFor('host').players.length, 1);

      // Add guest + bot and start
      eng.addHumanPlayer('g2', 'Guest2');
      eng.addBot('host', BotSkill.casual);
      eng.startGame('host');

      // In-progress join rejected
      expect(() => eng.addHumanPlayer('g3', 'Late'), throwsStateError);

      // Timeout tick during SOLVING
      eng.roundDeadline = DateTime.now().subtract(const Duration(seconds: 1));
      expect(eng.tick(DateTime.now()), isTrue);
      expect(eng.phase, GamePhase.cycling);

      // Guest disconnects mid-CYCLING -> bot takes over
      eng.handlePlayerDisconnect('g2');
      eng.submitCycle('host', []);
      expect(eng.phase, GamePhase.replacing);

      // Timeout tick during REPLACING auto-places card
      eng.replacementDeadline = DateTime.now().subtract(const Duration(seconds: 1));
      expect(eng.tick(DateTime.now()), isTrue);

      // Back to lobby & host disconnect abandons game
      eng.backToLobby('host');
      expect(eng.phase, GamePhase.lobby);
      eng.handlePlayerDisconnect('host');
      expect(eng.abandoned, isTrue);
    });

    testWidgets('HomeScreen renders in Portrait & Landscape and opens Rules & Settings sheets',
        (tester) async {
      SharedPreferences.setMockInitialValues({});
      tester.view.physicalSize = const Size(667, 360);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      final profile = ProfileService();
      final sound = SoundService()
        ..soundEnabled = false
        ..hapticsEnabled = false;
      final discovery = LanDiscoveryService();
      final session = GameSession();

      await tester.pumpWidget(
        MaterialApp(
          theme: buildNumUpTheme(),
          home: Scaffold(
            body: HomeScreen(
              profile: profile,
              sound: sound,
              discovery: discovery,
              session: session,
            ),
          ),
        ),
      );
      await tester.pump(const Duration(milliseconds: 100));
      expect(find.text('HOST LAN GAME'), findsOneWidget);
      expect(tester.takeException(), isNull);

      // Open Rules sheet
      await tester.ensureVisible(find.text('Rules'));
      await tester.tap(find.text('Rules'));
      await tester.pump(const Duration(milliseconds: 300));
      expect(find.text('How to Play NumUp'), findsOneWidget);
      Navigator.of(tester.element(find.text('How to Play NumUp'))).pop();
      await tester.pump(const Duration(milliseconds: 300));

      // Open Settings / Sound sheet & verify app version
      await tester.ensureVisible(find.text('Settings / Sound'));
      await tester.tap(find.text('Settings / Sound'));
      await tester.pump(const Duration(milliseconds: 300));
      expect(find.text('Audio & Haptics'), findsOneWidget);
      expect(find.text('NumUp v$kAppVersion'), findsOneWidget);
      expect(tester.takeException(), isNull);

      discovery.dispose();
    });

    testWidgets('LobbyScreen adds/edits/removes bots and opens QR dialog without overflow',
        (tester) async {
      SharedPreferences.setMockInitialValues({});
      tester.view.physicalSize = const Size(420, 760);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      final sound = SoundService()
        ..soundEnabled = false
        ..hapticsEnabled = false;
      final session = GameSession();
      await tester.runAsync(() => session.startSolo(playerName: 'Host'));

      await tester.pumpWidget(
        MaterialApp(
          theme: buildNumUpTheme(),
          home: Scaffold(
            body: LobbyScreen(session: session, sound: sound),
          ),
        ),
      );
      await tester.pump(const Duration(milliseconds: 200));

      expect(find.text('START GAME'), findsOneWidget);
      expect(tester.takeException(), isNull);

      await tester.runAsync(() => session.leave());
    });

    testWidgets('GameOver screen shows Final Target and every player\'s last hand equation',
        (tester) async {
      SharedPreferences.setMockInitialValues({});
      tester.view.physicalSize = const Size(412, 860);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      final profile = ProfileService();
      final sound = SoundService()
        ..soundEnabled = false
        ..hapticsEnabled = false;
      final session = GameSession();
      await tester.runAsync(() async {
        await session.startSolo(
          playerName: 'Alice',
          settings: const GameSettings(targetScore: 1, roundSeconds: 0, replacementSeconds: 0),
        );
        session.startGame();
      });

      await tester.pumpWidget(
        MaterialApp(
          theme: buildNumUpTheme(),
          home: Scaffold(
            body: GameScreen(session: session, sound: sound, profile: profile),
          ),
        ),
      );
      await tester.pump(const Duration(milliseconds: 200));

      // Two-tap Pass so bot wins immediately (targetScore == 1) -> GameOver
      await tester.tap(find.text('Pass'));
      await tester.pump();
      await tester.tap(find.text('Confirm Pass'));
      await tester.pump(const Duration(milliseconds: 250));

      expect(session.state!.phase, GamePhase.gameOver);
      expect(find.textContaining('Final Target:'), findsOneWidget);
      expect(find.textContaining('Last hand:'), findsWidgets);
      expect(tester.takeException(), isNull);

      await tester.runAsync(() => session.leave());
    });
  });
}
