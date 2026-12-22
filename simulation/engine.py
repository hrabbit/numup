#!/usr/bin/env python3
"""NumUp 2-6 Player Simultaneous Game Engine.

Implements the locked rules and configurable simulation variants from DESIGN_SPEC.md:
- 2 to 6 players (FFA or Team play: shared_best, shared_sum, partner_assist)
- Shared Number (0-9) and Operation (+, -, *, /) draw/discard piles with reshuffling
  (including reclaiming buried cards under table stacks)
- Fixed hand split (N numbers, O operations)
- Simultaneous BODMAS solving with compound digits, negatives, and >= 1 operation
- Simple integer tally scoring with full points on ties
- Optional hand cycling (discard up to 1 number and/or 1 op before refill)
- Interactive table replacement (draw face-up, inspect hand, cover matching slot)
"""

from dataclasses import dataclass, field
import random
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from simulation.solver import BODMASSolver, Solution, evaluate_bodmas


DEFAULT_OP_DECK_COUNTS: Dict[str, int] = {
    "+": 14,
    "-": 14,
    "*": 10,
    "/": 6,
}


@dataclass
class GameConfig:
    """Configuration for a NumUp simulation run."""
    player_count: int = 4
    # Team mode: None (FFA), 'shared_best', 'shared_sum', 'partner_assist'
    team_mode: Optional[str] = None
    team_size: int = 2

    # Table layout: 'N_OP_N', 'N_OP_N_OP_N', 'NN_OP_N', 'NN_OP_N_OP_N', 'NN_OP_NN'
    table_layout: str = "N_OP_N_OP_N"

    # Fixed hand composition
    hand_numbers: int = 5
    hand_ops: int = 3

    # Deck composition
    number_deck_copies: int = 6  # copies of each digit 0-9 (default 60 cards)
    op_deck_counts: Dict[str, int] = field(
        default_factory=lambda: dict(DEFAULT_OP_DECK_COUNTS)
    )

    # Math & solver rules
    division_rule: str = "exact"  # 'exact', 'round', 'floor'
    max_solver_ops: int = 2
    max_digits_per_operand: int = 2
    # Skill profile: 'optimal' (all max_solver_ops), 'casual' (1-op timer-bounded),
    # or 'mixed' (half optimal adults, half casual/younger players)
    skill_profile: str = "optimal"

    # Table replacement variants
    replacement_order: str = "loser_last"  # 'loser_last' (catch-up) or 'winner_last' (reward)
    replacement_scaling: str = "fixed"  # 'fixed' (2 exact / 1 other) or 'scaled' (1 at 5-6p)

    # Simple tally scoring
    exact_points: int = 3
    closest_points: int = 1
    second_closest_points: int = 0
    full_hand_bonus: int = 0       # Extra points when winning round using entire hand
    full_hand_penalty: int = 0     # Points lost (floored at 0) when using entire hand & NOT winning
    full_hand_risk_dist: int = 2   # Max distance at which a bot gambles on a non-exact full-hand play
    target_score: int = 15
    max_rounds: int = 40

    # Hand cycling
    enable_hand_cycling: bool = True

    def validate(self):
        if not (2 <= self.player_count <= 6):
            raise ValueError("player_count must be between 2 and 6")
        if self.team_mode is not None:
            if self.player_count % self.team_size != 0 or self.player_count < 4:
                raise ValueError(
                    f"team_mode={self.team_mode} requires player_count ({self.player_count}) "
                    f"divisible by team_size ({self.team_size}) and >= 4"
                )
        if self.table_layout not in (
            "N_OP_N",
            "N_OP_N_OP_N",
            "NN_OP_N",
            "NN_OP_N_OP_N",
            "NN_OP_NN",
        ):
            raise ValueError(f"Unsupported table_layout: {self.table_layout}")


class Deck:
    """Draw & discard pile with automatic reshuffling and buried-card reclamation."""

    def __init__(self, cards: Sequence, rng: random.Random):
        self.rng = rng
        self.draw_pile: List = list(cards)
        self.rng.shuffle(self.draw_pile)
        self.discard_pile: List = []
        self.reshuffles: int = 0
        self.starvations: int = 0

    def draw(self, reclaim_fn: Optional[Callable[[], List]] = None):
        if not self.draw_pile:
            if reclaim_fn is not None:
                reclaimed = reclaim_fn()
                if reclaimed:
                    self.discard_pile.extend(reclaimed)
            if self.discard_pile:
                self.draw_pile = self.discard_pile
                self.discard_pile = []
                self.rng.shuffle(self.draw_pile)
                self.reshuffles += 1
            else:
                self.starvations += 1
                return None
        return self.draw_pile.pop()

    def discard(self, card):
        self.discard_pile.append(card)

    def discard_many(self, cards: Sequence):
        self.discard_pile.extend(cards)


class Table:
    """Central table equation with stacked slots so covered cards can be recycled."""

    LAYOUT_SPECS = {
        "N_OP_N": ("N", "OP", "N"),
        "N_OP_N_OP_N": ("N", "OP", "N", "OP", "N"),
        "NN_OP_N": ("N", "N", "OP", "N"),
        "NN_OP_N_OP_N": ("N", "N", "OP", "N", "OP", "N"),
        "NN_OP_NN": ("N", "N", "OP", "N", "N"),
    }

    def __init__(self, layout: str):
        self.layout = layout
        self.slot_types = self.LAYOUT_SPECS[layout]
        self.stacks: List[List] = [[] for _ in self.slot_types]

    def init_from_decks(
        self,
        num_deck: Deck,
        op_deck: Deck,
        division_rule: str,
        max_attempts: int = 200,
    ) -> int:
        """Deal initial cards to the table until a valid target is formed."""
        for _ in range(max_attempts):
            # Recycle any previous failed attempt
            for idx, st in enumerate(self.stacks):
                if st:
                    if self.slot_types[idx] == "N":
                        num_deck.discard_many(st)
                    else:
                        op_deck.discard_many(st)
                    st.clear()

            for idx, stype in enumerate(self.slot_types):
                card = num_deck.draw() if stype == "N" else op_deck.draw()
                if card is None:
                    raise RuntimeError("Deck exhausted during initial table deal")
                self.stacks[idx].append(card)

            val = self.evaluate(division_rule)
            if val is not None:
                return val

        raise RuntimeError("Could not generate a valid initial table equation")

    def top_cards(self) -> List:
        return [st[-1] for st in self.stacks]

    def indices_for_type(self, card_type: str) -> List[int]:
        return [i for i, t in enumerate(self.slot_types) if t == card_type]

    def evaluate_with_override(
        self,
        division_rule: str,
        override_idx: Optional[int] = None,
        override_card=None,
    ) -> Optional[int]:
        cards = self.top_cards()
        if override_idx is not None:
            cards[override_idx] = override_card

        if self.layout == "N_OP_N":
            operands = [cards[0], cards[2]]
            ops = [cards[1]]
        elif self.layout == "N_OP_N_OP_N":
            operands = [cards[0], cards[2], cards[4]]
            ops = [cards[1], cards[3]]
        elif self.layout == "NN_OP_N":
            operands = [cards[0] * 10 + cards[1], cards[3]]
            ops = [cards[2]]
        elif self.layout == "NN_OP_N_OP_N":
            operands = [cards[0] * 10 + cards[1], cards[3], cards[5]]
            ops = [cards[2], cards[4]]
        elif self.layout == "NN_OP_NN":
            # Two 2-digit numbers (if tens digit is 0, evaluates naturally as 1-digit)
            operands = [cards[0] * 10 + cards[1], cards[3] * 10 + cards[4]]
            ops = [cards[2]]
        else:
            raise ValueError(f"Unknown layout: {self.layout}")

        return evaluate_bodmas(operands, ops, division_rule)

    def evaluate(self, division_rule: str) -> Optional[int]:
        return self.evaluate_with_override(division_rule)

    def cover_slot(self, idx: int, card):
        self.stacks[idx].append(card)

    def reclaim_buried(self, card_type: str) -> List:
        """Pop all buried cards (below the visible top card) of card_type."""
        reclaimed = []
        for idx, stype in enumerate(self.slot_types):
            if stype == card_type and len(self.stacks[idx]) > 1:
                reclaimed.extend(self.stacks[idx][:-1])
                self.stacks[idx] = [self.stacks[idx][-1]]
        return reclaimed


@dataclass
class PlayerState:
    player_id: int
    team_id: int
    numbers: List[int] = field(default_factory=list)
    ops: List[str] = field(default_factory=list)
    score: int = 0


@dataclass
class GameResult:
    rounds_played: int
    winner_ids: List[int]  # player_ids in FFA, or team_ids in team mode
    final_scores: Dict[int, int]  # entity_id -> score
    exact_hit_rounds: int
    total_exact_hits: int
    no_solution_turns: int
    total_turns: int
    targets: List[int]
    avg_best_distance: float
    number_reshuffles: int
    op_reshuffles: int
    deck_starvations: int
    leader_changes: int
    hit_max_rounds: bool
    full_hand_attempts: int = 0
    full_hand_bonuses: int = 0
    full_hand_penalties: int = 0


class GameEngine:
    """Runs complete 2-6 player NumUp games under a given GameConfig."""

    def __init__(self, config: GameConfig, seed: Optional[int] = None):
        config.validate()
        self.config = config
        self.rng = random.Random(seed)
        self.solver = BODMASSolver(
            division_rule=config.division_rule,
            max_ops=config.max_solver_ops,
            max_digits_per_operand=config.max_digits_per_operand,
            stop_on_exact=True,
        )
        self.casual_solver = BODMASSolver(
            division_rule=config.division_rule,
            max_ops=1,
            max_digits_per_operand=config.max_digits_per_operand,
            stop_on_exact=True,
        )

    def _solver_for_player(self, player_id: int) -> BODMASSolver:
        if self.config.skill_profile == "casual":
            return self.casual_solver
        if self.config.skill_profile == "mixed" and (player_id % 2 == 1):
            return self.casual_solver
        return self.solver

    def _build_decks(self) -> Tuple[Deck, Deck]:
        num_cards = [d for d in range(10) for _ in range(self.config.number_deck_copies)]
        op_cards = [
            op for op, count in self.config.op_deck_counts.items() for _ in range(count)
        ]
        return Deck(num_cards, self.rng), Deck(op_cards, self.rng)

    def _refill_hand(self, player: PlayerState, num_deck: Deck, op_deck: Deck, table: Table):
        while len(player.numbers) < self.config.hand_numbers:
            card = num_deck.draw(lambda: table.reclaim_buried("N"))
            if card is None:
                break
            player.numbers.append(card)
        while len(player.ops) < self.config.hand_ops:
            card = op_deck.draw(lambda: table.reclaim_buried("OP"))
            if card is None:
                break
            player.ops.append(card)

    def _remove_used_cards(
        self,
        player: PlayerState,
        sol: Solution,
        num_deck: Deck,
        op_deck: Deck,
    ):
        for d in sol.num_cards_used:
            player.numbers.remove(d)
            num_deck.discard(d)
        for op in sol.op_cards_used:
            player.ops.remove(op)
            op_deck.discard(op)

    def _optional_cycle(self, player: PlayerState, num_deck: Deck, op_deck: Deck):
        """Smart optional cycling: discard up to 1 awkward number (e.g. duplicate 0) and/or
        1 awkward op (e.g. duplicate '/' or excess same op) before refilling.
        """
        if not self.config.enable_hand_cycling:
            return

        # Discard a '0' if holding any, or a duplicate digit if holding >= 3 numbers
        if player.numbers:
            if 0 in player.numbers:
                player.numbers.remove(0)
                num_deck.discard(0)
            elif len(player.numbers) >= 3:
                # Discard a duplicate digit if present
                seen = set()
                for d in player.numbers:
                    if d in seen:
                        player.numbers.remove(d)
                        num_deck.discard(d)
                        break
                    seen.add(d)

        # Discard an extra '/' if holding '/'
        if player.ops:
            if "/" in player.ops:
                player.ops.remove("/")
                op_deck.discard("/")
            elif len(player.ops) >= 2 and len(set(player.ops)) == 1:
                op = player.ops.pop()
                op_deck.discard(op)

    def _choose_replacement_pile(self, table: Table) -> str:
        """Heuristic: draw Operation ~35% of the time (or more if '/' is on table), else Number."""
        top = table.top_cards()
        if "/" in top and self.rng.random() < 0.55:
            return "OP"
        return "OP" if self.rng.random() < 0.30 else "N"

    def _perform_table_replacement(
        self,
        player: PlayerState,
        table: Table,
        num_deck: Deck,
        op_deck: Deck,
    ):
        """Player chooses Number or Operation pile, reveals card, checks hand, covers best slot."""
        pile_type = self._choose_replacement_pile(table)
        deck = num_deck if pile_type == "N" else op_deck
        slots = table.indices_for_type(pile_type)

        # Try up to 5 draws if a drawn card has zero valid placements (e.g., 0 after '/')
        for _ in range(5):
            card = deck.draw(lambda: table.reclaim_buried(pile_type))
            if card is None:
                return

            best_slot = None
            best_dist = None
            valid_slots = []

            for slot_idx in slots:
                new_target = table.evaluate_with_override(
                    self.config.division_rule, slot_idx, card
                )
                if new_target is None:
                    continue
                valid_slots.append((slot_idx, new_target))

            if not valid_slots:
                # Cannot legally place this card anywhere without breaking table math
                deck.discard(card)
                continue

            # Player checks their hand and picks the slot that best aligns with their hand
            p_solver = self._solver_for_player(player.player_id)
            for slot_idx, new_target in valid_slots:
                sol = p_solver.solve(player.numbers, player.ops, new_target)
                dist = sol.distance if sol is not None else 10**9
                if best_dist is None or dist < best_dist:
                    best_dist = dist
                    best_slot = slot_idx
                    if dist == 0:
                        break

            table.cover_slot(best_slot, card)
            return

    def _get_replacement_count(self, hit_exact: bool) -> int:
        if self.config.replacement_scaling == "scaled" and self.config.player_count >= 5:
            return 1
        return 2 if hit_exact else 1

    def play_game(self) -> GameResult:
        cfg = self.config
        num_deck, op_deck = self._build_decks()
        table = Table(cfg.table_layout)

        players: List[PlayerState] = []
        for pid in range(cfg.player_count):
            tid = pid // cfg.team_size if cfg.team_mode else pid
            p = PlayerState(player_id=pid, team_id=tid)
            self._refill_hand(p, num_deck, op_deck, table)
            players.append(p)

        entity_scores: Dict[int, int] = {
            (p.team_id if cfg.team_mode else p.player_id): 0 for p in players
        }

        target = table.init_from_decks(num_deck, op_deck, cfg.division_rule)

        exact_hit_rounds = 0
        total_exact_hits = 0
        no_solution_turns = 0
        total_turns = 0
        targets: List[int] = []
        best_distances: List[int] = []
        leader_changes = 0
        prev_leader: Optional[int] = None
        full_hand_attempts = 0
        full_hand_bonuses = 0
        full_hand_penalties = 0

        rounds_played = 0
        hit_max_rounds = False

        while rounds_played < cfg.max_rounds:
            rounds_played += 1
            targets.append(target)

            # 1. Simultaneous Solve Phase
            round_solutions: Dict[int, Optional[Solution]] = {}

            if cfg.team_mode == "partner_assist":
                # Refined partner_assist: each player solves with their own hand,
                # OR may borrow up to 1 card (1 number or 1 op) from a teammate.
                teams: Dict[int, List[PlayerState]] = {}
                for p in players:
                    teams.setdefault(p.team_id, []).append(p)

                for tid, members in teams.items():
                    for m in members:
                        p_solver = self._solver_for_player(m.player_id)
                        best_sol = p_solver.solve(m.numbers, m.ops, target)
                        if best_sol is None or best_sol.distance > 0:
                            # Try borrowing 1 distinct number or 1 distinct op from teammates
                            mate_nums = set()
                            mate_ops = set()
                            for other in members:
                                if other.player_id != m.player_id:
                                    mate_nums.update(other.numbers)
                                    mate_ops.update(other.ops)
                            for d in mate_nums:
                                cand = p_solver.solve(m.numbers + [d], m.ops, target)
                                if cand is not None and (
                                    best_sol is None or cand.distance < best_sol.distance
                                ):
                                    best_sol = cand
                                    if cand.distance == 0:
                                        break
                            if best_sol is None or best_sol.distance > 0:
                                for op in mate_ops:
                                    cand = p_solver.solve(m.numbers, m.ops + [op], target)
                                    if cand is not None and (
                                        best_sol is None or cand.distance < best_sol.distance
                                    ):
                                        best_sol = cand
                                        if cand.distance == 0:
                                            break
                        round_solutions[m.player_id] = best_sol
                        total_turns += 1
                        if best_sol is None:
                            no_solution_turns += 1
            else:
                for p in players:
                    p_solver = self._solver_for_player(p.player_id)
                    sol = p_solver.solve(p.numbers, p.ops, target)
                    # If full-hand bonus is enabled, check whether player can/should go All-In
                    if cfg.full_hand_bonus > 0 and p_solver.max_ops >= len(p.ops):
                        fh_sol = p_solver.solve(
                            p.numbers, p.ops, target, require_full_hand=True
                        )
                        if fh_sol is not None:
                            # Always take a risk-free Exact full-hand; or gamble if close enough
                            if fh_sol.exact:
                                sol = fh_sol
                            elif (
                                (sol is None or (not sol.exact and fh_sol.distance <= sol.distance))
                                and fh_sol.distance <= cfg.full_hand_risk_dist
                            ):
                                sol = fh_sol
                    round_solutions[p.player_id] = sol
                    total_turns += 1
                    if sol is None:
                        no_solution_turns += 1

            # 2. Scoring Phase
            if cfg.team_mode in ("shared_best", "partner_assist"):
                entity_dists: Dict[int, int] = {}
                for p in players:
                    sol = round_solutions[p.player_id]
                    d = sol.distance if sol is not None else 10**9
                    tid = p.team_id
                    if tid not in entity_dists or d < entity_dists[tid]:
                        entity_dists[tid] = d
            elif cfg.team_mode == "shared_sum":
                # Individual scoring summed into team_id
                entity_dists = {
                    p.player_id: (
                        round_solutions[p.player_id].distance
                        if round_solutions[p.player_id] is not None
                        else 10**9
                    )
                    for p in players
                }
            else:
                entity_dists = {
                    p.player_id: (
                        round_solutions[p.player_id].distance
                        if round_solutions[p.player_id] is not None
                        else 10**9
                    )
                    for p in players
                }

            valid_dists = sorted(set(d for d in entity_dists.values() if d < 10**9))
            round_had_exact = False
            round_winners = set()

            if valid_dists:
                best_d = valid_dists[0]
                best_distances.append(best_d)

                if best_d == 0:
                    round_had_exact = True
                    exact_hit_rounds += 1
                    for eid, d in entity_dists.items():
                        if d == 0:
                            total_exact_hits += 1
                            round_winners.add(eid)
                            score_key = (
                                players[eid].team_id
                                if cfg.team_mode == "shared_sum"
                                else eid
                            )
                            entity_scores[score_key] += cfg.exact_points
                else:
                    for eid, d in entity_dists.items():
                        score_key = (
                            players[eid].team_id
                            if cfg.team_mode == "shared_sum"
                            else eid
                        )
                        if d == best_d:
                            round_winners.add(eid)
                            entity_scores[score_key] += cfg.closest_points
                        elif (
                            cfg.second_closest_points > 0
                            and len(valid_dists) > 1
                            and d == valid_dists[1]
                        ):
                            entity_scores[score_key] += cfg.second_closest_points

            # Apply Full-Hand ("All-In") bonus / penalty (floored at 0)
            if (cfg.full_hand_bonus > 0 or cfg.full_hand_penalty > 0) and cfg.team_mode is None:
                for p in players:
                    sol = round_solutions[p.player_id]
                    if sol is not None and sol.total_cards_used == (len(p.numbers) + len(p.ops)):
                        full_hand_attempts += 1
                        if p.player_id in round_winners:
                            entity_scores[p.player_id] += cfg.full_hand_bonus
                            full_hand_bonuses += 1
                        else:
                            entity_scores[p.player_id] = max(
                                0, entity_scores[p.player_id] - cfg.full_hand_penalty
                            )
                            full_hand_penalties += 1

            # Track leader changes
            max_score = max(entity_scores.values())
            leaders = [eid for eid, sc in entity_scores.items() if sc == max_score]
            curr_leader = leaders[0] if len(leaders) == 1 and max_score > 0 else None
            if curr_leader is not None and prev_leader is not None and curr_leader != prev_leader:
                leader_changes += 1
            if curr_leader is not None:
                prev_leader = curr_leader

            # Check win condition
            if max_score >= cfg.target_score:
                break

            # 3. Discard used cards, optional hand cycling, and replenish
            if cfg.team_mode == "partner_assist":
                teams = {}
                for p in players:
                    teams.setdefault(p.team_id, []).append(p)
                for tid, members in teams.items():
                    # Only the best-scoring member's submission is played/discarded for the team
                    best_m = min(
                        members,
                        key=lambda m: (
                            round_solutions[m.player_id].distance
                            if round_solutions[m.player_id] is not None
                            else 10**9
                        ),
                    )
                    sol = round_solutions[best_m.player_id]
                    if sol is not None:
                        # Remove used cards from best_m first, then any borrowed card from a teammate
                        for d in sol.num_cards_used:
                            if d in best_m.numbers:
                                best_m.numbers.remove(d)
                                num_deck.discard(d)
                            else:
                                for other in members:
                                    if other.player_id != best_m.player_id and d in other.numbers:
                                        other.numbers.remove(d)
                                        num_deck.discard(d)
                                        break
                        for op in sol.op_cards_used:
                            if op in best_m.ops:
                                best_m.ops.remove(op)
                                op_deck.discard(op)
                            else:
                                for other in members:
                                    if other.player_id != best_m.player_id and op in other.ops:
                                        other.ops.remove(op)
                                        op_deck.discard(op)
                                        break
                    for m in members:
                        self._optional_cycle(m, num_deck, op_deck)
                        self._refill_hand(m, num_deck, op_deck, table)
            else:
                for p in players:
                    sol = round_solutions[p.player_id]
                    if sol is not None:
                        self._remove_used_cards(p, sol, num_deck, op_deck)
                    self._optional_cycle(p, num_deck, op_deck)
                    self._refill_hand(p, num_deck, op_deck, table)

            # 4. Table Replacement Phase
            # Sort players by round performance (random tiebreak so Seat 0 has no bias)
            def player_dist(p: PlayerState) -> int:
                s = round_solutions[p.player_id]
                return s.distance if s is not None else 10**9

            order = list(players)
            self.rng.shuffle(order)
            if cfg.replacement_order == "loser_last":
                # Closest / exact winners go first; furthest from target goes last (catch-up)
                order.sort(key=lambda p: player_dist(p))
            elif cfg.replacement_order == "winner_last":
                # Furthest from target goes first; exact / closest winners go last (reward)
                order.sort(key=lambda p: -player_dist(p))
            else:
                raise ValueError(f"Unknown replacement_order: {cfg.replacement_order}")

            for p in order:
                hit_exact = player_dist(p) == 0
                n_replacements = self._get_replacement_count(hit_exact)
                for _ in range(n_replacements):
                    self._perform_table_replacement(p, table, num_deck, op_deck)

            new_target = table.evaluate(cfg.division_rule)
            if new_target is None:
                # Safety fallback if table somehow became invalid
                new_target = table.init_from_decks(num_deck, op_deck, cfg.division_rule)
            target = new_target
        else:
            hit_max_rounds = True

        max_score = max(entity_scores.values())
        winners = [eid for eid, sc in entity_scores.items() if sc == max_score]

        return GameResult(
            rounds_played=rounds_played,
            winner_ids=winners,
            final_scores=entity_scores,
            exact_hit_rounds=exact_hit_rounds,
            total_exact_hits=total_exact_hits,
            no_solution_turns=no_solution_turns,
            total_turns=total_turns,
            targets=targets,
            avg_best_distance=(
                sum(best_distances) / len(best_distances) if best_distances else 0.0
            ),
            number_reshuffles=num_deck.reshuffles,
            op_reshuffles=op_deck.reshuffles,
            deck_starvations=num_deck.starvations + op_deck.starvations,
            leader_changes=leader_changes,
            hit_max_rounds=hit_max_rounds,
            full_hand_attempts=full_hand_attempts,
            full_hand_bonuses=full_hand_bonuses,
            full_hand_penalties=full_hand_penalties,
        )
