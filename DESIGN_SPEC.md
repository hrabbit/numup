# NumUp — Game Design & Balancing Specification

## 1. Overview
**NumUp** is a simultaneous-play tabletop card-and-math game for **2 to 6 players** (with support for **team play** such as 2v2, 3v3, and 2v2v2). It is designed to work both as a fast-paced family game (~15–20 minutes) and as an educational aid that reinforces proper arithmetic habits.

- **No calculators allowed**; pen and paper are permitted.
- **Simple scoring**: Small integer points easily tracked with tokens or tally marks on a notepad.

---

## 2. Locked Core Rules

### 2.1 Components & Decks
- **Number Deck**: Digit cards `0–9` (quantities per digit to be tuned via simulation).
- **Operation Deck**: `+`, `-`, `*`, `/` to start with (quantities per operator to be tuned via simulation).
- **Discard & Reshuffle**: When a draw pile is exhausted, its discard pile (including any buried cards underneath the top visible layer on the table) is reshuffled to form a new draw pile.

### 2.2 Player Hands
- Every player maintains a fixed hand composition of **`N` Number cards** and **`O` Operation cards**.
- At the end of each round, players replenish each card type back up to `(N, O)`.

### 2.3 Round Flow
1. **Table Target**: The table displays an equation formed by Number and Operation cards. Its evaluated value (using strict **BODMAS/PEMDAS**) is the **Target** for the round.
2. **Simultaneous Solve**: All players play at once to construct an equation from their hand that produces a value as close as possible to the Target.
   - An optional **shared round timer** applies to everyone simultaneously to keep pace and equal pressure.
   - **Compound numbers**: Any number cards in hand may be concatenated to form multi-digit numbers (e.g., `1` and `2` → `1`, `2`, `12`, or `21`; multi-digit numbers cannot have a leading `0`).
   - **Minimum operator rule**: Every valid submission must include **at least 1 operation card** (pure concatenation without an operation is not allowed).
   - **Order of operations**: Strictly **BODMAS / PEMDAS**.
   - **Negative numbers**: Fully allowed both as table targets and as player results.
3. **Scoring**:
   - Exact matches earn a bonus score (**3 pts**); otherwise, the closest player(s) earn **1 pt**.
   - **Full-Hand ("All-In") Risk & Bonus**: Using every card in hand (`4N + 2O`) awards **+1 bonus point** if the player wins the round (Exact or Closest), or incurs a **−1 point penalty** (floored at `0`) if they do not win the round.
   - **Time-Up Penalty**: Failing to lock in an equation (or pass) before the round timer expires incurs a **−1 point penalty** (floored at `0`).
   - **Ties**: All tied players (exact or closest) receive the full points for that tier.
4. **Optional Hand Cycling & Replenishment**:
   - Players discard the cards used in their submitted equation.
   - Before drawing, each player may optionally discard up to **1 Number card and/or 1 Operation card** from their remaining hand.
   - All players draw back up to `N` Number cards and `O` Operation cards.
5. **Table Replacement**:
   - Players take turns replacing cards on the table to shape the next round's Target.
   - On their replacement action, a player chooses either the **Number pile** or the **Operation pile**, reveals the drawn card **face up**, may inspect their own hand, and places the card on top of any existing table card of the **same type** (number over number, operation over operation).
   - Players who act later in the replacement order have greater influence over the final equation, allowing them to try to align the next Target with their hand.

### 2.4 Pacing & Game End
- **Target Duration**: **15–20 minutes** (~8–12 rounds at ~1.5–2 minutes per round).
- Game ends when a player (or team) reaches the target score (calibrated via simulation to land in the 8–12 round window across 2–6 players).

---

## 3. Variables Under Investigation (Simulation Matrix)

| Dimension | Variants to Test |
|---|---|
| **Player Count** | `2, 3, 4, 5, 6` players (FFA) + Team modes (`2v2`, `3v3`, `2v2v2`) |
| **Table Layout** | `N Op N` (3 cards), `N Op N Op N` (5 cards), `NN Op NN` (5 cards) |
| **Hand Split `(N, O)`** | e.g., `(4, 2)`, `(5, 2)`, `(5, 3)`, `(6, 3)` |
| **Deck Composition** | Total number & operation cards and operator weights (e.g., fewer `/` cards) |
| **Division Rule** | `exact` (step-wise integer division), `round` (nearest int), `floor`; plus `/ 0` redraw/forbid rules |
| **Replacement Order** | `winner_last` (reward) vs. `loser_last` (catch-up) |
| **Replacement Scaling** | Fixed (`2` for exact, `1` for others) vs. scaled at 4–6 players |
| **Scoring Scheme** | Simple tally options: `(Exact=2, Closest=1)`, `(Exact=3, Closest=1)`, `(Exact=3, Closest=2, 2nd=1)` + target score (`10`, `12`, `15`) |
| **Team Play** | `shared_score` (individual hands, best-of-team vs. combined) vs. `partner_assist` (card sharing / pooled hands) |

---

## 4. Balance KPIs (Target Benchmarks for 2–6 Players)

1. **Exact-Match Rate**: ~25–50% of rounds have at least one exact match (exciting without feeling trivial or impossible).
2. **Game Length**: Average **8–12 rounds** across all player counts (`2–6`), with low variance (few 3-round blowouts or 25-round slogs).
3. **Win-Rate Parity / Anti-Snowball**: No runaway leader advantage; seat/turn order stays fair (~`1/P` win rate per player).
4. **Deck Sustainability**: 6-player games can deal, refill, cycle, and mutate the table smoothly without constant deck starvation.
5. **Mental-Math Accessibility**: Target values remain manageable without a calculator (tracking median & 95th-percentile `|target|` and division frequency).
