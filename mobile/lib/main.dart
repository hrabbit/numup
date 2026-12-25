/// NumUp — Flutter Mobile & macOS Application Entry Point.

import 'package:flutter/material.dart';

import 'core/models.dart';
import 'net/game_session.dart';
import 'net/lan_discovery.dart';
import 'screens/game_screen.dart';
import 'screens/home_screen.dart';
import 'screens/lobby_screen.dart';
import 'services/profile_service.dart';
import 'services/sound_service.dart';
import 'theme/numup_theme.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const NumUpApp());
}

class NumUpApp extends StatefulWidget {
  const NumUpApp({super.key});

  @override
  State<NumUpApp> createState() => _NumUpAppState();
}

class _NumUpAppState extends State<NumUpApp> {
  final _profile = ProfileService();
  final _sound = SoundService();
  final _discovery = LanDiscoveryService();
  final _session = GameSession();
  int _lastAlertSeq = 0;

  @override
  void initState() {
    super.initState();
    _profile.load().then((_) {
      _sound.soundEnabled = _profile.soundEnabled;
      _sound.hapticsEnabled = _profile.hapticsEnabled;
    });
  }

  @override
  void dispose() {
    _session.leave();
    _discovery.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'NumUp',
      debugShowCheckedModeBanner: false,
      theme: buildNumUpTheme(),
      home: Scaffold(
        body: ListenableBuilder(
          listenable: _session,
          builder: (context, _) {
            final err = _session.lastError;
            if (err != null) {
              WidgetsBinding.instance.addPostFrameCallback((_) {
                if (context.mounted) {
                  ScaffoldMessenger.of(context).showSnackBar(
                    SnackBar(content: Text(err)),
                  );
                  _session.clearError();
                }
              });
            }

            final snap = _session.state;
            if (snap != null &&
                snap.alertMessage != null &&
                snap.alertSeq > _lastAlertSeq) {
              _lastAlertSeq = snap.alertSeq;
              final msg = snap.alertMessage!;
              WidgetsBinding.instance.addPostFrameCallback((_) {
                if (context.mounted) {
                  ScaffoldMessenger.of(context).showSnackBar(
                    SnackBar(
                      backgroundColor: NumUpColors.amberDark,
                      content: Text(
                        '⚠️ $msg',
                        style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w700),
                      ),
                    ),
                  );
                }
              });
            }
            if (snap == null || snap.abandoned) {
              return HomeScreen(
                profile: _profile,
                sound: _sound,
                discovery: _discovery,
                session: _session,
              );
            }
            if (snap.phase == GamePhase.lobby) {
              return LobbyScreen(session: _session, sound: _sound);
            }
            return GameScreen(
              session: _session,
              sound: _sound,
              profile: _profile,
            );
          },
        ),
      ),
    );
  }
}
