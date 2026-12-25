/// NumUp visual theme matching the official logo & mobile UI mockups.

import 'package:flutter/material.dart';

class NumUpColors {
  static const bgDeep = Color(0xFF0F172A);
  static const bgTop = Color(0xFF172554);
  static const surface = Color(0xFF1E293B);
  static const surfaceAlt = Color(0xFF263348);
  static const border = Color(0xFF334155);
  static const text = Color(0xFFF8FAFC);
  static const muted = Color(0xFF94A3B8);

  static const sky = Color(0xFF38BDF8);
  static const skyDark = Color(0xFF0284C7);
  static const emerald = Color(0xFF34D399);
  static const emeraldDark = Color(0xFF059669);
  static const amber = Color(0xFFFBBF24);
  static const amberDark = Color(0xFFD97706);
  static const violet = Color(0xFFA78BFA);
  static const violetDark = Color(0xFF7C3AED);
  static const red = Color(0xFFF87171);

  static const cardBg = Color(0xFFFFFFFF);
  static const cardBorder = Color(0xFF1E293B);
  static const cardInk = Color(0xFF0F172A);

  static (Color accent, Color tint) opPalette(String op) {
    return switch (op) {
      '+' => (skyDark, const Color(0xFFE0F2FE)),
      '-' => (emeraldDark, const Color(0xFFD1FAE5)),
      '*' => (amberDark, const Color(0xFFFEF3C7)),
      '/' => (violetDark, const Color(0xFFEDE9FE)),
      _ => (skyDark, const Color(0xFFE0F2FE)),
    };
  }
}

BoxDecoration numUpTableBackground() => const BoxDecoration(
      gradient: RadialGradient(
        center: Alignment.topCenter,
        radius: 1.2,
        colors: [NumUpColors.bgTop, NumUpColors.bgDeep],
      ),
    );

ThemeData buildNumUpTheme() {
  return ThemeData(
    useMaterial3: true,
    brightness: Brightness.dark,
    scaffoldBackgroundColor: NumUpColors.bgDeep,
    colorScheme: const ColorScheme.dark(
      primary: NumUpColors.sky,
      secondary: NumUpColors.emerald,
      surface: NumUpColors.surface,
      error: NumUpColors.red,
    ),
    cardTheme: CardThemeData(
      color: NumUpColors.surface,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(14),
        side: const BorderSide(color: NumUpColors.border),
      ),
      elevation: 0,
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: NumUpColors.bgDeep,
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(10),
        borderSide: const BorderSide(color: NumUpColors.border),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(10),
        borderSide: const BorderSide(color: NumUpColors.border),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(10),
        borderSide: const BorderSide(color: NumUpColors.sky, width: 1.5),
      ),
    ),
  );
}
