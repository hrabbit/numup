#!/usr/bin/env python3
"""Generate a multipage HTML report with interactive Chart.js visualizations
from NumUp simulation sweep JSON results.
"""

import json
from pathlib import Path

PAGES = [
    ("index.html", "Overview"),
    ("layouts.html", "Table Layouts"),
    ("hands_and_rules.html", "Hands & Rules"),
    ("scoring_and_teams.html", "Scoring & Teams"),
]

CSS = """\
:root {
  --bg: #0f172a;
  --surface: #1e293b;
  --surface-alt: #263348;
  --border: #334155;
  --text: #f1f5f9;
  --muted: #94a3b8;
  --accent: #38bdf8;
  --accent-2: #a78bfa;
  --green: #34d399;
  --amber: #fbbf24;
  --red: #f87171;
}

* { box-sizing: border-box; }

body {
  margin: 0;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
  background: var(--bg);
  color: var(--text);
  line-height: 1.6;
}

.topbar {
  position: sticky;
  top: 0;
  z-index: 20;
  background: rgba(15, 23, 42, 0.92);
  backdrop-filter: blur(8px);
  border-bottom: 1px solid var(--border);
}

.topbar-inner {
  max-width: 1180px;
  margin: 0 auto;
  padding: 0.85rem 1.5rem;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
}

.brand {
  display: flex;
  align-items: center;
  gap: 0.65rem;
  font-weight: 700;
  font-size: 1.05rem;
  color: var(--text);
  text-decoration: none;
}

.brand-badge {
  background: linear-gradient(135deg, var(--accent), var(--accent-2));
  color: #0f172a;
  font-weight: 800;
  font-size: 0.78rem;
  padding: 0.2rem 0.55rem;
  border-radius: 6px;
  letter-spacing: 0.04em;
}

nav {
  display: flex;
  flex-wrap: wrap;
  gap: 0.35rem;
}

nav a {
  color: var(--muted);
  text-decoration: none;
  padding: 0.45rem 0.85rem;
  border-radius: 8px;
  font-size: 0.9rem;
  font-weight: 500;
  transition: all 0.15s ease;
}

nav a:hover {
  color: var(--text);
  background: var(--surface);
}

nav a.active {
  color: #0f172a;
  background: var(--accent);
  font-weight: 600;
}

.container {
  max-width: 1180px;
  margin: 0 auto;
  padding: 2rem 1.5rem 3.5rem;
}

.hero {
  margin-bottom: 2rem;
}

.hero h1 {
  margin: 0 0 0.5rem;
  font-size: 1.9rem;
  letter-spacing: -0.02em;
}

.hero p {
  margin: 0;
  color: var(--muted);
  max-width: 780px;
}

.kpi-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 1rem;
  margin-bottom: 2rem;
}

.kpi-card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 1.15rem 1.25rem;
}

.kpi-label {
  font-size: 0.78rem;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--muted);
  margin-bottom: 0.35rem;
}

.kpi-value {
  font-size: 1.65rem;
  font-weight: 700;
  color: var(--text);
}

.kpi-sub {
  font-size: 0.84rem;
  color: var(--muted);
  margin-top: 0.25rem;
}

.kpi-card.good .kpi-value { color: var(--green); }
.kpi-card.warn .kpi-value { color: var(--amber); }
.kpi-card.alert .kpi-value { color: var(--red); }

.grid-2 {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(460px, 1fr));
  gap: 1.25rem;
  margin-bottom: 1.5rem;
}

.card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 1.25rem 1.4rem;
  margin-bottom: 1.25rem;
}

.grid-2 .card {
  margin-bottom: 0;
}

.card h2 {
  margin: 0 0 0.3rem;
  font-size: 1.15rem;
}

.card .subtitle {
  margin: 0 0 1rem;
  font-size: 0.88rem;
  color: var(--muted);
}

.chart-wrap {
  position: relative;
  height: 300px;
  width: 100%;
}

.callout {
  border-left: 4px solid var(--accent);
  background: var(--surface-alt);
  padding: 0.95rem 1.15rem;
  border-radius: 0 10px 10px 0;
  margin: 1rem 0 1.5rem;
  font-size: 0.94rem;
}

.callout.warn { border-left-color: var(--amber); }
.callout.good { border-left-color: var(--green); }
.callout.alert { border-left-color: var(--red); }

.callout strong { color: var(--text); }

table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.88rem;
}

th, td {
  padding: 0.65rem 0.75rem;
  border-bottom: 1px solid var(--border);
  text-align: right;
}

th:first-child, td:first-child {
  text-align: left;
}

th {
  color: var(--muted);
  font-weight: 600;
  font-size: 0.78rem;
  text-transform: uppercase;
  letter-spacing: 0.04em;
}

tr:hover td {
  background: rgba(56, 189, 248, 0.05);
}

.pill {
  display: inline-block;
  padding: 0.15rem 0.5rem;
  border-radius: 999px;
  font-size: 0.75rem;
  font-weight: 600;
}

.pill.good { background: rgba(52, 211, 153, 0.16); color: var(--green); }
.pill.warn { background: rgba(251, 191, 36, 0.16); color: var(--amber); }
.pill.alert { background: rgba(248, 113, 113, 0.16); color: var(--red); }

.page-links {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
  gap: 1rem;
  margin-top: 1.5rem;
}

.page-link-card {
  display: block;
  text-decoration: none;
  color: var(--text);
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 1.15rem 1.25rem;
  transition: border-color 0.15s ease, transform 0.15s ease;
}

.page-link-card:hover {
  border-color: var(--accent);
  transform: translateY(-2px);
}

.page-link-card h3 {
  margin: 0 0 0.35rem;
  font-size: 1.02rem;
  color: var(--accent);
}

.page-link-card p {
  margin: 0;
  font-size: 0.87rem;
  color: var(--muted);
}

.pager {
  display: flex;
  justify-content: space-between;
  margin-top: 2rem;
  padding-top: 1.25rem;
  border-top: 1px solid var(--border);
}

.pager a {
  color: var(--accent);
  text-decoration: none;
  font-weight: 600;
  font-size: 0.92rem;
}

.pager a:hover { text-decoration: underline; }

footer {
  text-align: center;
  color: var(--muted);
  font-size: 0.82rem;
  padding: 1.5rem;
  border-top: 1px solid var(--border);
}

@media (max-width: 640px) {
  .grid-2 { grid-template-columns: 1fr; }
}
"""


def render_shell(active_file: str, title: str, body_html: str, scripts_js: str = "") -> str:
    nav_links = "\n".join(
        f'<a href="{fname}" class="{"active" if fname == active_file else ""}">{label}</a>'
        for fname, label in PAGES
    )
    idx = [f for f, _ in PAGES].index(active_file)
    prev_link = (
        f'<a href="{PAGES[idx - 1][0]}">&larr; {PAGES[idx - 1][1]}</a>'
        if idx > 0
        else "<span></span>"
    )
    next_link = (
        f'<a href="{PAGES[idx + 1][0]}">{PAGES[idx + 1][1]} &rarr;</a>'
        if idx < len(PAGES) - 1
        else "<span></span>"
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>NumUp Balance Report — {title}</title>
  <link rel="stylesheet" href="styles.css" />
  <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.3/dist/chart.umd.min.js"></script>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <a class="brand" href="index.html">
        <span class="brand-badge">NUMUP</span>
        <span>2–6 Player Balance Simulation Report</span>
      </a>
      <nav>
        {nav_links}
      </nav>
    </div>
  </header>

  <main class="container">
    {body_html}
    <div class="pager">
      {prev_link}
      {next_link}
    </div>
  </main>

  <footer>
    NumUp Baseline Balance Report &bull; Generated from 30 simulated games per configuration (BODMAS Solver + 2–6p Engine)
  </footer>

  <script>
    if (window.Chart) {{
      Chart.defaults.color = '#cbd5e1';
      Chart.defaults.borderColor = '#334155';
      Chart.defaults.font.family = '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif';
    }}
    {scripts_js}
  </script>
</body>
</html>
"""


def make_table(rows: list[dict]) -> str:
    body = []
    for r in rows:
        exact_cls = "alert" if r["exact_round_pct"] >= 95 else ("warn" if r["exact_round_pct"] >= 80 else "good")
        rounds_cls = "good" if 7.5 <= r["avg_rounds"] <= 12.0 else ("warn" if r["avg_rounds"] >= 6.0 else "alert")
        body.append(
            f"<tr>"
            f"<td><strong>{r['label']}</strong></td>"
            f"<td><span class='pill {rounds_cls}'>{r['avg_rounds']:.1f} &plusmn; {r['std_rounds']:.1f}</span></td>"
            f"<td><span class='pill {exact_cls}'>{r['exact_round_pct']:.1f}%</span></td>"
            f"<td>{r['p50_abs_target']} / {r['p95_abs_target']}</td>"
            f"<td>{r['leader_changes']:.2f}</td>"
            f"<td>{r['avg_margin']:.1f}</td>"
            f"<td>{r['reshuffles']:.1f}</td>"
            f"<td>{r['starvations']}</td>"
            f"</tr>"
        )
    return (
        "<table><thead><tr>"
        "<th>Configuration</th><th>Rounds</th><th>Exact-Hit %</th>"
        "<th>|Target| p50 / p95</th><th>Lead Changes</th><th>Win Margin</th>"
        "<th>Reshuffles</th><th>Starvations</th>"
        "</tr></thead><tbody>"
        + "\n".join(body)
        + "</tbody></table>"
    )


def build_index_page(data: dict) -> str:
    body = """
    <section class="hero">
      <h1>Baseline Simulation Executive Summary</h1>
      <p>
        First multi-player Monte Carlo sweep of <strong>NumUp</strong> under the updated simultaneous-play rules
        (BODMAS/PEMDAS, compound digits, negatives allowed, &ge;1 operator required, optional hand cycling, and interactive table replacement).
        Target pacing: <strong>15–20 minutes (~8–12 rounds)</strong> across 2 to 6 players.
      </p>
    </section>

    <section class="kpi-grid">
      <div class="kpi-card alert">
        <div class="kpi-label">Exact-Hit Saturation (5N/3O)</div>
        <div class="kpi-value">95.7% – 100%</div>
        <div class="kpi-sub">On N_OP_N &amp; N_OP_N_OP_N; ends games in ~5 rounds with 0 lead changes</div>
      </div>
      <div class="kpi-card good">
        <div class="kpi-label">Best Baseline Pacing</div>
        <div class="kpi-value">6.8 – 8.1 Rounds</div>
        <div class="kpi-sub">4N / 2O hand with 3/1 &rarr; 15 (or 2/1 &rarr; 10); up to 1.27 lead changes</div>
      </div>
      <div class="kpi-card warn">
        <div class="kpi-label">NN_OP_NN Mental-Math Spike</div>
        <div class="kpi-value">p95 |T| = 2,546</div>
        <div class="kpi-sub">Drops exact rate to 73–88%, but NN &times; NN is too heavy without calculators</div>
      </div>
      <div class="kpi-card good">
        <div class="kpi-label">Deck Sustainability (2–6p)</div>
        <div class="kpi-value">0 Starvations</div>
        <div class="kpi-sub">60 Number + 44 Op cards with buried table card recycling across all runs</div>
      </div>
    </section>

    <div class="callout warn">
      <strong>Core Diagnostic:</strong> With <code>5N / 3O</code> hands against single-digit table layouts
      (median <code>|Target| = 5–9</code>), optimal BODMAS solving hits exact almost every round. Tightening the hand to
      <code>4N / 2O</code> immediately restores game length and lead changes—and introducing mid-range table layouts
      (<code>NN_OP_N</code>, <code>NN_OP_N_OP_N</code>) is the cleanest path to the 8–12 round sweet spot without four-digit multiplication.
    </div>

    <div class="card">
      <h2>Snapshot: Baseline Sweep Highlights Across Key Dimensions</h2>
      <p class="subtitle">Average rounds played vs. target window (8–12 rounds) for representative 4-player configurations</p>
      <div class="chart-wrap">
        <canvas id="overviewChart"></canvas>
      </div>
    </div>

    <div class="card">
      <h2>Recommended Next Tuning Sweep</h2>
      <ol>
        <li><strong>Mid-Range Table Layouts:</strong> Add <code>NN_OP_N</code> (e.g., <code>47 + 8 = 55</code>, <code>36 * 7 = 252</code>) and <code>NN_OP_N_OP_N</code> to push median targets into the 20–250 range without <code>NN &times; NN</code> blowups.</li>
        <li><strong>Tighter Hands:</strong> Sweep <code>3N/2O</code>, <code>4N/2O</code>, and <code>4N/1O</code> against mid-range layouts so <code>loser_last</code> vs. <code>winner_last</code> replacement strategies can meaningfully differentiate.</li>
        <li><strong>Human / Time-Bounded Solver Profiles:</strong> Compare optimal bots against 1-op / novice bots to mirror real 60–90s family play without calculators.</li>
        <li><strong>Refined Partner Assist:</strong> Replace full-hand pooling (which caused 99–100% exact hits) with a 1-card teammate borrow/swap mechanic.</li>
      </ol>
    </div>

    <section class="page-links">
      <a class="page-link-card" href="layouts.html">
        <h3>1. Table Layouts &amp; Target Complexity &rarr;</h3>
        <p>Compare N_OP_N, N_OP_N_OP_N, and NN_OP_NN across 2, 4, and 6 players on rounds, exact-hit rate, and mental-math target spikes.</p>
      </a>
      <a class="page-link-card" href="hands_and_rules.html">
        <h3>2. Hand Size, Replacements &amp; Division &rarr;</h3>
        <p>See how tightening hands from 5N/3O to 4N/2O transforms lead changes, plus replacement order/scaling and division rule results.</p>
      </a>
      <a class="page-link-card" href="scoring_and_teams.html">
        <h3>3. Scoring Scaling &amp; Team Modes &rarr;</h3>
        <p>Evaluate 2/1&rarr;10, 3/1&rarr;12, and 3/1&rarr;15 across 2–6 players, plus 2v2, 2v2v2, and 3v3 team modes.</p>
      </a>
    </section>
    """

    scripts = """
    new Chart(document.getElementById('overviewChart'), {
      type: 'bar',
      data: {
        labels: [
          'N_OP_N (5N/3O)',
          'N_OP_N_OP_N (5N/3O)',
          'NN_OP_NN (5N/3O)',
          'N_OP_N_OP_N (4N/2O)',
          '2/1->10 (4N/2O)',
          'shared_best (2v2)',
          'partner_assist (2v2)'
        ],
        datasets: [
          {
            label: 'Avg Rounds Played (4p)',
            data: [5.1, 5.2, 6.9, 7.6, 7.6, 6.0, 5.0],
            backgroundColor: ['#f87171', '#f87171', '#fbbf24', '#34d399', '#34d399', '#38bdf8', '#a78bfa'],
            borderRadius: 6
          },
          {
            label: 'Target Min (8 rounds)',
            data: [8, 8, 8, 8, 8, 8, 8],
            type: 'line',
            borderColor: '#34d399',
            borderDash: [6, 6],
            pointRadius: 0,
            borderWidth: 2
          }
        ]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: { beginAtZero: true, max: 12, title: { display: true, text: 'Rounds per Game' } }
        }
      }
    });
    """
    return render_shell("index.html", "Overview", body, scripts)


def build_layouts_page(data: dict) -> str:
    rows = data["sections"]["layouts"]
    by_layout = {
        layout: [r for r in rows if r["layout"] == layout]
        for layout in ("N_OP_N", "N_OP_N_OP_N", "NN_OP_NN")
    }

    body = f"""
    <section class="hero">
      <h1>Table Layouts &amp; Mental-Math Target Complexity</h1>
      <p>
        Comparing <code>N_OP_N</code> (3 cards), <code>N_OP_N_OP_N</code> (5 cards), and <code>NN_OP_NN</code> (5 cards, two 2-digit numbers)
        across 2, 4, and 6 players (baseline: <code>5N/3O</code> hand, <code>3/1 &rarr; 15</code> scoring).
      </p>
    </section>

    <div class="callout alert">
      <strong>Key Finding:</strong> Single-digit table layouts produce tiny targets (median <code>|T| = 5–9</code>), allowing 96–100% exact-hit rounds.
      Conversely, <code>NN_OP_NN</code> raises difficulty nicely (73–88% exact) but produces 95th-percentile targets up to <strong>2,546</strong>—too hard for no-calculator play.
    </div>

    <div class="grid-2">
      <div class="card">
        <h2>Exact-Hit Round Rate (%) by Layout &amp; Players</h2>
        <p class="subtitle">Target sweet spot: ~30–60% so exact matches feel earned</p>
        <div class="chart-wrap"><canvas id="layoutExactChart"></canvas></div>
      </div>
      <div class="card">
        <h2>Average Game Length (Rounds)</h2>
        <p class="subtitle">Target sweet spot: 8–12 rounds (15–20 min)</p>
        <div class="chart-wrap"><canvas id="layoutRoundsChart"></canvas></div>
      </div>
    </div>

    <div class="grid-2">
      <div class="card">
        <h2>Target Magnitude: Median vs. p95 (Log Scale)</h2>
        <p class="subtitle">Shows the mental-math ceiling of NN &times; NN vs. single-digit layouts</p>
        <div class="chart-wrap"><canvas id="layoutTargetChart"></canvas></div>
      </div>
      <div class="card">
        <h2>Lead Changes per Game</h2>
        <p class="subtitle">Zero lead changes on single-digit layouts at 4–6p due to 100% exact hits</p>
        <div class="chart-wrap"><canvas id="layoutLeadChart"></canvas></div>
      </div>
    </div>

    <div class="card">
      <h2>Full Layout Metrics Table</h2>
      {make_table(rows)}
    </div>
    """

    scripts = f"""
    const players = ['2 Players', '4 Players', '6 Players'];
    new Chart(document.getElementById('layoutExactChart'), {{
      type: 'bar',
      data: {{
        labels: players,
        datasets: [
          {{ label: 'N_OP_N', data: {[r['exact_round_pct'] for r in by_layout['N_OP_N']]}, backgroundColor: '#f87171', borderRadius: 5 }},
          {{ label: 'N_OP_N_OP_N', data: {[r['exact_round_pct'] for r in by_layout['N_OP_N_OP_N']]}, backgroundColor: '#fbbf24', borderRadius: 5 }},
          {{ label: 'NN_OP_NN', data: {[r['exact_round_pct'] for r in by_layout['NN_OP_NN']]}, backgroundColor: '#38bdf8', borderRadius: 5 }}
        ]
      }},
      options: {{ responsive: true, maintainAspectRatio: false, scales: {{ y: {{ min: 50, max: 105, title: {{ display: true, text: 'Exact-Hit Rounds (%)' }} }} }} }}
    }});

    new Chart(document.getElementById('layoutRoundsChart'), {{
      type: 'bar',
      data: {{
        labels: players,
        datasets: [
          {{ label: 'N_OP_N', data: {[r['avg_rounds'] for r in by_layout['N_OP_N']]}, backgroundColor: '#f87171', borderRadius: 5 }},
          {{ label: 'N_OP_N_OP_N', data: {[r['avg_rounds'] for r in by_layout['N_OP_N_OP_N']]}, backgroundColor: '#fbbf24', borderRadius: 5 }},
          {{ label: 'NN_OP_NN', data: {[r['avg_rounds'] for r in by_layout['NN_OP_NN']]}, backgroundColor: '#38bdf8', borderRadius: 5 }},
          {{ label: 'Target Min (8)', data: [8, 8, 8], type: 'line', borderColor: '#34d399', borderDash: [6, 6], pointRadius: 0 }}
        ]
      }},
      options: {{ responsive: true, maintainAspectRatio: false, scales: {{ y: {{ beginAtZero: true, max: 10, title: {{ display: true, text: 'Avg Rounds' }} }} }} }}
    }});

    new Chart(document.getElementById('layoutTargetChart'), {{
      type: 'bar',
      data: {{
        labels: ['N_OP_N (4p)', 'N_OP_N_OP_N (4p)', 'NN_OP_NN (4p)'],
        datasets: [
          {{ label: 'Median |Target| (p50)', data: [5, 9, 68], backgroundColor: '#34d399', borderRadius: 5 }},
          {{ label: '95th Percentile |Target| (p95)', data: [32, 45, 2546], backgroundColor: '#f87171', borderRadius: 5 }}
        ]
      }},
      options: {{ responsive: true, maintainAspectRatio: false, scales: {{ y: {{ type: 'logarithmic', min: 1, max: 5000, title: {{ display: true, text: '|Target| (Log Scale)' }} }} }} }}
    }});

    new Chart(document.getElementById('layoutLeadChart'), {{
      type: 'line',
      data: {{
        labels: players,
        datasets: [
          {{ label: 'N_OP_N', data: {[r['leader_changes'] for r in by_layout['N_OP_N']]}, borderColor: '#f87171', tension: 0.2, fill: false }},
          {{ label: 'N_OP_N_OP_N', data: {[r['leader_changes'] for r in by_layout['N_OP_N_OP_N']]}, borderColor: '#fbbf24', tension: 0.2, fill: false }},
          {{ label: 'NN_OP_NN', data: {[r['leader_changes'] for r in by_layout['NN_OP_NN']]}, borderColor: '#38bdf8', tension: 0.2, fill: false }}
        ]
      }},
      options: {{ responsive: true, maintainAspectRatio: false, scales: {{ y: {{ beginAtZero: true, max: 1.0, title: {{ display: true, text: 'Avg Lead Changes / Game' }} }} }} }}
    }});
    """
    return render_shell("layouts.html", "Table Layouts", body, scripts)


def build_hands_and_rules_page(data: dict) -> str:
    hands = data["sections"]["hand_sizes"]
    repls = data["sections"]["replacements"]
    divs = data["sections"]["division_rules"]

    body = f"""
    <section class="hero">
      <h1>Hand Size Split, Table Replacement &amp; Division Rules</h1>
      <p>
        Isolating how hand composition <code>(N, O)</code>, replacement order/scaling (<code>loser_last</code> vs. <code>winner_last</code>,
        <code>fixed</code> vs. <code>scaled</code>), and division rules (<code>exact</code>, <code>round</code>, <code>floor</code>) impact balance.
      </p>
    </section>

    <div class="callout good">
      <strong>Strongest Lever So Far:</strong> Shrinking the hand from <code>5N/3O</code> to <code>4N/2O</code> increases game length by
      <strong>+46%</strong> (5.2 &rarr; 7.6 rounds) and raises lead changes from <strong>0.00 &rarr; 0.67</strong> while doubling the win margin variety.
    </div>

    <div class="grid-2">
      <div class="card">
        <h2>Hand Size Impact on Rounds &amp; Lead Changes (4p)</h2>
        <p class="subtitle">Tighter hands create meaningful choices and longer, more dramatic games</p>
        <div class="chart-wrap"><canvas id="handChart"></canvas></div>
      </div>
      <div class="card">
        <h2>6p Table Replacement: Reshuffles vs. Scaling</h2>
        <p class="subtitle">Scaled replacements (1 card at 5–6p) cut deck reshuffles by ~20%</p>
        <div class="chart-wrap"><canvas id="replChart"></canvas></div>
      </div>
    </div>

    <div class="callout warn">
      <strong>Why Replacement Order &amp; Division Rules Looked Flat Here:</strong> Both experiments were run on the
      <code>5N/3O</code> + <code>N_OP_N_OP_N</code> baseline where exact-hit rates were already 99.4–100%. Re-running them against
      tighter hands (<code>4N/2O</code>, <code>3N/2O</code>) and mid-range tables (<code>NN_OP_N</code>) will reveal their true strategic effect.
    </div>

    <div class="card">
      <h2>Hand Size Split Metrics (4p, N_OP_N_OP_N)</h2>
      {make_table(hands)}
    </div>

    <div class="grid-2">
      <div class="card">
        <h2>Replacement Order &amp; Scaling (6p)</h2>
        {make_table(repls)}
      </div>
      <div class="card">
        <h2>Division Rules (4p)</h2>
        {make_table(divs)}
      </div>
    </div>
    """

    scripts = f"""
    new Chart(document.getElementById('handChart'), {{
      type: 'bar',
      data: {{
        labels: {[r['label'] for r in hands]},
        datasets: [
          {{ label: 'Avg Rounds', data: {[r['avg_rounds'] for r in hands]}, backgroundColor: '#38bdf8', borderRadius: 5, yAxisID: 'y' }},
          {{ label: 'Lead Changes', data: {[r['leader_changes'] for r in hands]}, type: 'line', borderColor: '#34d399', backgroundColor: '#34d399', tension: 0.25, yAxisID: 'y1' }}
        ]
      }},
      options: {{
        responsive: true,
        maintainAspectRatio: false,
        scales: {{
          y: {{ beginAtZero: true, max: 10, title: {{ display: true, text: 'Avg Rounds' }} }},
          y1: {{ beginAtZero: true, max: 1.0, position: 'right', grid: {{ drawOnChartArea: false }}, title: {{ display: true, text: 'Lead Changes' }} }}
        }}
      }}
    }});

    new Chart(document.getElementById('replChart'), {{
      type: 'bar',
      data: {{
        labels: {[r['label'] for r in repls]},
        datasets: [
          {{ label: 'Avg Deck Reshuffles (6p)', data: {[r['reshuffles'] for r in repls]}, backgroundColor: ['#a78bfa', '#34d399', '#a78bfa', '#34d399'], borderRadius: 5 }}
        ]
      }},
      options: {{ responsive: true, maintainAspectRatio: false, scales: {{ y: {{ beginAtZero: true, max: 7, title: {{ display: true, text: 'Reshuffles per Game' }} }} }} }}
    }});
    """
    return render_shell("hands_and_rules.html", "Hands & Rules", body, scripts)


def build_scoring_and_teams_page(data: dict) -> str:
    scoring = data["sections"]["scoring"]
    teams = data["sections"]["team_modes"]

    by_scheme = {
        s: [r for r in scoring if r["scheme"] == s]
        for s in ("2/1 -> 10", "3/1 -> 12", "3/1 -> 15")
    }
    by_team = {
        m: [r for r in teams if r["mode"] == m]
        for m in ("shared_best", "shared_sum", "partner_assist")
    }

    body = f"""
    <section class="hero">
      <h1>Scoring Schemes (2–6 Players) &amp; Team Play Modes</h1>
      <p>
        Testing simple tally/token scoring schemes across 2, 4, and 6 players (with <code>4N/2O</code> hands on <code>N_OP_N_OP_N</code>)
        and evaluating three team-play rulesets across <strong>2v2</strong>, <strong>2v2v2</strong>, and <strong>3v3</strong>.
      </p>
    </section>

    <div class="grid-2">
      <div class="card">
        <h2>Scoring Schemes: Game Length Across 2–6 Players</h2>
        <p class="subtitle">2/1&rarr;10 and 3/1&rarr;15 track closely; both compress slightly at 6p as exact-hit probability rises</p>
        <div class="chart-wrap"><canvas id="scoringRoundsChart"></canvas></div>
      </div>
      <div class="card">
        <h2>Scoring Schemes: Lead Changes Across 2–6 Players</h2>
        <p class="subtitle">3/1&rarr;15 produces the highest drama at 2p (1.27 lead changes)</p>
        <div class="chart-wrap"><canvas id="scoringLeadChart"></canvas></div>
      </div>
    </div>

    <div class="callout good">
      <strong>Team Play Takeaway:</strong> <code>shared_best</code> scales cleanly across 2v2, 2v2v2, and 3v3 (5.4–6.0 rounds).
      <code>shared_sum</code> accelerates too fast in 3v3 (3.3 rounds) unless target score scales with team size, while
      <code>partner_assist</code> with full-hand pooling makes exact matches trivial (99–100%) and should be refined to a <strong>1-card borrow/swap</strong>.
    </div>

    <div class="grid-2">
      <div class="card">
        <h2>Team Modes: Average Rounds by Format</h2>
        <p class="subtitle">Comparing 2v2, 2v2v2, and 3v3 (4N/2O hand, 3/1 &rarr; 15)</p>
        <div class="chart-wrap"><canvas id="teamRoundsChart"></canvas></div>
      </div>
      <div class="card">
        <h2>Team Modes: Exact-Hit Round Rate (%)</h2>
        <p class="subtitle">Full-hand pooling in partner_assist saturates at 99.3–100%</p>
        <div class="chart-wrap"><canvas id="teamExactChart"></canvas></div>
      </div>
    </div>

    <div class="card">
      <h2>Scoring Schemes Table (4N/2O, N_OP_N_OP_N)</h2>
      {make_table(scoring)}
    </div>

    <div class="card">
      <h2>Team Modes Table (4N/2O, N_OP_N_OP_N, 3/1 &rarr; 15)</h2>
      {make_table(teams)}
    </div>
    """

    scripts = f"""
    const pLabels = ['2 Players', '4 Players', '6 Players'];
    new Chart(document.getElementById('scoringRoundsChart'), {{
      type: 'line',
      data: {{
        labels: pLabels,
        datasets: [
          {{ label: '2/1 -> 10', data: {[r['avg_rounds'] for r in by_scheme['2/1 -> 10']]}, borderColor: '#38bdf8', backgroundColor: '#38bdf8', tension: 0.2 }},
          {{ label: '3/1 -> 12', data: {[r['avg_rounds'] for r in by_scheme['3/1 -> 12']]}, borderColor: '#fbbf24', backgroundColor: '#fbbf24', tension: 0.2 }},
          {{ label: '3/1 -> 15', data: {[r['avg_rounds'] for r in by_scheme['3/1 -> 15']]}, borderColor: '#34d399', backgroundColor: '#34d399', tension: 0.2 }},
          {{ label: 'Target Min (8)', data: [8, 8, 8], borderColor: '#94a3b8', borderDash: [6, 6], pointRadius: 0 }}
        ]
      }},
      options: {{ responsive: true, maintainAspectRatio: false, scales: {{ y: {{ beginAtZero: true, max: 11, title: {{ display: true, text: 'Avg Rounds' }} }} }} }}
    }});

    new Chart(document.getElementById('scoringLeadChart'), {{
      type: 'bar',
      data: {{
        labels: pLabels,
        datasets: [
          {{ label: '2/1 -> 10', data: {[r['leader_changes'] for r in by_scheme['2/1 -> 10']]}, backgroundColor: '#38bdf8', borderRadius: 5 }},
          {{ label: '3/1 -> 12', data: {[r['leader_changes'] for r in by_scheme['3/1 -> 12']]}, backgroundColor: '#fbbf24', borderRadius: 5 }},
          {{ label: '3/1 -> 15', data: {[r['leader_changes'] for r in by_scheme['3/1 -> 15']]}, backgroundColor: '#34d399', borderRadius: 5 }}
        ]
      }},
      options: {{ responsive: true, maintainAspectRatio: false, scales: {{ y: {{ beginAtZero: true, max: 1.5, title: {{ display: true, text: 'Avg Lead Changes / Game' }} }} }} }}
    }});

    const tLabels = ['2v2 (4p)', '2v2v2 (6p)', '3v3 (6p)'];
    new Chart(document.getElementById('teamRoundsChart'), {{
      type: 'bar',
      data: {{
        labels: tLabels,
        datasets: [
          {{ label: 'shared_best', data: {[r['avg_rounds'] for r in by_team['shared_best']]}, backgroundColor: '#34d399', borderRadius: 5 }},
          {{ label: 'shared_sum', data: {[r['avg_rounds'] for r in by_team['shared_sum']]}, backgroundColor: '#fbbf24', borderRadius: 5 }},
          {{ label: 'partner_assist', data: {[r['avg_rounds'] for r in by_team['partner_assist']]}, backgroundColor: '#a78bfa', borderRadius: 5 }}
        ]
      }},
      options: {{ responsive: true, maintainAspectRatio: false, scales: {{ y: {{ beginAtZero: true, max: 8, title: {{ display: true, text: 'Avg Rounds' }} }} }} }}
    }});

    new Chart(document.getElementById('teamExactChart'), {{
      type: 'bar',
      data: {{
        labels: tLabels,
        datasets: [
          {{ label: 'shared_best', data: {[r['exact_round_pct'] for r in by_team['shared_best']]}, backgroundColor: '#34d399', borderRadius: 5 }},
          {{ label: 'shared_sum', data: {[r['exact_round_pct'] for r in by_team['shared_sum']]}, backgroundColor: '#fbbf24', borderRadius: 5 }},
          {{ label: 'partner_assist', data: {[r['exact_round_pct'] for r in by_team['partner_assist']]}, backgroundColor: '#a78bfa', borderRadius: 5 }}
        ]
      }},
      options: {{ responsive: true, maintainAspectRatio: false, scales: {{ y: {{ min: 80, max: 102, title: {{ display: true, text: 'Exact-Hit Rounds (%)' }} }} }} }}
    }});
    """
    return render_shell("scoring_and_teams.html", "Scoring & Teams", body, scripts)


def generate_report(
    input_json: str = "reports/baseline_results.json",
    output_dir: str = "reports/baseline",
):
    data = json.loads(Path(input_json).read_text())
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    (out / "styles.css").write_text(CSS)
    (out / "index.html").write_text(build_index_page(data))
    (out / "layouts.html").write_text(build_layouts_page(data))
    (out / "hands_and_rules.html").write_text(build_hands_and_rules_page(data))
    (out / "scoring_and_teams.html").write_text(build_scoring_and_teams_page(data))
    print(f"Generated 4-page HTML report in {out.resolve()}")


if __name__ == "__main__":
    generate_report()
