<p align="center">
  <img src="reports/assets/numup_logo.png" alt="NumUp Logo" width="220" />
</p>

<h1 align="center">NumUp</h1>

<p align="center">
  <strong>A fast-paced, simultaneous-play 2–6 player math card game for families, classrooms, and tabletop nights.</strong><br/>
  Includes a Monte Carlo game-balance simulator, interactive HTML balance reports, printable A4 card decks, a playtest rulebook, and a playable multiplayer Web UI with AI bots.
</p>

---

## About the Game

In **NumUp**, all players play simultaneously against a shared **Table Equation** (strict **BODMAS / PEMDAS**):

- **Fixed Hand**: Every player holds **4 Number cards (`0–9`)** and **2 Operation cards (`+`, `−`, `×`, `÷`)**.
- **Simultaneous Solve**: Build an equation from your hand (adjacent digits form compound numbers like `4` + `7` → `47`; at least 1 operator required; negative numbers allowed) to match—or come closest to—the Table's **Target** before the optional shared timer runs out.
- **Simple Tally Scoring + All-In Risk**: **Exact Match = 3 pts**, **Closest = 1 pt** (all tied players earn full points). Using your **entire hand** (all 6 cards) adds a push-your-luck twist: **+1 bonus pt** if you win the round, or **−1 pt** (floored at 0) if you miss! First to **15 points** wins (~9–10 rounds, 15–20 minutes across 2 to 6 players).
- **Hand Refresh & Catch-Up Table Mutation**: After scoring, optionally discard up to **1 unused Number** and **1 unused Operator** before refilling to `4N / 2O`. Players then draw and cover cards on the table—**furthest-from-target goes last** so trailing players get the final say on the next round's Target!

Read the full rules in **[RULEBOOK.md](RULEBOOK.md)** (or print the 2-page PDF-ready **[reports/rulebook.html](reports/rulebook.html)**).

---

## Printable Card Decks (A4, Guillotine-Ready)

All **104 cards** (60 Numbers: `6× 0–9` + 44 Operators: `14× +`, `14× −`, `10× ×`, `6× ÷`) are pre-generated in `reports/` with an exact **2:3 vertical aspect ratio**, `0 mm` shared cut lines, outer guillotine crop marks, `6`/`9` orientation underlines, and the **NumUp** watermark:

| Edition | File | Card Size | Grid | Pages (A4) | Best For |
|---|---|---|---|---|---|
| **Compact Playtest Deck** | [`reports/numup_cards_a4_compact.pdf`](reports/numup_cards_a4_compact.pdf) | `30 mm × 45 mm` | 5 × 6 (30/page) | 4 pages | Fast, paper-saving test decks |
| **Standard Playing Card Deck** | [`reports/numup_cards_a4_standard.pdf`](reports/numup_cards_a4_standard.pdf) | `60 mm × 90 mm` | 3 × 3 (9/page) | 12 pages | Full bridge/poker-scale cards |

*Tip: Print at **100% / Actual Size** on A4 cardstock and align your guillotine blade with the outer margin crop marks.*

---

## Installation & Quickstart

### Prerequisites
- **Python 3.10+** (no external packages required to run the online game or the balance simulator!)
- Optional: `pip install -r requirements.txt` (`reportlab`, `Pillow`) **only** if you want to regenerate the printable PDF card decks.

```bash
git clone https://github.com/hrabbit/numup.git
cd numup
```

---

### 1. Run the Online Multiplayer Web Game

Launch the zero-dependency HTTP + Server-Sent Events (SSE) game server:

```bash
python3 -m web.server --port 8080
```

Then open **`http://localhost:8080`** in your browser.

**Features:**
- **Player Registration & Sign-In** (persisted in local SQLite `web/numup.db`, automatically ignored by Git).
- **Room Creation & Lobby**: Configure 2–6 players, Standard (`NN op N`) or Advanced BODMAS (`NN op N op N`) table layouts, **Unlimited** or timed countdown clocks (`45s–120s`), exact/rounded division, target score, and catch-up vs. winner-last replacement order.
- **AI Opponents by Skill Level**: Fill any empty seats with **Novice (Kid)**, **Casual**, or **Expert (Adult)** bots.
- **Drag-and-Drop Table Play**: Drag cards from your hand into the Equation Builder, drag left/right to reorder, drag cards back to your hand, view your live BODMAS total in real time, optionally discard up to `1N / 1O` before refilling, and drag revealed replacement cards directly onto highlighted Table slots.

---

### 2. Run the Balance Simulator & Reports

The Monte Carlo simulator evaluates game pacing, exact-hit rates, mental-math target distributions, lead changes, mixed-skill win parity, and team modes across 2–6 players:

```bash
# Baseline sweep (table layouts, hand splits, division rules, scoring, team modes)
python3 -m simulation.sweep
python3 -m simulation.generate_report

# Round 2 tuning sweep (mid-range layouts NN_OP_N / NN_OP_N_OP_N, 2-6p scaling, mixed skill)
python3 -m simulation.sweep_v2
python3 -m simulation.generate_report_v2
```

To view the pre-generated interactive multipage HTML balance reports locally:

```bash
python3 -m http.server -d reports 8000
# Open http://localhost:8000/tuning_v2/index.html (or /baseline/index.html)
```

---

### 3. Regenerate Printable Card PDFs

```bash
pip install -r requirements.txt
python3 -m simulation.generate_cards_pdf
```

This rebuilds both `reports/numup_cards_a4_compact.pdf` and `reports/numup_cards_a4_standard.pdf`.

---

### 4. Run Linting & Tests (≥90% Coverage)

```bash
# Lint with ruff
ruff check simulation web

# Run all tests with >=90% coverage enforcement (configured in pyproject.toml)
coverage run -m unittest discover -v
coverage report
```

Runs both the BODMAS solver & 2–6 player simulation tests (`simulation/tests/test_engine.py`) and the end-to-end HTTP web server integration tests (`web/test_web.py`).

---

## Repository Structure

```text
numup/
├── DESIGN_SPEC.md                  # Consolidated ruleset & simulation KPI spec
├── RULEBOOK.md                     # Official Playtest Rulebook (Markdown)
├── LICENSE.md                      # GNU General Public License v3.0 (GPLv3)
├── requirements.txt                # Optional dependencies for PDF/asset generation
├── reports/
│   ├── assets/
│   │   ├── numup_logo.png          # Full-color transparent NumUp logo
│   │   └── numup_watermark.png     # Subtle card watermark asset
│   ├── numup_cards_a4_compact.pdf  # Printable 4-page A4 compact deck (30x45mm)
│   ├── numup_cards_a4_standard.pdf # Printable 12-page A4 standard deck (60x90mm)
│   ├── rulebook.html               # Printable 2-page HTML rulebook
│   ├── baseline/                   # Multipage HTML report (Baseline v1 sweep)
│   └── tuning_v2/                  # Multipage HTML report (Round 2 2-6p tuning)
├── simulation/
│   ├── solver.py                   # Strict BODMAS/PEMDAS solver with compound digits
│   ├── engine.py                   # 2-6 player FFA & Team simulation engine
│   ├── sweep.py / sweep_v2.py      # Monte Carlo parameter sweeps
│   ├── generate_report*.py         # Interactive Chart.js HTML report generators
│   ├── generate_cards_pdf.py       # ReportLab A4 PDF card deck generator
│   └── tests/test_engine.py        # Solver & game engine unit tests
└── web/
    ├── db.py                       # SQLite user registration & session auth
    ├── room_manager.py             # Real-time multiplayer room & AI bot engine
    ├── server.py                   # Stdlib HTTP + SSE multiplayer server
    ├── test_web.py                 # End-to-end HTTP integration tests
    └── static/                     # HTML, CSS, and drag-and-drop JS frontend
```

---

## License

This project is licensed under the **GNU General Public License v3.0 (GPLv3)** — see [LICENSE.md](LICENSE.md) for the full license text.
