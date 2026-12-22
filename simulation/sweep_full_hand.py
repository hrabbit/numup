#!/usr/bin/env python3
"""Simulate the Full-Hand ('All-In') Bonus (+1 vs +2) & Penalty (-1, floored at 0)
across 2, 4, and 6 players (Optimal & Mixed Adult/Kid).
"""

import statistics
import time
from dataclasses import replace

from simulation.engine import GameConfig, GameEngine


def eval_cfg(cfg: GameConfig, n_games: int = 40, seed: int = 5000):
    results = [GameEngine(cfg, seed=seed + i).play_game() for i in range(n_games)]
    rounds = [r.rounds_played for r in results]
    tot_r = sum(rounds)
    exact_pct = sum(r.exact_hit_rounds for r in results) / tot_r * 100.0
    leads = statistics.mean(r.leader_changes for r in results)
    fh_att = statistics.mean(r.full_hand_attempts for r in results)
    fh_bon = statistics.mean(r.full_hand_bonuses for r in results)
    fh_pen = statistics.mean(r.full_hand_penalties for r in results)
    even_win = 0.0
    for r in results:
        even_win += sum(1 for w in r.winner_ids if w % 2 == 0) / len(r.winner_ids)
    even_pct = even_win / n_games * 100.0
    return {
        "rounds": statistics.mean(rounds),
        "std": statistics.stdev(rounds) if len(rounds) > 1 else 0.0,
        "exact_pct": exact_pct,
        "leads": leads,
        "fh_att": fh_att,
        "fh_bon": fh_bon,
        "fh_pen": fh_pen,
        "adult_pct": even_pct,
    }


def print_row(label: str, m: dict, show_adult: bool = False):
    extra = f" | AdultW {m['adult_pct']:5.1f}%" if show_adult else ""
    print(
        f"{label:<32} | {m['rounds']:5.1f}±{m['std']:3.1f} | "
        f"Ex {m['exact_pct']:5.1f}% | Lead {m['leads']:4.2f} | "
        f"AllIn {m['fh_att']:4.1f} (+{m['fh_bon']:4.1f} / -{m['fh_pen']:3.1f}){extra}"
    )


def main():
    t0 = time.time()
    n_games = 35
    base = GameConfig(
        player_count=4,
        table_layout="NN_OP_N",
        hand_numbers=4,
        hand_ops=2,
        division_rule="exact",
        replacement_order="loser_last",
        exact_points=3,
        closest_points=1,
        target_score=15,
    )

    print("=== 1. FULL-HAND BONUS x PLAYER COUNT (Optimal, risk_dist=2, NN_OP_N, 4N/2O, tgt=15) ===")
    for p in (2, 4, 6):
        for label, bon, pen in (
            ("Baseline (+0 / -0)", 0, 0),
            ("+1 Bonus / -1 Pen", 1, 1),
            ("+2 Bonus / -1 Pen", 2, 1),
        ):
            cfg = replace(base, player_count=p, full_hand_bonus=bon, full_hand_penalty=pen, full_hand_risk_dist=2)
            print_row(f"{p}p {label}", eval_cfg(cfg, n_games))
        print("-" * 88)

    print("\n=== 2. RISK APPETITE SENSITIVITY AT 4p (+1/-1 vs +2/-1) ===")
    for bon in (1, 2):
        for rlabel, rdist in (("Safe (Exact-only)", 0), ("Moderate (dist<=2)", 2), ("Aggressive (dist<=5)", 5)):
            cfg = replace(base, player_count=4, full_hand_bonus=bon, full_hand_penalty=1, full_hand_risk_dist=rdist)
            print_row(f"+{bon}/-1 {rlabel}", eval_cfg(cfg, n_games))

    print("\n=== 3. MIXED ADULT + KID BALANCE (NN_OP_N, 4N/2O, risk_dist=2) ===")
    for p in (2, 4, 6):
        for label, bon, pen in (
            ("Baseline (+0 / -0)", 0, 0),
            ("+1 Bonus / -1 Pen", 1, 1),
            ("+2 Bonus / -1 Pen", 2, 1),
        ):
            cfg = replace(
                base,
                player_count=p,
                skill_profile="mixed",
                full_hand_bonus=bon,
                full_hand_penalty=pen,
                full_hand_risk_dist=2,
            )
            print_row(f"{p}p Mixed {label}", eval_cfg(cfg, n_games), show_adult=True)

    print(f"\nCompleted in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
