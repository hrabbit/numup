/// Crisp 2:3 vertical NumUp playing card widget with watermark, 6/9 underlines,
/// operator color coding, DISCARD stamp, and 3D Y-axis flip reveal animation.

import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../core/models.dart';
import '../theme/numup_theme.dart';

class PlayingCardWidget extends StatelessWidget {
  final CardItem card;
  final double width;
  final int stackDepth;
  final bool selectedDiscard;
  final bool legalDropTarget;
  final bool elevated;
  final VoidCallback? onTap;

  const PlayingCardWidget({
    super.key,
    required this.card,
    this.width = 52,
    this.stackDepth = 1,
    this.selectedDiscard = false,
    this.legalDropTarget = false,
    this.elevated = false,
    this.onTap,
  });

  double get height => width * 1.5; // Exact 2:3 vertical card ratio

  @override
  Widget build(BuildContext context) {
    final isOp = card.type == CardType.operatorCard;
    final (accent, tint) = isOp
        ? NumUpColors.opPalette(card.value)
        : (NumUpColors.cardBorder, NumUpColors.cardBg);
    final inkColor = isOp ? accent : NumUpColors.cardInk;
    final symbol = card.displaySymbol;
    final needsUnderline = !isOp && (symbol == '6' || symbol == '9');

    final borderColor = selectedDiscard
        ? NumUpColors.red
        : (legalDropTarget ? NumUpColors.emerald : accent);
    final borderWidth = (selectedDiscard || legalDropTarget) ? 2.6 : 1.8;

    final cardBox = AnimatedContainer(
      duration: const Duration(milliseconds: 160),
      curve: Curves.easeOutCubic,
      width: width,
      height: height,
      transform: Matrix4.translationValues(0, selectedDiscard ? -6 : 0, 0),
      decoration: BoxDecoration(
        color: tint,
        borderRadius: BorderRadius.circular(width * 0.15),
        border: Border.all(color: borderColor, width: borderWidth),
        boxShadow: [
          BoxShadow(
            color: legalDropTarget
                ? NumUpColors.emerald.withValues(alpha: 0.45)
                : selectedDiscard
                    ? NumUpColors.red.withValues(alpha: 0.45)
                    : Colors.black.withValues(alpha: elevated ? 0.5 : 0.3),
            blurRadius: (elevated || legalDropTarget) ? 12 : 6,
            offset: Offset(0, elevated ? 6 : 3),
          ),
        ],
      ),
      child: Stack(
        clipBehavior: Clip.none,
        children: [
          // Subtle NumUp watermark
          Positioned.fill(
            child: Padding(
              padding: EdgeInsets.all(width * 0.14),
              child: Image.asset(
                'assets/images/numup_watermark.png',
                fit: BoxFit.contain,
                errorBuilder: (_, __, ___) => const SizedBox.shrink(),
              ),
            ),
          ),

          // Top-left corner index
          Positioned(
            top: width * 0.06,
            left: width * 0.09,
            child: Text(
              symbol,
              style: TextStyle(
                color: inkColor,
                fontSize: width * 0.21,
                fontWeight: FontWeight.w800,
                height: 1.0,
                decoration: needsUnderline ? TextDecoration.underline : null,
                decorationColor: inkColor,
              ),
            ),
          ),

          // Bottom-right rotated corner index
          Positioned(
            bottom: width * 0.06,
            right: width * 0.09,
            child: Transform.rotate(
              angle: math.pi,
              child: Text(
                symbol,
                style: TextStyle(
                  color: inkColor,
                  fontSize: width * 0.21,
                  fontWeight: FontWeight.w800,
                  height: 1.0,
                  decoration: needsUnderline ? TextDecoration.underline : null,
                  decorationColor: inkColor,
                ),
              ),
            ),
          ),

          // Large bold center digit / operator
          Center(
            child: Text(
              symbol,
              style: TextStyle(
                color: inkColor,
                fontSize: width * 0.52,
                fontWeight: FontWeight.w900,
                height: 1.0,
                decoration: needsUnderline ? TextDecoration.underline : null,
                decorationColor: inkColor,
                decorationThickness: 2.0,
              ),
            ),
          ),

          // Stack depth badge on buried table slots
          if (stackDepth > 1)
            Positioned(
              top: -6,
              right: -6,
              child: Container(
                padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 1),
                decoration: BoxDecoration(
                  color: NumUpColors.skyDark,
                  borderRadius: BorderRadius.circular(999),
                ),
                child: Text(
                  '×$stackDepth',
                  style: const TextStyle(
                    color: Colors.white,
                    fontSize: 10,
                    fontWeight: FontWeight.w800,
                  ),
                ),
              ),
            ),

          // Red diagonal DISCARD stamp when selected in CYCLING
          if (selectedDiscard)
            Center(
              child: Transform.rotate(
                angle: -0.24,
                child: Container(
                  padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 2),
                  decoration: BoxDecoration(
                    color: Colors.red.shade700.withValues(alpha: 0.92),
                    borderRadius: BorderRadius.circular(4),
                  ),
                  child: Text(
                    'DISCARD',
                    style: TextStyle(
                      color: Colors.white,
                      fontSize: (width * 0.16).clamp(7.0, 11.0),
                      fontWeight: FontWeight.w900,
                      letterSpacing: 0.6,
                    ),
                  ),
                ),
              ),
            ),
        ],
      ),
    );

    if (onTap != null) {
      return GestureDetector(onTap: onTap, child: cardBox);
    }
    return cardBox;
  }
}

/// 3D Y-axis flip reveal animation for drawn replacement cards.
class FlipRevealCard extends StatefulWidget {
  final CardItem card;
  final double width;

  const FlipRevealCard({super.key, required this.card, this.width = 56});

  @override
  State<FlipRevealCard> createState() => _FlipRevealCardState();
}

class _FlipRevealCardState extends State<FlipRevealCard>
    with SingleTickerProviderStateMixin {
  late final AnimationController _ctrl;

  @override
  void initState() {
    super.initState();
    _ctrl = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 360),
    )..forward();
  }

  @override
  void dispose() {
    _ctrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: _ctrl,
      builder: (_, child) {
        final angle = (1.0 - Curves.easeOutBack.transform(_ctrl.value)) * (math.pi / 2);
        return Transform(
          alignment: Alignment.center,
          transform: Matrix4.identity()
            ..setEntry(3, 2, 0.002)
            ..rotateY(angle),
          child: child,
        );
      },
      child: PlayingCardWidget(
        card: widget.card,
        width: widget.width,
        elevated: true,
      ),
    );
  }
}
