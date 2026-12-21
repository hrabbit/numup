#!/usr/bin/env python3
"""Round 2 Tuning Sweep for NumUp (2-6 players).

Focuses on:
1. Mid-range layouts (NN_OP_N, NN_OP_N_OP_N) vs N_OP_N_OP_N across 2, 3, 4, 5, 6 players
2. Tighter hands (3N/2O, 4N/1O, 4N/2O, 4N/3O) on NN_OP_N
3. Replacement order & scaling (loser_last vs winner_last, fixed vs scaled) on non-saturated configs
4. Skill profiles (optimal, casual/1-op timer-bounded, mixed adult+child) with adult vs novice win %
5. Division rules (exact, round, floor) on NN_OP_N
6. Refined Team Modes (shared_best, scaled shared_sum, 1-card partner_assist)
"""

from dataclasses import replace
import json
from pathlib import Path
import statistics
import time
from typing import Dict, List

from simulation.engine import GameConfig, GameEngine, GameResult


def run_batch(cfg: GameConfig, num_games: int = 40, base_seed: int = 2000) -> Dict:
    results: List[GameResult] = []
    for i in range(num_games):
        results.append(GameEngine(cfg, seed=base_seed + i).play_game())

    rounds = [r.rounds_played for r in results]
    total_rounds = sum(rounds)
    exact_round_rate = (
        sum(r.exact_hit_rounds for r in results) / total_rounds * 100.0
        if total_rounds
        else 0.0
    )
    all_targets = [abs(t) for r in results for t in r.targets]
    all_targets.sort()
    p50_target = statistics.median(all_targets) if all_targets else 0
    p95_target = all_targets[int(0.95 * (len(all_targets) - 1))] if all_targets else 0
    neg_target_rate = (
        sum(1 for r in results for t in r.targets if t < 0) / len(all_targets) * 100.0
        if all_targets
        else 0.0
    )
    avg_leader_changes = statistics.mean(r.leader_changes for r in results)
    avg_reshuffles = statistics.mean(
        r.number_reshuffles + r.op_reshuffles for r in results
    )
    starvations = sum(r.deck_starvations for r in results)
    tie_rate = sum(1 for r in results if len(r.winner_ids) > 1) / num_games * 100.0
    avg_best_dist = statistics.mean(r.avg_best_distance for r in results)

    margins = []
    for r in results:
        sc = sorted(r.final_scores.values(), reverse=True)
        if len(sc) >= 2:
            margins.append(sc[0] - sc[1])
    avg_margin = statistics.mean(margins) if margins else 0.0

    # Mixed-skill win-share (even IDs = optimal/adult, odd IDs = casual/child)
    even_win_share = 0.0
    for r in results:
        w = r.winner_ids
        even_win_share += sum(1 for wid in w if wid % 2 == 0) / len(w)
    even_win_pct = even_win_share / num_games * 100.0

    return {
        "avg_rounds": round(statistics.mean(rounds), 2),
        "std_rounds": round(statistics.stdev(rounds) if len(rounds) > 1 else 0.0, 2),
        "exact_round_pct": round(exact_round_rate, 1),
        "p50_abs_target": int(p50_target),
        "p95_abs_target": int(p95_target),
        "neg_target_pct": round(neg_target_rate, 1),
        "leader_changes": round(avg_leader_changes, 2),
        "avg_margin": round(avg_margin, 2),
        "avg_best_dist": round(avg_best_dist, 2),
        "tie_pct": round(tie_rate, 1),
        "reshuffles": round(avg_reshuffles, 2),
        "starvations": starvations,
        "even_win_pct": round(even_win_pct, 1),
    }


def print_header(title: str):
    print(f"\n=== {title} ===")
    print(
        f"{'Variant':<30} | {'Rounds':>9} | {'Exact%':>6} | "
        f"{'|T| p50/p95':>11} | {'Lead':>4} | {'Dist':>4} | {'Shuf':>4} | {'EvenW%':>6}"
    )
    print("-" * 96)


def print_row(label: str, m: Dict):
    print(
        f"{label:<30} | "
        f"{m['avg_rounds']:5.1f}±{m['std_rounds']:3.1f} | "
        f"{m['exact_round_pct']:5.1f}% | "
        f"{m['p50_abs_target']:4d} / {m['p95_abs_target']:4d} | "
        f"{m['leader_changes']:4.2f} | "
        f"{m['avg_best_dist']:4.1f} | "
        f"{m['reshuffles']:4.1f} | "
        f"{m['even_win_pct']:5.1f}%"
    )


def main(json_out: str = "reports/tuning_v2_results.json"):
    t0 = time.time()
    n_games = 35
    base = GameConfig(
        player_count=4,
        table_layout="NN_OP_N",
        hand_numbers=4,
        hand_ops=2,
        division_rule="exact",
        replacement_order="loser_last",
        replacement_scaling="fixed",
        exact_points=3,
        closest_points=1,
        target_score=15,
        skill_profile="optimal",
    )

    exported: Dict[str, List[Dict]] = {
        "mid_range_layouts": [],
        "tighter_hands": [],
        "replacements": [],
        "skill_profiles": [],
        "division_rules": [],
        "team_modes": [],
    }

    # 1. Mid-range layouts across 2, 3, 4, 5, 6 players (4N/2O, 3/1 -> 15)
    print_header("1. MID-RANGE LAYOUTS x 2-6 PLAYERS (4N/2O, 3/1 -> 15)")
    for layout in ("N_OP_N_OP_N", "NN_OP_N", "NN_OP_N_OP_N"):
        for p in (2, 3, 4, 5, 6):
            cfg = replace(base, table_layout=layout, player_count=p)
            m = run_batch(cfg, n_games)
            print_row(f"{layout} ({p}p)", m)
            exported["mid_range_layouts"].append(
                {"label": f"{layout} ({p}p)", "layout": layout, "players": p, **m}
            )

    # 2. Tighter hands on NN_OP_N (4p)
    print_header("2. TIGHTER HANDS ON NN_OP_N (4p, 3/1 -> 15)")
    for hn, ho in ((3, 2), (4, 1), (4, 2), (4, 3)):
        cfg = replace(base, hand_numbers=hn, hand_ops=ho)
        m = run_batch(cfg, n_games)
        print_row(f"Hand {hn}N / {ho}O", m)
        exported["tighter_hands"].append(
            {"label": f"{hn}N / {ho}O", "hand_numbers": hn, "hand_ops": ho, **m}
        )

    # 3. Replacement Order & Scaling on non-saturated NN_OP_N (3N/2O & 4N/2O, 6p)
    print_header("3. REPLACEMENT ORDER & SCALING ON NN_OP_N (6p)")
    for hn, ho in ((3, 2), (4, 2)):
        for order in ("loser_last", "winner_last"):
            for scaling in ("fixed", "scaled"):
                cfg = replace(
                    base,
                    player_count=6,
                    hand_numbers=hn,
                    hand_ops=ho,
                    replacement_order=order,
                    replacement_scaling=scaling,
                )
                m = run_batch(cfg, n_games)
                lbl = f"{hn}N/{ho}O {order}/{scaling}"
                print_row(lbl, m)
                exported["replacements"].append(
                    {
                        "label": lbl,
                        "hand": f"{hn}N/{ho}O",
                        "order": order,
                        "scaling": scaling,
                        **m,
                    }
                )

    # 4. Human-Realistic Skill Profiles on NN_OP_N (4N/2O, 2p/4p/6p)
    print_header("4. SKILL PROFILES ON NN_OP_N (4N/2O, 3/1 -> 15)")
    for profile in ("optimal", "casual", "mixed"):
        for p in (2, 4, 6):
            cfg = replace(base, player_count=p, skill_profile=profile)
            m = run_batch(cfg, n_games)
            lbl = f"{profile} ({p}p)"
            print_row(lbl, m)
            exported["skill_profiles"].append(
                {"label": lbl, "profile": profile, "players": p, **m}
            )

    # 5. Division Rules on NN_OP_N (4p, casual vs optimal)
    print_header("5. DIVISION RULES ON NN_OP_N (4N/2O, 4p)")
    for profile in ("optimal", "casual"):
        for div_rule in ("exact", "round", "floor"):
            cfg = replace(base, skill_profile=profile, division_rule=div_rule)
            m = run_batch(cfg, n_games)
            lbl = f"{profile} / div={div_rule}"
            print_row(lbl, m)
            exported["division_rules"].append(
                {"label": lbl, "profile": profile, "division_rule": div_rule, **m}
            )

    # 6. Refined Team Modes on NN_OP_N (4N/2O)
    print_header("6. REFINED TEAM MODES ON NN_OP_N (4N/2O)")
    for mode, scale_target in (
        ("shared_best", False),
        ("shared_sum", True),
        ("partner_assist", False),
    ):
        for p, ts, name in ((4, 2, "2v2"), (6, 2, "2v2v2"), (6, 3, "3v3")):
            tgt = 10 * ts if scale_target else 15
            cfg = replace(
                base,
                player_count=p,
                team_mode=mode,
                team_size=ts,
                target_score=tgt,
            )
            m = run_batch(cfg, n_games)
            lbl = f"{mode} ({name}, tgt={tgt})"
            print_row(lbl, m)
            exported["team_modes"].append(
                {"label": lbl, "mode": mode, "format": name, "target_score": tgt, **m}
            )

    out_path = Path(json_out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps({"n_games": n_games, "sections": exported}, indent=2))
    print(f"\nSaved Round 2 JSON results to {out_path} in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
