#!/usr/bin/env python3
"""BODMAS/PEMDAS arithmetic solver for NumUp.

Supports:
- Strict BODMAS/PEMDAS evaluation (no eval() overhead)
- Compound multi-digit numbers formed from 0-9 digit cards (no leading zeros)
- Minimum 1 operation card per valid equation
- Negative numbers allowed
- Configurable division rules: 'exact', 'round', 'floor'
- Strict adherence to the player's actual hand multiset (numbers + operations)
"""

import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True)
class Solution:
    """A valid equation constructed from a player's hand."""
    value: int
    distance: int
    exact: bool
    operands: tuple[int, ...]
    ops: tuple[str, ...]
    num_cards_used: tuple[int, ...]
    op_cards_used: tuple[str, ...]

    @property
    def total_cards_used(self) -> int:
        return len(self.num_cards_used) + len(self.op_cards_used)

    @property
    def equation(self) -> str:
        parts = [str(self.operands[0])]
        for op, val in zip(self.ops, self.operands[1:], strict=True):
            parts.append(op)
            parts.append(str(val))
        return f"{' '.join(parts)} = {self.value}"


def evaluate_bodmas(
    operands: Sequence[int],
    ops: Sequence[str],
    division_rule: str = "exact",
) -> int | None:
    """Evaluate operands and ops using strict BODMAS/PEMDAS.

    Args:
        operands: Sequence of integers (len >= 2).
        ops: Sequence of operator strings in {'+', '-', '*', '/'} (len == len(operands) - 1).
        division_rule:
            - 'exact': Every '/' step must divide evenly (no remainder, no /0).
            - 'round': Exact rational BODMAS, rounded to nearest integer (no /0).
            - 'floor': Exact rational BODMAS, floored to integer (no /0).

    Returns:
        Integer result, or None if invalid (e.g., division by zero or non-exact division in 'exact' mode).
    """
    if not operands or len(ops) != len(operands) - 1:
        return None

    if division_rule == "exact":
        # Fast pure-integer path: Pass 1 collapses '*' and '/' left-to-right.
        terms: list[int] = [operands[0]]
        add_ops: list[str] = []
        for op, rhs in zip(ops, operands[1:], strict=True):
            if op == "*":
                terms[-1] *= rhs
            elif op == "/":
                if rhs == 0 or terms[-1] % rhs != 0:
                    return None
                terms[-1] //= rhs
            else:
                add_ops.append(op)
                terms.append(rhs)

        # Pass 2 collapses '+' and '-' left-to-right.
        result = terms[0]
        for op, rhs in zip(add_ops, terms[1:], strict=True):
            if op == "+":
                result += rhs
            elif op == "-":
                result -= rhs
            else:
                return None
        return result

    # Rational path for 'round' and 'floor' (exact BODMAS without float drift).
    r_terms: list[Fraction] = [Fraction(operands[0])]
    r_add_ops: list[str] = []
    for op, rhs in zip(ops, operands[1:], strict=True):
        if op == "*":
            r_terms[-1] *= rhs
        elif op == "/":
            if rhs == 0:
                return None
            r_terms[-1] /= rhs
        else:
            r_add_ops.append(op)
            r_terms.append(Fraction(rhs))

    r_res = r_terms[0]
    for op, rhs in zip(r_add_ops, r_terms[1:], strict=True):
        if op == "+":
            r_res += rhs
        elif op == "-":
            r_res -= rhs
        else:
            return None

    if division_rule == "round":
        return int(round(r_res))
    if division_rule == "floor":
        return math.floor(r_res)
    raise ValueError(f"Unknown division_rule: {division_rule}")


def _unique_op_sequences(op_counts: dict[str, int], length: int) -> list[tuple[str, ...]]:
    """Generate all unique operator tuples of a given length from a multiset."""
    results: list[tuple[str, ...]] = []
    available = sorted(op_counts.keys())

    def backtrack(path: list[str]):
        if len(path) == length:
            results.append(tuple(path))
            return
        for op in available:
            if op_counts[op] > 0:
                op_counts[op] -= 1
                path.append(op)
                backtrack(path)
                path.pop()
                op_counts[op] += 1

    backtrack([])
    return results


def _unique_numbers_from_counts(
    digit_counts: dict[int, int],
    max_digits: int,
) -> list[tuple[int, tuple[int, ...]]]:
    """Generate unique (value, digits_used) pairs up to max_digits from digit_counts."""
    results: list[tuple[int, tuple[int, ...]]] = []
    digits = sorted(d for d, c in digit_counts.items() if c > 0)

    def backtrack(val: int, used: list[int]):
        if used:
            results.append((val, tuple(used)))
        if len(used) == max_digits:
            return
        for d in digits:
            if digit_counts[d] > 0:
                # Disallow leading zero for multi-digit numbers (e.g. 05)
                if len(used) == 1 and used[0] == 0:
                    continue
                digit_counts[d] -= 1
                used.append(d)
                backtrack(val * 10 + d, used)
                used.pop()
                digit_counts[d] += 1

    backtrack(0, [])
    return results


class BODMASSolver:
    """Finds the closest (or exact) valid equation from a player's hand."""

    def __init__(
        self,
        division_rule: str = "exact",
        max_ops: int = 2,
        max_digits_per_operand: int = 2,
        stop_on_exact: bool = True,
    ):
        self.division_rule = division_rule
        self.max_ops = max_ops
        self.max_digits_per_operand = max_digits_per_operand
        self.stop_on_exact = stop_on_exact

    def solve(
        self,
        numbers: Sequence[int],
        operations: Sequence[str],
        target: int,
        require_full_hand: bool = False,
    ) -> Solution | None:
        """Find the best equation using at least 1 operation card from the hand.

        Args:
            numbers: Digit cards (0-9) in the player's hand.
            operations: Operation cards ('+', '-', '*', '/') in the player's hand.
            target: Integer target value from the table.
            require_full_hand: If True, only consider equations that use every card
                in both numbers and operations.

        Returns:
            Best Solution (minimum distance to target), or None if no valid equation exists.
        """
        if len(numbers) < 2 or len(operations) < 1:
            return None

        digit_counts = Counter(numbers)
        op_counts = Counter(operations)
        max_k_ops = min(self.max_ops, len(operations), len(numbers) - 1)
        if require_full_hand:
            if len(operations) > max_k_ops:
                return None
            op_range = [len(operations)]
        else:
            op_range = list(range(1, max_k_ops + 1))

        best: Solution | None = None

        # Precompute unique operator sequences for each op count in op_range
        ops_by_len: dict[int, list[tuple[str, ...]]] = {
            k: _unique_op_sequences(dict(op_counts), k)
            for k in op_range
        }

        def search_operands(
            operands: list[int],
            used_digits: list[int],
            target_num_operands: int,
        ) -> bool:
            """Recursively pick ordered operands from remaining digit_counts.
            Returns True if early-exit exact match was found.
            """
            nonlocal best
            remaining_needed = target_num_operands - len(operands)
            if remaining_needed == 0:
                if require_full_hand and len(used_digits) != len(numbers):
                    return False
                op_seqs = ops_by_len[target_num_operands - 1]
                for op_seq in op_seqs:
                    val = evaluate_bodmas(operands, op_seq, self.division_rule)
                    if val is None:
                        continue
                    dist = abs(val - target)
                    if best is None or dist < best.distance or (
                        dist == best.distance
                        and (len(used_digits) + len(op_seq)) > best.total_cards_used
                    ):
                        best = Solution(
                            value=val,
                            distance=dist,
                            exact=(dist == 0),
                            operands=tuple(operands),
                            ops=op_seq,
                            num_cards_used=tuple(used_digits),
                            op_cards_used=op_seq,
                        )
                        if dist == 0 and self.stop_on_exact:
                            return True
                return False

            # Remaining digit cards available
            total_rem = sum(digit_counts.values())
            max_len_here = min(
                self.max_digits_per_operand,
                total_rem - (remaining_needed - 1),
            )
            if max_len_here < 1:  # pragma: no cover
                return False

            # Prune impossible branches when requiring all digits to be consumed
            if require_full_hand and remaining_needed * self.max_digits_per_operand < total_rem:
                return False

            candidates = _unique_numbers_from_counts(digit_counts, max_len_here)
            for num_val, d_tuple in candidates:
                for d in d_tuple:
                    digit_counts[d] -= 1
                operands.append(num_val)
                used_digits.extend(d_tuple)

                if search_operands(operands, used_digits, target_num_operands):
                    # Restore counts cleanly before returning
                    for _ in d_tuple:
                        used_digits.pop()
                    operands.pop()
                    for d in d_tuple:
                        digit_counts[d] += 1
                    return True

                for _ in d_tuple:
                    used_digits.pop()
                operands.pop()
                for d in d_tuple:
                    digit_counts[d] += 1

            return False

        # Search 1-op expressions first, then 2-op, etc. (faster exact hits!)
        for k_ops in op_range:
            if not ops_by_len[k_ops]:  # pragma: no cover
                continue
            if search_operands([], [], k_ops + 1):
                return best

        return best
