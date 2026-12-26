#!/usr/bin/env python3
"""Real-time multiplayer room & game state machine for NumUp Web UI."""

import queue
import random
import secrets
import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from simulation.engine import DEFAULT_OP_DECK_COUNTS, Deck, Table
from simulation.solver import BODMASSolver, evaluate_bodmas
from web.db import UserStore

BOT_NAMES = [
    "Ada", "Euler", "Gauss", "Hypatia", "Noether", "Pascal",
    "Ramanujan", "Turing", "Fermat", "Lovelace", "Newton", "Descartes",
]

SKILL_CONFIGS = {
    "novice": {"label": "Novice (Kid)", "max_ops": 1, "max_digits": 1},
    "casual": {"label": "Casual", "max_ops": 1, "max_digits": 2},
    "expert": {"label": "Expert (Adult)", "max_ops": 2, "max_digits": 2},
}


@dataclass
class CardItem:
    card_id: str
    card_type: str  # "N" or "OP"
    value: Any  # int 0-9 for "N", str '+'/'-'/'*'/'/' for "OP"

    def to_dict(self) -> dict:
        return {"id": self.card_id, "type": self.card_type, "value": self.value}


@dataclass
class RoomPlayer:
    player_id: str  # "u_<user_id>" for human, "bot_<n>" for bot
    user_id: int | None
    name: str
    is_bot: bool = False
    skill: str | None = None  # None for human; 'novice' | 'casual' | 'expert' for bot
    score: int = 0
    hand: list[CardItem] = field(default_factory=list)
    submitted: bool = False
    submission_cards: list[CardItem] = field(default_factory=list)
    submission_equation: str | None = None
    submission_value: int | None = None
    submission_distance: int | None = None
    last_round_points: int = 0
    used_full_hand: bool = False
    full_hand_delta: int = 0
    timed_out: bool = False
    cycled_ready: bool = False


def parse_and_evaluate_cards(
    cards: Sequence[CardItem],
    division_rule: str = "exact",
) -> tuple[int | None, str | None, str | None]:
    """Parse an ordered sequence of Number and Operation cards into a BODMAS equation.

    Returns:
        (value, equation_str, error_msg)
    """
    if not cards:
        return None, None, "Add cards to build an equation."

    if cards[0].card_type != "N" or cards[-1].card_type != "N":
        return None, None, "Equation must start and end with a Number card."

    operands: list[int] = []
    ops: list[str] = []
    curr_digits: list[int] = []

    for c in cards:
        if c.card_type == "N":
            curr_digits.append(int(c.value))
        else:
            if not curr_digits:
                return None, None, "Two Operator cards cannot be placed side by side."
            if len(curr_digits) > 1 and curr_digits[0] == 0:
                return None, None, "Multi-digit numbers cannot start with 0."
            val = 0
            for d in curr_digits:
                val = val * 10 + d
            operands.append(val)
            curr_digits = []
            ops.append(str(c.value))

    if curr_digits:
        if len(curr_digits) > 1 and curr_digits[0] == 0:
            return None, None, "Multi-digit numbers cannot start with 0."
        val = 0
        for d in curr_digits:
            val = val * 10 + d
        operands.append(val)

    if len(ops) < 1:
        return None, None, "You must use at least 1 Operator card."

    result = evaluate_bodmas(operands, ops, division_rule)
    if result is None:
        if division_rule == "exact":
            return None, None, "Invalid division (no ÷0 and division must be exact)."
        return None, None, "Cannot divide by 0."

    op_pretty = {"+": "+", "-": "−", "*": "×", "/": "÷"}
    parts = [str(operands[0])]
    for op, rhs in zip(ops, operands[1:], strict=True):
        parts.append(op_pretty.get(op, op))
        parts.append(str(rhs))
    eq_str = f"{' '.join(parts)} = {result}"
    return result, eq_str, None


class GameRoom:
    """Single multiplayer NumUp room with full game lifecycle."""

    def __init__(
        self,
        room_id: str,
        name: str,
        host: RoomPlayer,
        max_players: int = 6,
        table_layout: str = "NN_OP_N",
        round_seconds: int = 60,
        replacement_seconds: int = 30,
        division_rule: str = "exact",
        target_score: int = 15,
        replacement_order: str = "loser_last",
        live_preview: bool = False,
    ):
        self.room_id = room_id
        self.name = name
        self.host_id = host.player_id
        self.max_players = max(2, min(6, int(max_players)))
        self.table_layout = (
            table_layout if table_layout in ("NN_OP_N", "NN_OP_N_OP_N") else "NN_OP_N"
        )
        rs = int(round_seconds)
        self.round_seconds = 0 if rs <= 0 else max(15, min(300, rs))
        reps = int(replacement_seconds)
        self.replacement_seconds = 0 if reps <= 0 else max(5, min(120, reps))
        self.division_rule = division_rule if division_rule in ("exact", "round") else "exact"
        self.target_score = max(5, min(50, int(target_score)))
        self.replacement_order = (
            replacement_order if replacement_order in ("loser_last", "winner_last") else "loser_last"
        )
        self.live_preview = bool(live_preview)

        self.phase: str = "LOBBY"  # LOBBY | SOLVING | CYCLING | REPLACING | GAME_OVER
        self.players: list[RoomPlayer] = [host]
        self.round_number: int = 0
        self.round_deadline: float | None = None
        self.target: int | None = None

        self.rng = random.Random()
        self._card_seq = 0
        self._bot_seq = 0
        self.num_deck: Deck | None = None
        self.op_deck: Deck | None = None
        self.table: Table | None = None

        # Replacement phase state: list of (player_id, replacements_remaining)
        self.replacement_queue: list[tuple[str, int]] = []
        self.replacement_deadline: float | None = None
        self.pending_draw_card: CardItem | None = None
        self.winner_ids: list[str] = []
        self.stats_recorded: bool = False
        self.activity_log: list[str] = [f"{host.name} created the room."]

        self.abandoned: bool = False
        self.last_activity: float = time.time()
        self.subscribers: list[queue.Queue] = []

    def _next_card_id(self, prefix: str) -> str:
        self._card_seq += 1
        return f"{prefix}_{self._card_seq}"

    def _log(self, msg: str):
        self.last_activity = time.time()
        self.activity_log.append(msg)
        if len(self.activity_log) > 30:
            self.activity_log = self.activity_log[-30:]

    def get_player(self, player_id: str) -> RoomPlayer | None:
        for p in self.players:
            if p.player_id == player_id:
                return p
        return None

    def _make_card_deck(self) -> tuple[Deck, Deck]:
        nums = [
            CardItem(self._next_card_id("n"), "N", d)
            for d in range(10)
            for _ in range(6)
        ]
        ops = [
            CardItem(self._next_card_id("o"), "OP", op)
            for op, cnt in DEFAULT_OP_DECK_COUNTS.items()
            for _ in range(cnt)
        ]
        return Deck(nums, self.rng), Deck(ops, self.rng)

    def _reclaim_table(self, card_type: str) -> list[CardItem]:
        if not self.table:
            return []
        return self.table.reclaim_buried(card_type)

    def _refill_player(self, p: RoomPlayer):
        n_count = sum(1 for c in p.hand if c.card_type == "N")
        o_count = sum(1 for c in p.hand if c.card_type == "OP")
        while n_count < 4:
            card = self.num_deck.draw(lambda: self._reclaim_table("N"))
            if card is None:
                break
            p.hand.append(card)
            n_count += 1
        while o_count < 2:
            card = self.op_deck.draw(lambda: self._reclaim_table("OP"))
            if card is None:
                break
            p.hand.append(card)
            o_count += 1

    def _table_eval(
        self, override_idx: int | None = None, override_card: CardItem | None = None
    ) -> int | None:
        if not self.table:
            return None
        cards = [st[-1].value for st in self.table.stacks]
        if override_idx is not None and override_card is not None:
            cards[override_idx] = override_card.value

        if self.table_layout == "NN_OP_N":
            operands = [cards[0] * 10 + cards[1], cards[3]]
            ops = [cards[2]]
        elif self.table_layout == "NN_OP_N_OP_N":
            operands = [cards[0] * 10 + cards[1], cards[3], cards[5]]
            ops = [cards[2], cards[4]]
        else:
            operands = [cards[0], cards[2]]
            ops = [cards[1]]
        return evaluate_bodmas(operands, ops, self.division_rule)

    def _init_table(self) -> int:
        self.table = Table(self.table_layout)
        for _ in range(200):
            for idx, st in enumerate(self.table.stacks):
                if st:
                    if self.table.slot_types[idx] == "N":
                        self.num_deck.discard_many(st)
                    else:
                        self.op_deck.discard_many(st)
                    st.clear()
            for idx, stype in enumerate(self.table.slot_types):
                card = (
                    self.num_deck.draw()
                    if stype == "N"
                    else self.op_deck.draw()
                )
                if card is None:
                    raise RuntimeError("Deck exhausted during initial table deal")
                self.table.stacks[idx].append(card)
            val = self._table_eval()
            if val is not None:
                return val
        raise RuntimeError("Failed to initialize valid table")

    def _solver_for_bot(self, skill: str) -> BODMASSolver:
        sc = SKILL_CONFIGS.get(skill, SKILL_CONFIGS["casual"])
        return BODMASSolver(
            division_rule=self.division_rule,
            max_ops=sc["max_ops"],
            max_digits_per_operand=sc["max_digits"],
            stop_on_exact=True,
        )

    def _bot_solve_round(self, p: RoomPlayer):
        solver = self._solver_for_bot(p.skill or "casual")
        nums = [c.value for c in p.hand if c.card_type == "N"]
        ops = [c.value for c in p.hand if c.card_type == "OP"]
        sol = solver.solve(nums, ops, self.target)
        p.submitted = True
        if sol is None:
            p.submission_cards = []
            p.submission_equation = "Passed"
            p.submission_value = None
            p.submission_distance = None
            return

        # Map used values back to exact CardItems in hand
        avail_n = [c for c in p.hand if c.card_type == "N"]
        avail_o = [c for c in p.hand if c.card_type == "OP"]
        used_cards: list[CardItem] = []

        def take_n(val: int) -> CardItem | None:
            for idx, c in enumerate(avail_n):
                if c.value == val:
                    return avail_n.pop(idx)
            return None  # pragma: no cover

        def take_o(val: str) -> CardItem | None:
            for idx, c in enumerate(avail_o):
                if c.value == val:
                    return avail_o.pop(idx)
            return None  # pragma: no cover

        # Reconstruct card order from operands and ops
        for idx, operand in enumerate(sol.operands):
            for ch in str(operand):
                ci = take_n(int(ch))
                if ci:
                    used_cards.append(ci)
            if idx < len(sol.ops):
                co = take_o(sol.ops[idx])
                if co:
                    used_cards.append(co)

        p.submission_cards = used_cards
        val, eq_str, _ = parse_and_evaluate_cards(used_cards, self.division_rule)
        p.submission_value = val
        p.submission_equation = eq_str or sol.equation
        p.submission_distance = abs(val - self.target) if val is not None else None

    def start_game(self):
        if len(self.players) < 2:
            raise ValueError("Need at least 2 players to start.")
        self.num_deck, self.op_deck = self._make_card_deck()
        self.round_number = 0
        self.winner_ids = []
        self.stats_recorded = False
        self.replacement_deadline = None
        for p in self.players:
            p.score = 0
            p.hand = []
            p.last_round_points = 0
            self._refill_player(p)
        self.target = self._init_table()
        self._log("Game started!")
        self._start_solving_round()

    def _start_solving_round(self):
        self.round_number += 1
        self.phase = "SOLVING"
        self.round_deadline = (
            time.time() + self.round_seconds if self.round_seconds > 0 else None
        )
        self.pending_draw_card = None
        for p in self.players:
            p.submitted = False
            p.submission_cards = []
            p.submission_equation = None
            p.submission_value = None
            p.submission_distance = None
            p.last_round_points = 0
            p.used_full_hand = False
            p.full_hand_delta = 0
            p.timed_out = False
            p.cycled_ready = False
        # Bots compute their solutions immediately (kept hidden until round resolves)
        for p in self.players:
            if p.is_bot:
                self._bot_solve_round(p)
        self._log(f"Round {self.round_number} started — Target is {self.target}!")

    def submit_human_equation(self, player_id: str, card_ids: list[str], pass_turn: bool = False):
        if self.phase != "SOLVING":
            raise ValueError("Not currently in the solving phase.")
        p = self.get_player(player_id)
        if not p or p.is_bot:
            raise ValueError("Player not found.")
        if p.submitted:
            raise ValueError("You have already locked in for this round.")

        if pass_turn or not card_ids:
            p.submitted = True
            p.submission_cards = []
            p.submission_equation = "Passed"
            p.submission_value = None
            p.submission_distance = None
            self._log(f"{p.name} locked in.")
        else:
            hand_map = {c.card_id: c for c in p.hand}
            if len(set(card_ids)) != len(card_ids):
                raise ValueError("Duplicate card used in equation.")
            chosen: list[CardItem] = []
            for cid in card_ids:
                if cid not in hand_map:
                    raise ValueError("Card not found in your hand.")
                chosen.append(hand_map[cid])

            val, eq_str, err = parse_and_evaluate_cards(chosen, self.division_rule)
            if err:
                raise ValueError(err)

            p.submitted = True
            p.submission_cards = chosen
            p.submission_value = val
            p.submission_equation = eq_str
            p.submission_distance = abs(val - self.target)
            self._log(f"{p.name} locked in.")

        if all(pl.submitted for pl in self.players):
            self.resolve_round()

    def resolve_round(self, user_store: UserStore | None = None):
        if self.phase != "SOLVING":
            return
        self.round_deadline = None

        # Any unsubmitted humans ran out of time -> -1 pt penalty (floored at 0)
        for p in self.players:
            if not p.submitted:
                p.submitted = True
                p.timed_out = True
                p.submission_cards = []
                p.submission_equation = "Time Up"
                p.submission_value = None
                p.submission_distance = None
                p.score = max(0, p.score - 1)
                p.last_round_points -= 1
                self._log(f"{p.name} ran out of time (−1 pt)!")

        valid_dists = sorted(
            set(p.submission_distance for p in self.players if p.submission_distance is not None)
        )
        round_winners = set()
        if valid_dists:
            best_d = valid_dists[0]
            if best_d == 0:
                for p in self.players:
                    if p.submission_distance == 0:
                        p.score += 3
                        p.last_round_points = 3
                        round_winners.add(p.player_id)
                winners_str = ", ".join(p.name for p in self.players if p.player_id in round_winners)
                self._log(f"Exact match (+3 pts): {winners_str}!")
            else:
                for p in self.players:
                    if p.submission_distance == best_d:
                        p.score += 1
                        p.last_round_points = 1
                        round_winners.add(p.player_id)
                winners_str = ", ".join(p.name for p in self.players if p.player_id in round_winners)
                self._log(f"Closest (+1 pt, off by {best_d}): {winners_str}!")
        else:
            self._log("No valid equations this round.")

        # Full-Hand ("All-In") Bonus (+1 if won round) / Penalty (-1 floored at 0 if missed)
        for p in self.players:
            if p.hand and len(p.submission_cards) == len(p.hand) and p.submission_value is not None:
                p.used_full_hand = True
                if p.player_id in round_winners:
                    p.score += 1
                    p.last_round_points += 1
                    p.full_hand_delta = 1
                    self._log(f"{p.name} used their full hand and won (+1 All-In bonus)!")
                else:
                    p.score = max(0, p.score - 1)
                    p.last_round_points -= 1
                    p.full_hand_delta = -1
                    self._log(f"{p.name} went All-In with a full hand and missed (−1 pt)!")

        # Check win condition
        max_sc = max(p.score for p in self.players)
        if max_sc >= self.target_score:
            self.phase = "GAME_OVER"
            self.replacement_deadline = None
            self.winner_ids = [p.player_id for p in self.players if p.score == max_sc]
            w_names = ", ".join(p.name for p in self.players if p.player_id in self.winner_ids)
            self._log(f"Game Over! Winner: {w_names} ({max_sc} pts)!")
            if user_store and not self.stats_recorded:
                self.stats_recorded = True
                for p in self.players:
                    if p.user_id is not None:
                        user_store.record_game_result(p.user_id, p.player_id in self.winner_ids)
            return

        # Discard used cards from every player's hand before CYCLING phase
        for p in self.players:
            used_ids = {c.card_id for c in p.submission_cards}
            remaining = []
            for c in p.hand:
                if c.card_id in used_ids:
                    if c.card_type == "N":
                        self.num_deck.discard(c)
                    else:
                        self.op_deck.discard(c)
                else:
                    remaining.append(c)
            p.hand = remaining

        # Move to CYCLING phase (humans can optionally discard up to 1N + 1O and refill)
        self.phase = "CYCLING"
        for p in self.players:
            if p.is_bot:
                self._bot_cycle_and_refill(p)
                p.cycled_ready = True

        if all(p.cycled_ready for p in self.players):
            self._begin_replacement_phase()

    def _bot_cycle_and_refill(self, p: RoomPlayer):
        # Discard 0 if held, or '/' if held
        for c in list(p.hand):
            if c.card_type == "N" and c.value == 0:
                p.hand.remove(c)
                self.num_deck.discard(c)
                break
        for c in list(p.hand):
            if c.card_type == "OP" and c.value == "/":
                p.hand.remove(c)
                self.op_deck.discard(c)
                break
        self._refill_player(p)

    def submit_human_cycle(self, player_id: str, discard_card_ids: list[str]):
        if self.phase != "CYCLING":
            raise ValueError("Not currently in the hand refresh phase.")
        p = self.get_player(player_id)
        if not p or p.is_bot:
            raise ValueError("Player not found.")
        if p.cycled_ready:
            return

        hand_map = {c.card_id: c for c in p.hand}
        n_disc = 0
        o_disc = 0
        to_discard: list[CardItem] = []
        for cid in set(discard_card_ids):
            if cid not in hand_map:
                raise ValueError("Discard card not in remaining hand.")
            c = hand_map[cid]
            if c.card_type == "N":
                n_disc += 1
            else:
                o_disc += 1
            to_discard.append(c)

        if n_disc > 1 or o_disc > 1:
            raise ValueError("You may discard at most 1 Number card and 1 Operator card.")

        for c in to_discard:
            p.hand.remove(c)
            if c.card_type == "N":
                self.num_deck.discard(c)
            else:
                self.op_deck.discard(c)

        self._refill_player(p)
        p.cycled_ready = True

        if all(pl.cycled_ready for pl in self.players):
            self._begin_replacement_phase()

    def _begin_replacement_phase(self):
        self.phase = "REPLACING"
        self.pending_draw_card = None

        def dist_key(p: RoomPlayer) -> int:
            return p.submission_distance if p.submission_distance is not None else 10**9

        ordered = list(self.players)
        self.rng.shuffle(ordered)
        if self.replacement_order == "loser_last":
            ordered.sort(key=lambda p: dist_key(p))
        else:
            ordered.sort(key=lambda p: -dist_key(p))

        self.replacement_queue = []
        for p in ordered:
            hit_exact = p.submission_distance == 0
            count = 1 if len(self.players) >= 5 else (2 if hit_exact else 1)
            self.replacement_queue.append((p.player_id, count))

        self._advance_bot_replacements()

    def _advance_bot_replacements(self):
        """Automatically execute any consecutive bot turns at the front of replacement_queue."""
        while self.replacement_queue:
            pid, rem = self.replacement_queue[0]
            p = self.get_player(pid)
            if not p or not p.is_bot:
                # Human player's turn -> start replacement timer (or None if unlimited)
                self.replacement_deadline = (
                    time.time() + self.replacement_seconds
                    if self.replacement_seconds > 0
                    else None
                )
                return

            self._bot_do_one_replacement(p)
            if rem > 1:
                self.replacement_queue[0] = (pid, rem - 1)
            else:
                self.replacement_queue.pop(0)

        # All replacements done -> start next round!
        self.replacement_deadline = None
        new_t = self._table_eval()
        if new_t is None:
            new_t = self._init_table()
        self.target = new_t
        self._start_solving_round()

    def _bot_do_one_replacement(self, p: RoomPlayer):
        top_vals = [st[-1].value for st in self.table.stacks]
        pile_type = "OP" if ("/" in top_vals and self.rng.random() < 0.55) else (
            "OP" if self.rng.random() < 0.30 else "N"
        )
        deck = self.num_deck if pile_type == "N" else self.op_deck
        slots = self.table.indices_for_type(pile_type)
        solver = self._solver_for_bot(p.skill or "casual")
        p_nums = [c.value for c in p.hand if c.card_type == "N"]
        p_ops = [c.value for c in p.hand if c.card_type == "OP"]

        for _ in range(8):
            card = deck.draw(lambda: self._reclaim_table(pile_type))
            if card is None:
                return
            valid_slots = []
            for sidx in slots:
                nt = self._table_eval(sidx, card)
                if nt is not None:
                    valid_slots.append((sidx, nt))
            if not valid_slots:
                deck.discard(card)
                continue

            best_slot = valid_slots[0][0]
            best_dist = 10**9
            for sidx, nt in valid_slots:
                sol = solver.solve(p_nums, p_ops, nt)
                d = sol.distance if sol is not None else 10**9
                if d < best_dist:
                    best_dist = d
                    best_slot = sidx
                    if d == 0:
                        break
            self.table.cover_slot(best_slot, card)
            new_t = self._table_eval()
            if new_t is not None:
                self.target = new_t
            op_pretty = {"+": "+", "-": "−", "*": "×", "/": "÷"}
            disp = op_pretty.get(card.value, str(card.value))
            self._log(f"{p.name} placed [{disp}] on table slot {best_slot + 1} (Target → {self.target}).")
            return

    def human_draw_replacement(self, player_id: str, pile_type: str) -> CardItem:
        if self.phase != "REPLACING" or not self.replacement_queue:
            raise ValueError("Not currently in the table replacement phase.")
        curr_pid, _ = self.replacement_queue[0]
        if curr_pid != player_id:
            raise ValueError("It is not your turn to replace a table card.")
        if self.pending_draw_card is not None:
            return self.pending_draw_card
        if pile_type not in ("N", "OP"):
            raise ValueError("Choose 'N' (Number) or 'OP' (Operator).")

        deck = self.num_deck if pile_type == "N" else self.op_deck
        slots = self.table.indices_for_type(pile_type)

        for _ in range(12):
            card = deck.draw(lambda: self._reclaim_table(pile_type))
            if card is None:
                raise ValueError("Deck is empty.")
            # Ensure at least one legal slot exists
            if any(self._table_eval(sidx, card) is not None for sidx in slots):
                self.pending_draw_card = card
                return card
            deck.discard(card)

        raise ValueError("Could not draw a card with a legal table placement.")

    def human_place_replacement(self, player_id: str, slot_index: int):
        if self.phase != "REPLACING" or not self.replacement_queue:
            raise ValueError("Not currently in the table replacement phase.")
        curr_pid, rem = self.replacement_queue[0]
        if curr_pid != player_id:
            raise ValueError("It is not your turn to replace a table card.")
        if self.pending_draw_card is None:
            raise ValueError("Draw a Number or Operator card first.")

        card = self.pending_draw_card
        if not (0 <= slot_index < len(self.table.slot_types)):
            raise ValueError("Invalid table slot.")
        if self.table.slot_types[slot_index] != card.card_type:
            raise ValueError("You must cover a matching card type (Number over Number, Op over Op).")
        if self._table_eval(slot_index, card) is None:
            raise ValueError("That placement creates an invalid division on the table—pick another slot.")

        self.table.cover_slot(slot_index, card)
        self.pending_draw_card = None
        new_t = self._table_eval()
        if new_t is not None:
            self.target = new_t
        p = self.get_player(player_id)
        op_pretty = {"+": "+", "-": "−", "*": "×", "/": "÷"}
        disp = op_pretty.get(card.value, str(card.value))
        self._log(f"{p.name} placed [{disp}] on table slot {slot_index + 1} (Target → {self.target}).")

        if rem > 1:
            self.replacement_queue[0] = (curr_pid, rem - 1)
        else:
            self.replacement_queue.pop(0)

        self._advance_bot_replacements()

    def auto_place_timed_out_replacement(self):
        """If the active human replacer runs out of their 15s timer, randomly place a card."""
        if self.phase != "REPLACING" or not self.replacement_queue:
            return
        curr_pid, rem = self.replacement_queue[0]
        p = self.get_player(curr_pid)
        op_pretty = {"+": "+", "-": "−", "*": "×", "/": "÷"}

        card = self.pending_draw_card
        placed = False

        if card is not None:
            slots = self.table.indices_for_type(card.card_type)
            legal = [s for s in slots if self._table_eval(s, card) is not None]
            if legal:
                chosen_slot = self.rng.choice(legal)
                self.table.cover_slot(chosen_slot, card)
                self.pending_draw_card = None
                new_t = self._table_eval()
                if new_t is not None:
                    self.target = new_t
                disp = op_pretty.get(card.value, str(card.value))
                self._log(
                    f"{p.name if p else 'Player'} timed out — [{disp}] placed randomly on slot {chosen_slot + 1} (Target → {self.target})."
                )
                placed = True
            else:
                # Discard unplaceable card and fall through to fresh random draw
                if card.card_type == "N":
                    self.num_deck.discard(card)
                else:
                    self.op_deck.discard(card)
                self.pending_draw_card = None

        if not placed:
            pile_order = ["N", "OP"]
            self.rng.shuffle(pile_order)
            for pile_type in pile_order:
                deck = self.num_deck if pile_type == "N" else self.op_deck
                slots = self.table.indices_for_type(pile_type)
                for _ in range(10):
                    c = deck.draw(lambda pt=pile_type: self._reclaim_table(pt))
                    if c is None:
                        break
                    legal = [s for s in slots if self._table_eval(s, c) is not None]
                    if legal:
                        chosen_slot = self.rng.choice(legal)
                        self.table.cover_slot(chosen_slot, c)
                        new_t = self._table_eval()
                        if new_t is not None:
                            self.target = new_t
                        disp = op_pretty.get(c.value, str(c.value))
                        self._log(
                            f"{p.name if p else 'Player'} timed out — [{disp}] placed randomly on slot {chosen_slot + 1} (Target → {self.target})."
                        )
                        placed = True
                        break
                    deck.discard(c)
                if placed:
                    break

        if rem > 1:
            self.replacement_queue[0] = (curr_pid, rem - 1)
        else:
            self.replacement_queue.pop(0)

        self._advance_bot_replacements()

    def to_state_for_player(self, viewer_id: str) -> dict:
        now = time.time()
        if self.phase == "SOLVING" and self.round_deadline is not None:
            time_left = max(0.0, self.round_deadline - now)
        elif self.phase == "REPLACING" and self.replacement_deadline is not None:
            time_left = max(0.0, self.replacement_deadline - now)
        else:
            time_left = None
        table_slots = []
        if self.table:
            for idx, st in enumerate(self.table.stacks):
                top: CardItem = st[-1]
                legal_for_pending = False
                if (
                    self.pending_draw_card is not None
                    and self.replacement_queue
                    and self.replacement_queue[0][0] == viewer_id
                    and self.table.slot_types[idx] == self.pending_draw_card.card_type
                ):
                    legal_for_pending = self._table_eval(idx, self.pending_draw_card) is not None
                table_slots.append(
                    {
                        "index": idx,
                        "type": self.table.slot_types[idx],
                        "card": top.to_dict(),
                        "stack_depth": len(st),
                        "legal_target": legal_for_pending,
                    }
                )

        reveal_equations = self.phase in ("CYCLING", "REPLACING", "GAME_OVER")
        players_view = []
        for p in self.players:
            is_self = p.player_id == viewer_id
            players_view.append(
                {
                    "player_id": p.player_id,
                    "name": p.name,
                    "is_bot": p.is_bot,
                    "skill": p.skill,
                    "skill_label": SKILL_CONFIGS[p.skill]["label"] if p.skill else "Human",
                    "score": p.score,
                    "submitted": p.submitted,
                    "cycled_ready": p.cycled_ready,
                    "last_round_points": p.last_round_points,
                    "used_full_hand": p.used_full_hand,
                    "full_hand_delta": p.full_hand_delta,
                    "timed_out": p.timed_out,
                    "equation": p.submission_equation if (reveal_equations or is_self) else None,
                    "value": p.submission_value if (reveal_equations or is_self) else None,
                    "distance": p.submission_distance if (reveal_equations or is_self) else None,
                    "hand": [c.to_dict() for c in p.hand] if is_self else None,
                    "hand_count": len(p.hand),
                }
            )

        active_replacer = self.replacement_queue[0][0] if self.replacement_queue else None
        active_replacements_left = self.replacement_queue[0][1] if self.replacement_queue else 0

        return {
            "room_id": self.room_id,
            "name": self.name,
            "host_id": self.host_id,
            "phase": self.phase,
            "round_number": self.round_number,
            "target": self.target,
            "time_left": round(time_left, 1) if time_left is not None else None,
            "round_seconds": self.round_seconds,
            "settings": {
                "max_players": self.max_players,
                "table_layout": self.table_layout,
                "round_seconds": self.round_seconds,
                "replacement_seconds": self.replacement_seconds,
                "division_rule": self.division_rule,
                "target_score": self.target_score,
                "replacement_order": self.replacement_order,
                "live_preview": self.live_preview,
            },
            "table_slots": table_slots,
            "players": players_view,
            "viewer_id": viewer_id,
            "active_replacer": active_replacer,
            "active_replacements_left": active_replacements_left,
            "pending_draw_card": (
                self.pending_draw_card.to_dict()
                if self.pending_draw_card is not None
                else None
            ),
            "winner_ids": self.winner_ids,
            "activity_log": self.activity_log[-10:],
            "decks": {
                "num_left": len(self.num_deck.draw_pile) if self.num_deck else 60,
                "op_left": len(self.op_deck.draw_pile) if self.op_deck else 44,
            },
        }


class RoomManager:
    """Manages all active rooms, SSE broadcasts, and countdown clock expirations."""

    MAX_ROOMS = 50
    IDLE_ROOM_TTL_SECONDS = 2 * 60 * 60  # 2 hours

    def __init__(self, user_store: UserStore):
        self.user_store = user_store
        self.rooms: dict[str, GameRoom] = {}
        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._ticker = threading.Thread(target=self._tick_loop, daemon=True)
        self._ticker.start()

    def stop(self):
        self._stop_event.set()

    def _prune_idle_rooms(self, now: float):
        expired = [
            rid
            for rid, r in self.rooms.items()
            if (now - r.last_activity) > self.IDLE_ROOM_TTL_SECONDS
        ]
        for rid in expired:
            room = self.rooms.pop(rid, None)
            if room:
                room.abandoned = True
                self._broadcast(room)

    def _tick_loop(self):
        while not self._stop_event.is_set():
            time.sleep(0.5)
            now = time.time()
            with self._lock:
                self._prune_idle_rooms(now)
                for room in list(self.rooms.values()):
                    if (
                        room.phase == "SOLVING"
                        and room.round_deadline is not None
                        and now >= room.round_deadline
                    ):
                        room.resolve_round(self.user_store)
                        self._broadcast(room)
                    elif (
                        room.phase == "REPLACING"
                        and room.replacement_deadline is not None
                        and now >= room.replacement_deadline
                    ):
                        room.auto_place_timed_out_replacement()
                        self._broadcast(room)

    def _broadcast(self, room: GameRoom):
        dead = []
        for q in room.subscribers:
            try:
                q.put_nowait("update")
            except queue.Full:
                dead.append(q)
        for q in dead:
            if q in room.subscribers:
                room.subscribers.remove(q)

    def subscribe(self, room_id: str) -> queue.Queue:
        with self._lock:
            room = self.rooms.get(room_id)
            if not room:
                raise ValueError("Room not found.")
            q: queue.Queue = queue.Queue(maxsize=20)
            room.subscribers.append(q)
            return q

    def unsubscribe(self, room_id: str, q: queue.Queue):
        with self._lock:
            room = self.rooms.get(room_id)
            if room and q in room.subscribers:
                room.subscribers.remove(q)

    def list_rooms(self) -> list[dict]:
        with self._lock:
            return [
                {
                    "room_id": r.room_id,
                    "name": r.name,
                    "phase": r.phase,
                    "player_count": len(r.players),
                    "max_players": r.max_players,
                    "table_layout": r.table_layout,
                    "round_seconds": r.round_seconds,
                    "target_score": r.target_score,
                    "host_id": r.host_id,
                    "host_name": (
                        r.get_player(r.host_id).name if r.get_player(r.host_id) else "Host"
                    ),
                }
                for r in self.rooms.values()
            ]

    def create_room(self, user: dict, payload: dict) -> GameRoom:
        with self._lock:
            self._prune_idle_rooms(time.time())
            if len(self.rooms) >= self.MAX_ROOMS:
                raise ValueError("Server room limit reached. Please try again later.")
            room_id = secrets.token_hex(3).upper()
            host = RoomPlayer(
                player_id=f"u_{user['id']}",
                user_id=user["id"],
                name=user["display_name"],
                is_bot=False,
            )
            room = GameRoom(
                room_id=room_id,
                name=(payload.get("name") or f"{user['display_name']}'s Table").strip()[:40],
                host=host,
                max_players=payload.get("max_players", 4),
                table_layout=payload.get("table_layout", "NN_OP_N"),
                round_seconds=payload.get("round_seconds", 60),
                replacement_seconds=payload.get("replacement_seconds", 30),
                division_rule=payload.get("division_rule", "exact"),
                target_score=payload.get("target_score", 15),
                replacement_order=payload.get("replacement_order", "loser_last"),
                live_preview=payload.get("live_preview", False),
            )
            self.rooms[room_id] = room
            return room

    def join_room(self, room_id: str, user: dict) -> GameRoom:
        with self._lock:
            room = self.rooms.get(room_id)
            if not room:
                raise ValueError("Room not found.")
            pid = f"u_{user['id']}"
            if room.get_player(pid):
                return room
            if room.phase != "LOBBY":
                raise ValueError("Game is already in progress.")
            if len(room.players) >= room.max_players:
                raise ValueError("Room is full.")
            room.players.append(
                RoomPlayer(
                    player_id=pid,
                    user_id=user["id"],
                    name=user["display_name"],
                    is_bot=False,
                )
            )
            room._log(f"{user['display_name']} joined the room.")
            self._broadcast(room)
            return room

    def add_bot(self, room_id: str, user: dict, skill: str = "casual") -> GameRoom:
        with self._lock:
            room = self.rooms.get(room_id)
            if not room:
                raise ValueError("Room not found.")
            if room.host_id != f"u_{user['id']}":
                raise ValueError("Only the room host can add computer players.")
            if room.phase != "LOBBY":
                raise ValueError("Can only add bots in the lobby.")
            if len(room.players) >= room.max_players:
                raise ValueError("Room is already full.")
            if skill not in SKILL_CONFIGS:
                raise ValueError(f"Unknown skill level: {skill}")

            room._bot_seq += 1
            used_names = {p.name for p in room.players}
            base_name = next((n for n in BOT_NAMES if f"Bot {n}" not in used_names), f"CPU {room._bot_seq}")
            bot_name = f"Bot {base_name}" if not base_name.startswith("CPU") else base_name
            bot = RoomPlayer(
                player_id=f"bot_{room._bot_seq}",
                user_id=None,
                name=bot_name,
                is_bot=True,
                skill=skill,
            )
            room.players.append(bot)
            room._log(f"Added {bot_name} ({SKILL_CONFIGS[skill]['label']}).")
            self._broadcast(room)
            return room

    def remove_bot(self, room_id: str, user: dict, bot_id: str) -> GameRoom:
        with self._lock:
            room = self.rooms.get(room_id)
            if not room:
                raise ValueError("Room not found.")
            if room.host_id != f"u_{user['id']}":
                raise ValueError("Only the host can remove bots.")
            if room.phase != "LOBBY":
                raise ValueError("Can only remove bots in the lobby.")
            room.players = [p for p in room.players if not (p.is_bot and p.player_id == bot_id)]
            self._broadcast(room)
            return room

    def start_game(self, room_id: str, user: dict) -> GameRoom:
        with self._lock:
            room = self.rooms.get(room_id)
            if not room:
                raise ValueError("Room not found.")
            if room.host_id != f"u_{user['id']}":
                raise ValueError("Only the host can start the game.")
            if room.phase not in ("LOBBY", "GAME_OVER"):
                raise ValueError("Game is already running.")
            room.start_game()
            self._broadcast(room)
            return room

    def back_to_lobby(self, room_id: str, user: dict) -> GameRoom:
        with self._lock:
            room = self.rooms.get(room_id)
            if not room:
                raise ValueError("Room not found.")
            if room.host_id != f"u_{user['id']}":
                raise ValueError("Only the host can return the room to lobby.")
            room.phase = "LOBBY"
            room.round_deadline = None
            room.winner_ids = []
            room._log("Returned to lobby.")
            self._broadcast(room)
            return room

    def submit_equation(self, room_id: str, user: dict, card_ids: list[str], pass_turn: bool = False):
        with self._lock:
            room = self.rooms.get(room_id)
            if not room:
                raise ValueError("Room not found.")
            room.submit_human_equation(f"u_{user['id']}", card_ids, pass_turn=pass_turn)
            if room.phase == "GAME_OVER" and not room.stats_recorded:
                room.stats_recorded = True
                for p in room.players:
                    if p.user_id is not None:
                        self.user_store.record_game_result(p.user_id, p.player_id in room.winner_ids)
            self._broadcast(room)
            return room

    def submit_cycle(self, room_id: str, user: dict, discard_card_ids: list[str]):
        with self._lock:
            room = self.rooms.get(room_id)
            if not room:
                raise ValueError("Room not found.")
            room.submit_human_cycle(f"u_{user['id']}", discard_card_ids)
            self._broadcast(room)
            return room

    def draw_replacement(self, room_id: str, user: dict, pile_type: str):
        with self._lock:
            room = self.rooms.get(room_id)
            if not room:
                raise ValueError("Room not found.")
            room.human_draw_replacement(f"u_{user['id']}", pile_type)
            self._broadcast(room)
            return room

    def place_replacement(self, room_id: str, user: dict, slot_index: int):
        with self._lock:
            room = self.rooms.get(room_id)
            if not room:
                raise ValueError("Room not found.")
            room.human_place_replacement(f"u_{user['id']}", slot_index)
            self._broadcast(room)
            return room

    def abandon_room(self, room_id: str, user: dict) -> dict:
        """Abandon a room. If host abandons (or no humans remain), delete the room."""
        with self._lock:
            room = self.rooms.get(room_id)
            if not room:
                raise ValueError("Room not found.")
            pid = f"u_{user['id']}"
            is_host = room.host_id == pid

            if is_host:
                room.abandoned = True
                room._log(f"{user['display_name']} abandoned the room.")
                self._broadcast(room)
                del self.rooms[room_id]
                return {"abandoned": True, "room_deleted": True}

            p = room.get_player(pid)
            if not p:
                raise ValueError("You are not in this room.")

            if room.phase == "LOBBY":
                room.players = [pl for pl in room.players if pl.player_id != pid]
                room._log(f"{p.name} left the room.")
            else:
                # Convert departing human to a casual bot so remaining humans aren't blocked
                p.is_bot = True
                p.user_id = None
                p.skill = "casual"
                p.name = f"{p.name} (Bot)"
                room._log(f"{user['display_name']} abandoned the game (AI took over).")
                if room.phase == "SOLVING" and not p.submitted:
                    room._bot_solve_round(p)
                    if all(pl.submitted for pl in room.players):
                        room.resolve_round(self.user_store)
                elif room.phase == "CYCLING" and not p.cycled_ready:
                    room._bot_cycle_and_refill(p)
                    p.cycled_ready = True
                    if all(pl.cycled_ready for pl in room.players):
                        room._begin_replacement_phase()
                elif room.phase == "REPLACING":
                    room._advance_bot_replacements()

            remaining_humans = [pl for pl in room.players if not pl.is_bot]
            if not remaining_humans:
                room.abandoned = True
                self._broadcast(room)
                del self.rooms[room_id]
                return {"abandoned": True, "room_deleted": True}

            self._broadcast(room)
            return {"abandoned": True, "room_deleted": False}

    def get_room_state(self, room_id: str, user: dict) -> dict:
        with self._lock:
            room = self.rooms.get(room_id)
            if not room:
                raise ValueError("Room not found.")
            return room.to_state_for_player(f"u_{user['id']}")
