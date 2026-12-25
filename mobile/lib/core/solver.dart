/// Pure Dart strict BODMAS / PEMDAS evaluator and AI bot solver for NumUp.

import 'models.dart';

class ParsedEquation {
  final int? value;
  final String? equation;
  final String? error;

  const ParsedEquation({this.value, this.equation, this.error});

  bool get isValid => error == null && value != null;
}

class SolverSolution {
  final int value;
  final int distance;
  final List<int> operands;
  final List<String> ops;
  final List<int> numCardsUsed;
  final List<String> opCardsUsed;

  const SolverSolution({
    required this.value,
    required this.distance,
    required this.operands,
    required this.ops,
    required this.numCardsUsed,
    required this.opCardsUsed,
  });

  bool get exact => distance == 0;
  int get totalCardsUsed => numCardsUsed.length + opCardsUsed.length;

  String get equation {
    final buf = StringBuffer(operands.first.toString());
    for (var i = 0; i < ops.length; i++) {
      buf.write(' ${prettyOp(ops[i])} ${operands[i + 1]}');
    }
    buf.write(' = $value');
    return buf.toString();
  }
}

/// Evaluate operands & ops strictly following BODMAS / PEMDAS.
int? evaluateBodmas(
  List<int> operands,
  List<String> ops,
  DivisionRule divisionRule,
) {
  if (operands.isEmpty || ops.length != operands.length - 1) return null;

  if (divisionRule == DivisionRule.exact) {
    final terms = <int>[operands[0]];
    final addOps = <String>[];
    for (var i = 0; i < ops.length; i++) {
      final op = ops[i];
      final rhs = operands[i + 1];
      if (op == '*') {
        terms[terms.length - 1] *= rhs;
      } else if (op == '/') {
        if (rhs == 0 || terms.last % rhs != 0) return null;
        terms[terms.length - 1] = terms.last ~/ rhs;
      } else if (op == '+' || op == '-') {
        addOps.add(op);
        terms.add(rhs);
      } else {
        return null;
      }
    }
    var result = terms[0];
    for (var i = 0; i < addOps.length; i++) {
      result = addOps[i] == '+' ? result + terms[i + 1] : result - terms[i + 1];
    }
    return result;
  }

  // Exact rational-like double evaluation for DivisionRule.round
  final terms = <double>[operands[0].toDouble()];
  final addOps = <String>[];
  for (var i = 0; i < ops.length; i++) {
    final op = ops[i];
    final rhs = operands[i + 1];
    if (op == '*') {
      terms[terms.length - 1] *= rhs;
    } else if (op == '/') {
      if (rhs == 0) return null;
      terms[terms.length - 1] /= rhs;
    } else if (op == '+' || op == '-') {
      addOps.add(op);
      terms.add(rhs.toDouble());
    } else {
      return null;
    }
  }
  var result = terms[0];
  for (var i = 0; i < addOps.length; i++) {
    result = addOps[i] == '+' ? result + terms[i + 1] : result - terms[i + 1];
  }
  return result.round();
}

/// Parse an ordered list of staged Number & Operator cards into a BODMAS result.
ParsedEquation parseAndEvaluateCards(
  List<CardItem> cards,
  DivisionRule divisionRule,
) {
  if (cards.isEmpty) {
    return const ParsedEquation(error: 'Add cards to build an equation');
  }
  if (cards.first.type != CardType.number || cards.last.type != CardType.number) {
    return const ParsedEquation(error: 'Start & end with a Number');
  }

  final operands = <int>[];
  final ops = <String>[];
  final digits = <int>[];

  for (final c in cards) {
    if (c.type == CardType.number) {
      digits.add(c.digit);
    } else {
      if (digits.isEmpty) {
        return const ParsedEquation(error: 'No adjacent Operators');
      }
      if (digits.length > 1 && digits.first == 0) {
        return const ParsedEquation(error: 'No leading 0 (e.g. 05)');
      }
      var val = 0;
      for (final d in digits) {
        val = val * 10 + d;
      }
      operands.add(val);
      digits.clear();
      ops.add(c.value);
    }
  }

  if (digits.isNotEmpty) {
    if (digits.length > 1 && digits.first == 0) {
      return const ParsedEquation(error: 'No leading 0 (e.g. 05)');
    }
    var val = 0;
    for (final d in digits) {
      val = val * 10 + d;
    }
    operands.add(val);
  }

  if (ops.isEmpty) {
    return ParsedEquation(
      value: operands.first,
      error: 'Add at least 1 Operator',
    );
  }

  final res = evaluateBodmas(operands, ops, divisionRule);
  if (res == null) {
    return ParsedEquation(
      error: divisionRule == DivisionRule.exact
          ? 'Division must be exact (no ÷0)'
          : 'Cannot divide by 0',
    );
  }

  final buf = StringBuffer(operands.first.toString());
  for (var i = 0; i < ops.length; i++) {
    buf.write(' ${prettyOp(ops[i])} ${operands[i + 1]}');
  }
  buf.write(' = $res');
  return ParsedEquation(value: res, equation: buf.toString());
}

class BodmasSolver {
  final DivisionRule divisionRule;
  final int maxOps;
  final int maxDigitsPerOperand;

  const BodmasSolver({
    this.divisionRule = DivisionRule.exact,
    this.maxOps = 2,
    this.maxDigitsPerOperand = 2,
  });

  factory BodmasSolver.forBot(BotSkill skill, DivisionRule divisionRule) {
    return switch (skill) {
      BotSkill.novice => BodmasSolver(
          divisionRule: divisionRule,
          maxOps: 1,
          maxDigitsPerOperand: 1,
        ),
      BotSkill.casual => BodmasSolver(
          divisionRule: divisionRule,
          maxOps: 1,
          maxDigitsPerOperand: 2,
        ),
      BotSkill.expert => BodmasSolver(
          divisionRule: divisionRule,
          maxOps: 2,
          maxDigitsPerOperand: 2,
        ),
    };
  }

  SolverSolution? solve(
    List<int> numbers,
    List<String> operations,
    int target, {
    bool requireFullHand = false,
  }) {
    if (numbers.length < 2 || operations.isEmpty) return null;

    final digitCounts = <int, int>{};
    for (final d in numbers) {
      digitCounts[d] = (digitCounts[d] ?? 0) + 1;
    }
    final opCounts = <String, int>{};
    for (final op in operations) {
      opCounts[op] = (opCounts[op] ?? 0) + 1;
    }

    final maxKOps = [maxOps, operations.length, numbers.length - 1]
        .reduce((a, b) => a < b ? a : b);

    if (requireFullHand && operations.length > maxKOps) return null;

    final opRange = requireFullHand
        ? <int>[operations.length]
        : [for (var k = 1; k <= maxKOps; k++) k];

    final opsByLen = <int, List<List<String>>>{
      for (final k in opRange) k: _uniqueOpSequences(Map.of(opCounts), k),
    };

    SolverSolution? best;

    bool searchOperands(
      List<int> operands,
      List<int> usedDigits,
      int targetNumOperands,
    ) {
      final remNeeded = targetNumOperands - operands.length;
      if (remNeeded == 0) {
        if (requireFullHand && usedDigits.length != numbers.length) {
          return false;
        }
        final opSeqs = opsByLen[targetNumOperands - 1]!;
        for (final opSeq in opSeqs) {
          final val = evaluateBodmas(operands, opSeq, divisionRule);
          if (val == null) continue;
          final dist = (val - target).abs();
          final cardsUsed = usedDigits.length + opSeq.length;
          if (best == null ||
              dist < best!.distance ||
              (dist == best!.distance && cardsUsed > best!.totalCardsUsed)) {
            best = SolverSolution(
              value: val,
              distance: dist,
              operands: List.of(operands),
              ops: List.of(opSeq),
              numCardsUsed: List.of(usedDigits),
              opCardsUsed: List.of(opSeq),
            );
            if (dist == 0) return true;
          }
        }
        return false;
      }

      var totalRem = 0;
      for (final c in digitCounts.values) {
        totalRem += c;
      }
      final maxLenHere = maxDigitsPerOperand < (totalRem - (remNeeded - 1))
          ? maxDigitsPerOperand
          : (totalRem - (remNeeded - 1));
      if (maxLenHere < 1) return false;
      if (requireFullHand && remNeeded * maxDigitsPerOperand < totalRem) {
        return false;
      }

      final candidates = _uniqueNumbersFromCounts(digitCounts, maxLenHere);
      for (final (numVal, dList) in candidates) {
        for (final d in dList) {
          digitCounts[d] = digitCounts[d]! - 1;
        }
        operands.add(numVal);
        usedDigits.addAll(dList);

        final foundExact = searchOperands(operands, usedDigits, targetNumOperands);

        usedDigits.removeRange(usedDigits.length - dList.length, usedDigits.length);
        operands.removeLast();
        for (final d in dList) {
          digitCounts[d] = digitCounts[d]! + 1;
        }
        if (foundExact) return true;
      }
      return false;
    }

    for (final kOps in opRange) {
      if (opsByLen[kOps]!.isEmpty) continue;
      if (searchOperands(<int>[], <int>[], kOps + 1)) {
        return best;
      }
    }
    return best;
  }

  static List<List<String>> _uniqueOpSequences(
    Map<String, int> opCounts,
    int length,
  ) {
    final results = <List<String>>[];
    final keys = opCounts.keys.toList()..sort();

    void backtrack(List<String> path) {
      if (path.length == length) {
        results.add(List.of(path));
        return;
      }
      for (final op in keys) {
        if ((opCounts[op] ?? 0) > 0) {
          opCounts[op] = opCounts[op]! - 1;
          path.add(op);
          backtrack(path);
          path.removeLast();
          opCounts[op] = opCounts[op]! + 1;
        }
      }
    }

    backtrack(<String>[]);
    return results;
  }

  static List<(int, List<int>)> _uniqueNumbersFromCounts(
    Map<int, int> digitCounts,
    int maxDigits,
  ) {
    final results = <(int, List<int>)>[];
    final digits = digitCounts.entries
        .where((e) => e.value > 0)
        .map((e) => e.key)
        .toList()
      ..sort();

    void backtrack(int val, List<int> used) {
      if (used.isNotEmpty) {
        results.add((val, List.of(used)));
      }
      if (used.length == maxDigits) return;
      for (final d in digits) {
        if ((digitCounts[d] ?? 0) > 0) {
          if (used.length == 1 && used.first == 0) continue;
          digitCounts[d] = digitCounts[d]! - 1;
          used.add(d);
          backtrack(val * 10 + d, used);
          used.removeLast();
          digitCounts[d] = digitCounts[d]! + 1;
        }
      }
    }

    backtrack(0, <int>[]);
    return results;
  }
}
