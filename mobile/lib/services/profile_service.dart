/// Local player profile & stats persistence via SharedPreferences (no login needed).

import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

class ProfileService extends ChangeNotifier {
  static const _kName = 'numup_player_name';
  static const _kPlayed = 'numup_games_played';
  static const _kWon = 'numup_games_won';
  static const _kSound = 'numup_sound_enabled';
  static const _kHaptics = 'numup_haptics_enabled';

  String playerName = 'Player';
  int gamesPlayed = 0;
  int gamesWon = 0;
  bool soundEnabled = true;
  bool hapticsEnabled = true;

  Future<void> load() async {
    final prefs = await SharedPreferences.getInstance();
    playerName = prefs.getString(_kName) ?? 'Player';
    gamesPlayed = prefs.getInt(_kPlayed) ?? 0;
    gamesWon = prefs.getInt(_kWon) ?? 0;
    soundEnabled = prefs.getBool(_kSound) ?? true;
    hapticsEnabled = prefs.getBool(_kHaptics) ?? true;
    notifyListeners();
  }

  Future<void> setPlayerName(String name) async {
    final trimmed = name.trim();
    if (trimmed.isEmpty) return;
    playerName = trimmed.length > 20 ? trimmed.substring(0, 20) : trimmed;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_kName, playerName);
    notifyListeners();
  }

  Future<void> setSound(bool enabled) async {
    soundEnabled = enabled;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setBool(_kSound, enabled);
    notifyListeners();
  }

  Future<void> setHaptics(bool enabled) async {
    hapticsEnabled = enabled;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setBool(_kHaptics, enabled);
    notifyListeners();
  }

  Future<void> recordGame({required bool won}) async {
    gamesPlayed++;
    if (won) gamesWon++;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setInt(_kPlayed, gamesPlayed);
    await prefs.setInt(_kWon, gamesWon);
    notifyListeners();
  }
}
