#!/usr/bin/env python3
"""Unit tests for NumUp BODMAS solver and 2-6 player game engine."""

import unittest
from collections import Counter

from simulation.engine import GameConfig, GameEngine, Table
from simulation.solver import BODMASSolver, evaluate_bodmas


class TestEvaluateBODMAS(unittest.TestCase):
    def test_order_of_operations(self):
        # 2 + 3 * 4 = 14 (not 20)
        self.assertEqual(evaluate_bodmas([2, 3, 4], ["+", "*"], "exact"), 14)
        # 10 - 6 / 2 = 7 (not 2)
        self.assertEqual(evaluate_bodmas([10, 6, 2], ["-", "/"], "exact"), 7)
        # 8 / 2 * 3 = 12 (left-to-right for equal precedence)
        self.assertEqual(evaluate_bodmas([8, 2, 3], ["/", "*"], "exact"), 12)

    def test_negatives_allowed(self):
        self.assertEqual(evaluate_bodmas([2, 9], ["-"], "exact"), -7)
        self.assertEqual(evaluate_bodmas([2, 3, 4], ["-", "*"], "exact"), -10)
        self.assertEqual(evaluate_bodmas([-6, 2], ["/"], "exact"), -3)

    def test_division_rules(self):
        # Non-exact division: 7 / 2 = 3.5
        self.assertIsNone(evaluate_bodmas([7, 2], ["/"], "exact"))
        self.assertEqual(evaluate_bodmas([7, 2], ["/"], "floor"), 3)
        self.assertEqual(evaluate_bodmas([7, 2], ["/"], "round"), 4)
        # Rational path with +, -, *
        self.assertEqual(evaluate_bodmas([1, 7, 2, 1], ["+", "/", "-"], "round"), 4)
        self.assertEqual(evaluate_bodmas([2, 3, 2], ["*", "/"], "floor"), 3)
        # Division by zero always invalid
        self.assertIsNone(evaluate_bodmas([7, 0], ["/"], "exact"))
        self.assertIsNone(evaluate_bodmas([7, 0], ["/"], "round"))
        self.assertIsNone(evaluate_bodmas([7, 0], ["/"], "floor"))
        # Invalid inputs / unknown operators / unknown rule
        self.assertIsNone(evaluate_bodmas([], [], "exact"))
        self.assertIsNone(evaluate_bodmas([1, 2], ["^"], "exact"))
        self.assertIsNone(evaluate_bodmas([1, 2], ["^"], "round"))
        with self.assertRaises(ValueError):
            evaluate_bodmas([4, 2], ["+"], "unknown")


class TestBODMASSolver(unittest.TestCase):
    def test_requires_at_least_one_operation(self):
        solver = BODMASSolver(division_rule="exact")
        # Even though 4 and 2 can concatenate to 42, no operations -> no solution
        self.assertIsNone(solver.solve([4, 2], [], 42))

    def test_compound_digits_and_op_inventory(self):
        solver = BODMASSolver(division_rule="exact", max_ops=2)
        # Hand has [1, 2, 5] and ['+']; target 26 -> 21 + 5 = 26
        sol = solver.solve([1, 2, 5], ["+"], 26)
        self.assertIsNotNone(sol)
        self.assertTrue(sol.exact)
        self.assertEqual(sol.value, 26)
        self.assertEqual(sol.op_cards_used, ("+",))
        self.assertEqual(Counter(sol.num_cards_used), Counter([1, 2, 5]))

    def test_strict_multiset_adherence(self):
        solver = BODMASSolver(division_rule="exact", max_ops=2)
        nums = [1, 3, 7, 9]
        ops = ["+", "-"]
        sol = solver.solve(nums, ops, -50)
        self.assertIsNotNone(sol)
        # Verify used cards are a subset of hand multiset
        self.assertFalse(Counter(sol.num_cards_used) - Counter(nums))
        self.assertFalse(Counter(sol.op_cards_used) - Counter(ops))
        # Verify at least 1 op used
        self.assertGreaterEqual(len(sol.op_cards_used), 1)
        # Verify equation evaluates to sol.value
        self.assertEqual(
            evaluate_bodmas(sol.operands, sol.ops, "exact"), sol.value
        )

    def test_no_leading_zeros_in_compound_numbers(self):
        solver = BODMASSolver(division_rule="exact", max_ops=1)
        sol = solver.solve([0, 5, 2], ["+"], 7)
        self.assertIsNotNone(sol)
        # Should be 5 + 2 = 7 (not 05 + 2)
        self.assertNotIn((0, 5), [sol.num_cards_used[:2]])
        self.assertEqual(sol.value, 7)

    def test_negative_target_solving(self):
        solver = BODMASSolver(division_rule="exact", max_ops=1)
        sol = solver.solve([2, 9, 5], ["-"], -7)
        self.assertIsNotNone(sol)
        self.assertTrue(sol.exact)
        self.assertEqual(sol.value, -7)
        self.assertIn("= -7", sol.equation)

    def test_full_hand_solver_edge_cases(self):
        solver = BODMASSolver(division_rule="exact", max_ops=1)
        # Cannot require 2 ops when solver max_ops == 1
        self.assertIsNone(solver.solve([1, 2, 3, 4], ["+", "-"], 10, require_full_hand=True))
        # Valid full-hand 1-op solve
        sol = solver.solve([1, 2, 3], ["+"], 15, require_full_hand=True)
        self.assertIsNotNone(sol)
        self.assertEqual(sol.total_cards_used, 4)

    def test_config_validation_errors(self):
        with self.assertRaises(ValueError):
            GameConfig(player_count=1).validate()
        with self.assertRaises(ValueError):
            GameConfig(player_count=3, team_mode="shared_best", team_size=2).validate()
        with self.assertRaises(ValueError):
            GameConfig(table_layout="BAD").validate()


class TestDeckAndTable(unittest.TestCase):
    def test_buried_table_card_reclamation(self):
        table = Table("N_OP_N")
        table.stacks[0] = [1, 2, 3]  # 1 and 2 are buried; 3 is visible
        table.stacks[1] = ["+", "-"]
        table.stacks[2] = [4]

        reclaimed_n = table.reclaim_buried("N")
        self.assertEqual(reclaimed_n, [1, 2])
        self.assertEqual(table.top_cards(), [3, "-", 4])

        reclaimed_op = table.reclaim_buried("OP")
        self.assertEqual(reclaimed_op, ["+"])
        self.assertEqual(table.top_cards(), [3, "-", 4])

    def test_nn_op_nn_table_evaluation(self):
        table = Table("NN_OP_NN")
        table.stacks = [[2], [5], ["+"], [1], [4]]
        self.assertEqual(table.evaluate("exact"), 39)
        # Tens digit 0 evaluates cleanly as 1-digit number
        table.stacks = [[0], [5], ["*"], [1], [2]]
        self.assertEqual(table.evaluate("exact"), 60)


class TestGameEngine(unittest.TestCase):
    def test_mid_range_table_layouts(self):
        t1 = Table("NN_OP_N")
        t1.stacks = [[4], [7], ["+"], [8]]
        self.assertEqual(t1.evaluate("exact"), 55)

        t2 = Table("NN_OP_N_OP_N")
        t2.stacks = [[4], [2], ["+"], [7], ["*"], [5]]
        # BODMAS: 42 + (7 * 5) = 77
        self.assertEqual(t2.evaluate("exact"), 77)

    def test_ffa_2_to_6_players_all_layouts(self):
        for layout in ("N_OP_N", "N_OP_N_OP_N", "NN_OP_N", "NN_OP_N_OP_N", "NN_OP_NN"):
            for p_count in (2, 3, 4, 5, 6):
                cfg = GameConfig(
                    player_count=p_count,
                    table_layout=layout,
                    target_score=10,
                    max_rounds=30,
                )
                res = GameEngine(cfg, seed=100 + p_count).play_game()
                self.assertGreaterEqual(res.rounds_played, 1)
                self.assertEqual(len(res.final_scores), p_count)
                self.assertGreaterEqual(len(res.winner_ids), 1)
                self.assertEqual(res.deck_starvations, 0)

    def test_replacement_order_variants(self):
        for order in ("loser_last", "winner_last"):
            for scaling in ("fixed", "scaled"):
                cfg = GameConfig(
                    player_count=6,
                    replacement_order=order,
                    replacement_scaling=scaling,
                    target_score=12,
                )
                res = GameEngine(cfg, seed=7).play_game()
                self.assertGreaterEqual(res.rounds_played, 1)
                self.assertEqual(res.deck_starvations, 0)

    def test_skill_profiles(self):
        for profile in ("optimal", "casual", "mixed"):
            cfg = GameConfig(
                player_count=4,
                table_layout="NN_OP_N",
                hand_numbers=4,
                hand_ops=2,
                skill_profile=profile,
                target_score=12,
            )
            res = GameEngine(cfg, seed=99).play_game()
            self.assertGreaterEqual(res.rounds_played, 1)
            self.assertEqual(res.deck_starvations, 0)

    def test_team_modes(self):
        for mode in ("shared_best", "shared_sum", "partner_assist"):
            for p_count, t_size in ((4, 2), (6, 2), (6, 3)):
                cfg = GameConfig(
                    player_count=p_count,
                    team_mode=mode,
                    team_size=t_size,
                    target_score=12,
                )
                res = GameEngine(cfg, seed=21).play_game()
                self.assertEqual(len(res.final_scores), p_count // t_size)
                self.assertGreaterEqual(res.rounds_played, 1)

    def test_full_hand_bonus_and_penalty_floored_at_zero(self):
        cfg = GameConfig(
            player_count=4,
            table_layout="NN_OP_N",
            hand_numbers=4,
            hand_ops=2,
            full_hand_bonus=1,
            full_hand_penalty=1,
            target_score=15,
        )
        res = GameEngine(cfg, seed=123).play_game()
        self.assertGreaterEqual(res.full_hand_attempts, 1)
        self.assertEqual(
            res.full_hand_attempts, res.full_hand_bonuses + res.full_hand_penalties
        )
        for sc in res.final_scores.values():
            self.assertGreaterEqual(sc, 0)

    def test_solver_and_engine_edge_cases_for_full_coverage(self):
        import random
        from unittest.mock import patch

        from simulation.engine import Deck, PlayerState

        # Solver edge cases: too few digits (max_len_here < 1), impossible full-hand digit budget,
        # and skipping k_ops with no op combinations
        s1 = BODMASSolver(division_rule="exact", max_ops=2)
        self.assertIsNone(s1.solve([5], ["+"], 10))
        self.assertIsNotNone(s1.solve([1, 2], ["+", "-"], 99))  # k_ops=2 hits max_len_here < 1
        s_tight = BODMASSolver(division_rule="exact", max_ops=1, max_digits_per_operand=1)
        self.assertIsNone(s_tight.solve([1, 2, 3], ["+"], 5, require_full_hand=True))

        # Deck starvation
        empty_deck = Deck([], random.Random(1))
        self.assertIsNone(empty_deck.draw())
        self.assertEqual(empty_deck.starvations, 1)

        # Table init failures and unknown layout
        t = Table("N_OP_N")
        with self.assertRaises(RuntimeError):
            t.init_from_decks(Deck([], random.Random(1)), Deck(["+"], random.Random(1)), "exact")
        with self.assertRaises(RuntimeError):
            t.init_from_decks(
                Deck([1, 2], random.Random(1)),
                Deck(["+"], random.Random(1)),
                "exact",
                max_attempts=0,
            )
        t.stacks = [[1], ["+"], [2]]
        t.layout = "BOGUS"
        with self.assertRaises(ValueError):
            t.evaluate("exact")

        # Engine helper edge cases: empty deck refill, cycling disabled, empty replacement deck
        eng = GameEngine(GameConfig(enable_hand_cycling=False), seed=7)
        p = PlayerState(player_id=0, team_id=0, numbers=[], ops=[])
        t_ok = Table("N_OP_N")
        t_ok.stacks = [[2], ["+"], [3]]
        eng._refill_hand(p, Deck([], random.Random(1)), Deck([], random.Random(1)), t_ok)
        self.assertEqual(p.numbers, [])
        self.assertEqual(p.ops, [])
        eng._optional_cycle(p, Deck([], random.Random(1)), Deck([], random.Random(1)))
        eng._perform_table_replacement(
            p, t_ok, Deck([], random.Random(1)), Deck([], random.Random(1))
        )

        # Second-closest points, hit_max_rounds, and no-solution turns (hand_ops=0)
        cfg_no_sol = GameConfig(
            player_count=3,
            hand_numbers=2,
            hand_ops=0,
            second_closest_points=1,
            target_score=999,
            max_rounds=2,
        )
        res_no_sol = GameEngine(cfg_no_sol, seed=5).play_game()
        self.assertTrue(res_no_sol.hit_max_rounds)
        self.assertGreater(res_no_sol.no_solution_turns, 0)

        # Second-closest points awarded when players have distinct non-exact distances
        cfg_2nd = GameConfig(
            player_count=4,
            hand_numbers=2,
            hand_ops=1,
            second_closest_points=1,
            target_score=6,
            max_rounds=25,
        )
        res_2nd = GameEngine(cfg_2nd, seed=11).play_game()
        self.assertGreaterEqual(res_2nd.rounds_played, 1)

        # Partner-assist with no valid solution (0 ops) and borrowing an op from a teammate
        cfg_pa_none = GameConfig(
            player_count=4,
            team_mode="partner_assist",
            team_size=2,
            hand_numbers=2,
            hand_ops=0,
            target_score=5,
            max_rounds=1,
        )
        res_pa_none = GameEngine(cfg_pa_none, seed=3).play_game()
        self.assertGreater(res_pa_none.no_solution_turns, 0)

        # Partner-assist borrowing an operator from teammate (runs several seeds to guarantee borrow)
        cfg_pa = GameConfig(
            player_count=4,
            team_mode="partner_assist",
            team_size=2,
            hand_numbers=3,
            hand_ops=1,
            target_score=20,
            max_rounds=15,
        )
        for s in range(1, 6):
            GameEngine(cfg_pa, seed=s).play_game()

        # Unknown replacement_order error
        with self.assertRaises(ValueError):
            GameEngine(
                GameConfig(player_count=2, replacement_order="bad_order", target_score=99, max_rounds=2),
                seed=1,
            ).play_game()

        # Safety fallback when table.evaluate returns None after replacement
        eng_fb = GameEngine(GameConfig(player_count=2, target_score=99, max_rounds=2), seed=1)
        orig_eval = Table.evaluate
        calls = {"n": 0}

        def flaky_eval(self_t, div_rule):
            calls["n"] += 1
            if calls["n"] == 2:
                return None
            return orig_eval(self_t, div_rule)

        with patch.object(Table, "evaluate", flaky_eval):
            res_fb = eng_fb.play_game()
            self.assertEqual(res_fb.rounds_played, 2)


if __name__ == "__main__":
    unittest.main()
