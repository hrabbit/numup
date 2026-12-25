/// Sound effects & haptic feedback service using synthesized GPLv3 WAV assets.

import 'package:audioplayers/audioplayers.dart';
import 'package:flutter/services.dart';

class SoundService {
  bool soundEnabled = true;
  bool hapticsEnabled = true;

  Future<void> _play(String file) async {
    if (!soundEnabled) return;
    try {
      final player = AudioPlayer();
      await player.setReleaseMode(ReleaseMode.release);
      await player.play(AssetSource('sounds/$file'));
    } catch (_) {
      // Ignore audio errors in headless tests or muted devices
    }
  }

  void cardSlide() {
    _play('card_slide.wav');
    if (hapticsEnabled) HapticFeedback.selectionClick();
  }

  void cardSnap() {
    _play('card_snap.wav');
    if (hapticsEnabled) HapticFeedback.lightImpact();
  }

  void tick() {
    _play('tick.wav');
  }

  void exactChime() {
    _play('exact_chime.wav');
    if (hapticsEnabled) HapticFeedback.mediumImpact();
  }

  void allInFanfare() {
    _play('all_in_fanfare.wav');
    if (hapticsEnabled) HapticFeedback.heavyImpact();
  }

  void timeoutBuzz() {
    _play('timeout_buzz.wav');
    if (hapticsEnabled) HapticFeedback.vibrate();
  }
}
