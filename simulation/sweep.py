#!/usr/bin/env python3
"""Parameter sweep runner for balancing NumUp across 2-6 players."""

from dataclasses import replace
import json
from pathlib import Path
import statistics
import time
from typing import Dict, List

from simulation.engine import GameConfig, GameEngine, GameResult


def run_batch(cfg: GameConfig, num_games: int = 40, base_seed: int = 1000) -> Dict:
    """Run num_games full games and aggregate balance KPIs."""
    results: List[GameResult] = []
    for i in range(num_games):
        engine = GameEngine(cfg, seed=base_seed + i)
        results.append(engine.play_game())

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
    max_round_hits = sum(1 for r in results if r.hit_max_rounds)

    # Margin between 1st and 2nd place (measures closeness of finish)
    margins = []
    for r in results:
        sc = sorted(r.final_scores.values(), reverse=True)
        if len(sc) >= 2:
            margins.append(sc[0] - sc[1])
    avg_margin = statistics.mean(margins) if margins else 0.0

    return {
        "avg_rounds": statistics.mean(rounds),
        "std_rounds": statistics.stdev(rounds) if len(rounds) > 1 else 0.0,
        "exact_round_pct": exact_round_rate,
        "p50_abs_target": p50_target,
        "p95_abs_target": p95_target,
        "neg_target_pct": neg_target_rate,
        "leader_changes": avg_leader_changes,
        "avg_margin": avg_margin,
        "tie_pct": tie_rate,
        "reshuffles": avg_reshuffles,
        "starvations": starvations,
        "max_round_hits": max_round_hits,
    }


def print_row(label: str, m: Dict):
    print(
        f"{label:<28} | "
        f"{m['avg_rounds']:5.1f}±{m['std_rounds']:3.1f} | "
        f"{m['exact_round_pct']:5.1f}% | "
        f"{m['p50_abs_target']:4.0f} / {m['p95_abs_target']:4.0f} | "
        f"{m['leader_changes']:4.2f} | "
        f"{m['avg_margin']:4.1f} | "
        f"{m['reshuffles']:4.1f} | "
        f"{m['starvations']:2d}"
    )


def print_header(title: str):
    print(f"\n=== {title} ===")
    print(
        f"{'Variant':<28} | "
        f"{'Rounds':>9} | "
        f"{'Exact%':>6} | "
        f"{'|T| p50/p95':>11} | "
        f"{'Lead':>4} | "
        f"{'Marg':>4} | "
        f"{'Shuf':>4} | "
        f"{'Stv':>2}"
    )
    print("-" * 88)


def main(json_out: str = "reports/baseline_results.json"):
    t0 = time.time()
    n_games = 30
    base = GameConfig(
        player_count=4,
        table_layout="N_OP_N_OP_N",
        hand_numbers=5,
        hand_ops=3,
        division_rule="exact",
        replacement_order="loser_last",
        replacement_scaling="fixed",
        exact_points=3,
        closest_points=1,
        target_score=15,
    )

    exported: Dict[str, List[Dict]] = {
        "layouts": [],
        "hand_sizes": [],
        "replacements": [],
        "division_rules": [],
        "scoring": [],
        "team_modes": [],
    }

    # 1. Table Layout comparison across 2, 4, 6 players
    print_header("1. TABLE LAYOUTS x PLAYER COUNT (hand 5N/3O, exact=3/closest=1 -> 15)")
    for layout in ("N_OP_N", "N_OP_N_OP_N", "NN_OP_NN"):
        for p in (2, 4, 6):
            cfg = replace(base, table_layout=layout, player_count=p)
            m = run_batch(cfg, n_games)
            print_row(f"{layout} ({p}p)", m)
            exported["layouts"].append({"label": f"{layout} ({p}p)", "layout": layout, "players": p, **m})

    # 2. Hand Size Split comparison (at 4p, N_OP_N_OP_N)
    print_header("2. HAND SIZE SPLIT (4p, N_OP_N_OP_N, exact=3/closest=1 -> 15)")
    for hn, ho in ((4, 2), (4, 3), (5, 2), (5, 3)):
        cfg = replace(base, hand_numbers=hn, hand_ops=ho)
        m = run_batch(cfg, n_games)
        print_row(f"Hand {hn}N / {ho}O", m)
        exported["hand_sizes"].append({"label": f"{hn}N / {ho}O", "hand_numbers": hn, "hand_ops": ho, **m})

    # 3. Replacement Order & Scaling (at 6p)
    print_header("3. REPLACEMENT ORDER & SCALING (6p, N_OP_N_OP_N)")
    for order in ("loser_last", "winner_last"):
        for scaling in ("fixed", "scaled"):
            cfg = replace(
                base,
                player_count=6,
                replacement_order=order,
                replacement_scaling=scaling,
            )
            m = run_batch(cfg, n_games)
            print_row(f"{order} / {scaling}", m)
            exported["replacements"].append({"label": f"{order} / {scaling}", "order": order, "scaling": scaling, **m})

    # 4. Division Rule comparison (at 4p, N_OP_N_OP_N)
    print_header("4. DIVISION RULES (4p, N_OP_N_OP_N)")
    for div_rule in ("exact", "round", "floor"):
        cfg = replace(base, division_rule=div_rule)
        m = run_batch(cfg, n_games)
        print_row(f"div={div_rule}", m)
        exported["division_rules"].append({"label": div_rule, **m})

    # 5. Scoring & Target Score scaling across 2-6 players (N_OP_N_OP_N, hand 4N/2O vs 5N/3O)
    print_header("5. SCORING SCHEMES x PLAYER COUNT (N_OP_N_OP_N, 4N/2O)")
    for label, ex, cl, sc2, tgt in (
        ("2/1 -> 10", 2, 1, 0, 10),
        ("3/1 -> 12", 3, 1, 0, 12),
        ("3/1 -> 15", 3, 1, 0, 15),
    ):
        for p in (2, 4, 6):
            cfg = replace(
                base,
                player_count=p,
                hand_numbers=4,
                hand_ops=2,
                exact_points=ex,
                closest_points=cl,
                second_closest_points=sc2,
                target_score=tgt,
            )
            m = run_batch(cfg, n_games)
            print_row(f"{label} ({p}p)", m)
            exported["scoring"].append({"label": f"{label} ({p}p)", "scheme": label, "players": p, **m})

    # 6. Team Play Modes (2v2, 2v2v2, 3v3)
    print_header("6. TEAM MODES (N_OP_N_OP_N, 4N/2O, 3/1 -> 15)")
    for mode in ("shared_best", "shared_sum", "partner_assist"):
        for p, ts, name in ((4, 2, "2v2"), (6, 2, "2v2v2"), (6, 3, "3v3")):
            cfg = replace(
                base,
                player_count=p,
                team_mode=mode,
                team_size=ts,
                hand_numbers=4,
                hand_ops=2,
                target_score=15,
            )
            m = run_batch(cfg, n_games)
            print_row(f"{mode} ({name})", m)
            exported["team_modes"].append({"label": f"{mode} ({name})", "mode": mode, "format": name, **m})

    if json_out:
        out_path = Path(json_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps({"n_games": n_games, "sections": exported}, indent=2))
        print(f"\nSaved JSON results to {out_path}")

    print(f"\nSweep completed in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
