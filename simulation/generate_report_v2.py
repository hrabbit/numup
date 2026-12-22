#!/usr/bin/env python3
"""Generate the Round 2 Tuning multipage HTML report with interactive Chart.js
visualizations from reports/tuning_v2_results.json.
"""

import json
from pathlib import Path

from simulation.generate_report import CSS

PAGES = [
    ("index.html", "Recommendation"),
    ("layouts_scaling.html", "2–6p Scaling"),
    ("hands_replacements.html", "Hands & Replacements"),
    ("skills_teams.html", "Skills, Div & Teams"),
]


def render_shell(active_file: str, title: str, body_html: str, scripts_js: str = "") -> str:
    nav_links = "\n".join(
        f'<a href="{fname}" class="{"active" if fname == active_file else ""}">{label}</a>'
        for fname, label in PAGES
    )
    idx = [f for f, _ in PAGES].index(active_file)
    prev_link = (
        f'<a href="{PAGES[idx - 1][0]}">&larr; {PAGES[idx - 1][1]}</a>'
        if idx > 0
        else '<a href="../baseline/index.html">&larr; Baseline Report (v1)</a>'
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
  <title>NumUp Round 2 Tuning Report — {title}</title>
  <link rel="stylesheet" href="styles.css" />
  <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.3/dist/chart.umd.min.js"></script>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <a class="brand" href="index.html">
        <span class="brand-badge">NUMUP v2</span>
        <span>Round 2 Tuning &amp; 2–6p Balance Report</span>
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
    NumUp Round 2 Tuning Report &bull; 35 simulated games per configuration &bull;
    <a href="../baseline/index.html" style="color: var(--accent);">View Baseline v1 Report</a>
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


def make_table(rows: list[dict], show_even_win: bool = False) -> str:
    body = []
    for r in rows:
        exact_cls = "alert" if r["exact_round_pct"] >= 92 else ("warn" if r["exact_round_pct"] >= 82 else "good")
        rounds_cls = "good" if 8.0 <= r["avg_rounds"] <= 12.0 else ("warn" if 6.5 <= r["avg_rounds"] <= 14.5 else "alert")
        extra_td = f"<td>{r['even_win_pct']:.1f}%</td>" if show_even_win else ""
        body.append(
            f"<tr>"
            f"<td><strong>{r['label']}</strong></td>"
            f"<td><span class='pill {rounds_cls}'>{r['avg_rounds']:.1f} &plusmn; {r['std_rounds']:.1f}</span></td>"
            f"<td><span class='pill {exact_cls}'>{r['exact_round_pct']:.1f}%</span></td>"
            f"<td>{r['p50_abs_target']} / {r['p95_abs_target']}</td>"
            f"<td>{r['leader_changes']:.2f}</td>"
            f"<td>{r['avg_best_dist']:.1f}</td>"
            f"<td>{r['reshuffles']:.1f}</td>"
            f"{extra_td}"
            f"</tr>"
        )
    extra_th = "<th>Adult Win%</th>" if show_even_win else ""
    return (
        "<table><thead><tr>"
        "<th>Configuration</th><th>Rounds</th><th>Exact-Hit %</th>"
        "<th>|Target| p50 / p95</th><th>Lead Changes</th><th>Avg Dist</th>"
        f"<th>Reshuffles</th>{extra_th}"
        "</tr></thead><tbody>"
        + "\n".join(body)
        + "</tbody></table>"
    )


def build_index(data: dict) -> str:
    layouts = data["sections"]["mid_range_layouts"]
    nn_op_n = [r for r in layouts if r["layout"] == "NN_OP_N"]
    nn_op_n_op_n = [r for r in layouts if r["layout"] == "NN_OP_N_OP_N"]

    body = """
    <section class="hero">
      <h1>Recommended Balanced Ruleset (2–6 Players)</h1>
      <p>
        Round 2 tuning tested mid-range table layouts (<code>NN_OP_N</code>, <code>NN_OP_N_OP_N</code>), tighter hands,
        replacement order on non-saturated tables, human-realistic skill profiles (adults + kids), division rules, and refined team modes.
      </p>
    </section>

    <section class="kpi-grid">
      <div class="kpi-card good">
        <div class="kpi-label">Standard Table (NN_OP_N)</div>
        <div class="kpi-value">9.1 – 10.1 Rounds</div>
        <div class="kpi-sub">Across ALL player counts (2, 3, 4, 5, 6p) with 4N/2O hand &amp; 3/1&rarr;15</div>
      </div>
      <div class="kpi-card good">
        <div class="kpi-label">Mental-Math Ceiling</div>
        <div class="kpi-value">p50: 40 &bull; p95: 207</div>
        <div class="kpi-sub">Down from 2,546 on NN_OP_NN — crisp pen-and-paper arithmetic</div>
      </div>
      <div class="kpi-card good">
        <div class="kpi-label">Mixed Adult + Child Balance</div>
        <div class="kpi-value">57–63% vs 37–43%</div>
        <div class="kpi-sub">Adults keep a meaningful edge without locking out younger players</div>
      </div>
      <div class="kpi-card good">
        <div class="kpi-label">Best Team Format</div>
        <div class="kpi-value">7.6 – 8.6 Rounds</div>
        <div class="kpi-sub">shared_sum with target = 10 &times; team size (20 for 2v2, 30 for 3v3)</div>
      </div>
    </section>

    <div class="callout good">
      <strong>Recommended Production Spec for Physical Playtesting:</strong><br/>
      &bull; <strong>Table Layout:</strong> <code>NN_OP_N</code> (Standard, 4 cards) &bull; <code>NN_OP_N_OP_N</code> (Advanced BODMAS, 6 cards)<br/>
      &bull; <strong>Hand Size:</strong> <strong>4 Number cards + 2 Operation cards</strong> (with optional discard of up to 1N + 1O before refill)<br/>
      &bull; <strong>Deck:</strong> 60 Number cards (6&times; <code>0–9</code>) + 44 Operation cards (<code>14+, 14-, 10*, 6/</code>) — 0 starvations across 2–6p<br/>
      &bull; <strong>Scoring:</strong> Exact = <strong>3 pts</strong>, Closest = <strong>1 pt</strong> (ties get full points), First to <strong>15 pts</strong><br/>
      &bull; <strong>Table Replacement:</strong> <strong><code>loser_last</code></strong> (furthest-from-target replaces last for catch-up); 2 replacements for exact, 1 for others (or 1 each at 5–6p to cut reshuffles)<br/>
      &bull; <strong>Team Play:</strong> <code>shared_sum</code> to <code>10 &times; team_size</code> (20 for 2v2/2v2v2, 30 for 3v3) or <code>shared_best</code> to 20.
    </div>

    <div class="card">
      <h2>2–6 Player Pacing Stability: NN_OP_N vs. NN_OP_N_OP_N</h2>
      <p class="subtitle">Both mid-range layouts stay locked inside the 8–12 round (15–20 min) target band from 2 all the way to 6 players</p>
      <div class="chart-wrap"><canvas id="heroChart"></canvas></div>
    </div>

    <section class="page-links">
      <a class="page-link-card" href="layouts_scaling.html">
        <h3>1. 2–6 Player Layout Scaling &rarr;</h3>
        <p>Full 2, 3, 4, 5, and 6-player curves comparing N_OP_N_OP_N, NN_OP_N, and NN_OP_N_OP_N.</p>
      </a>
      <a class="page-link-card" href="hands_replacements.html">
        <h3>2. Tighter Hands &amp; Replacement Order &rarr;</h3>
        <p>Why 4N/2O beats 3N/2O and 4N/1O, and how loser_last prevents snowballing vs. winner_last.</p>
      </a>
      <a class="page-link-card" href="skills_teams.html">
        <h3>3. Mixed Skills, Division &amp; Team Modes &rarr;</h3>
        <p>Adult vs. child win rates, division rules (exact/round/floor), and 2v2 / 2v2v2 / 3v3 team balance.</p>
      </a>
    </section>
    """

    scripts = f"""
    new Chart(document.getElementById('heroChart'), {{
      type: 'line',
      data: {{
        labels: ['2p', '3p', '4p', '5p', '6p'],
        datasets: [
          {{ label: 'NN_OP_N (Standard)', data: {[r['avg_rounds'] for r in nn_op_n]}, borderColor: '#34d399', backgroundColor: '#34d399', borderWidth: 3, tension: 0.2 }},
          {{ label: 'NN_OP_N_OP_N (Advanced)', data: {[r['avg_rounds'] for r in nn_op_n_op_n]}, borderColor: '#38bdf8', backgroundColor: '#38bdf8', borderWidth: 3, tension: 0.2 }},
          {{ label: 'Target Min (8)', data: [8, 8, 8, 8, 8], borderColor: '#94a3b8', borderDash: [6, 6], pointRadius: 0 }},
          {{ label: 'Target Max (12)', data: [12, 12, 12, 12, 12], borderColor: '#94a3b8', borderDash: [6, 6], pointRadius: 0 }}
        ]
      }},
      options: {{ responsive: true, maintainAspectRatio: false, scales: {{ y: {{ min: 5, max: 14, title: {{ display: true, text: 'Avg Rounds per Game' }} }} }} }}
    }});
    """
    return render_shell("index.html", "Recommendation", body, scripts)


def build_layouts_scaling(data: dict) -> str:
    rows = data["sections"]["mid_range_layouts"]
    by_l = {
        layout: [r for r in rows if r["layout"] == layout]
        for layout in ("N_OP_N_OP_N", "NN_OP_N", "NN_OP_N_OP_N")
    }

    body = f"""
    <section class="hero">
      <h1>2–6 Player Scaling: Mid-Range Table Layouts</h1>
      <p>
        Comparing <code>N_OP_N_OP_N</code> (baseline 5-card) against <code>NN_OP_N</code> (4-card) and <code>NN_OP_N_OP_N</code> (6-card)
        across every player count from 2 to 6 (<code>4N/2O</code> hand, <code>3/1 &rarr; 15</code>).
      </p>
    </section>

    <div class="callout good">
      <strong>Breakthrough:</strong> Both <code>NN_OP_N</code> (<strong>9.1–10.1 rounds</strong>) and <code>NN_OP_N_OP_N</code> (<strong>8.7–9.7 rounds</strong>)
      hold steady inside the 8–12 round target window across all 5 player counts—with <code>NN_OP_N_OP_N</code> keeping p95 targets under <strong>126</strong> while showcasing BODMAS on the table!
    </div>

    <div class="grid-2">
      <div class="card">
        <h2>Average Rounds (2–6 Players)</h2>
        <p class="subtitle">Flat scaling across player counts means no rule changes needed from 2p to 6p</p>
        <div class="chart-wrap"><canvas id="roundsChart"></canvas></div>
      </div>
      <div class="card">
        <h2>Exact-Hit Round Rate (%)</h2>
        <p class="subtitle">NN_OP_N keeps exact hits meaningfully earned (60% at 2p &rarr; 86% at 6p)</p>
        <div class="chart-wrap"><canvas id="exactChart"></canvas></div>
      </div>
    </div>

    <div class="grid-2">
      <div class="card">
        <h2>Target Mental-Math Ceiling (p95 |Target|)</h2>
        <p class="subtitle">All three stay easily solvable with pen &amp; paper (vs. 2,546 on NN_OP_NN)</p>
        <div class="chart-wrap"><canvas id="p95Chart"></canvas></div>
      </div>
      <div class="card">
        <h2>Lead Changes per Game</h2>
        <p class="subtitle">NN_OP_N and NN_OP_N_OP_N double lead changes at 5–6 players vs. baseline</p>
        <div class="chart-wrap"><canvas id="leadChart"></canvas></div>
      </div>
    </div>

    <div class="card">
      <h2>Full 2–6 Player Layout Metrics</h2>
      {make_table(rows)}
    </div>
    """

    scripts = f"""
    const pLabels = ['2p', '3p', '4p', '5p', '6p'];
    new Chart(document.getElementById('roundsChart'), {{
      type: 'line',
      data: {{
        labels: pLabels,
        datasets: [
          {{ label: 'N_OP_N_OP_N', data: {[r['avg_rounds'] for r in by_l['N_OP_N_OP_N']]}, borderColor: '#fbbf24', tension: 0.2 }},
          {{ label: 'NN_OP_N', data: {[r['avg_rounds'] for r in by_l['NN_OP_N']]}, borderColor: '#34d399', borderWidth: 3, tension: 0.2 }},
          {{ label: 'NN_OP_N_OP_N', data: {[r['avg_rounds'] for r in by_l['NN_OP_N_OP_N']]}, borderColor: '#38bdf8', borderWidth: 3, tension: 0.2 }},
          {{ label: 'Target Min (8)', data: [8,8,8,8,8], borderColor: '#94a3b8', borderDash: [5,5], pointRadius: 0 }}
        ]
      }},
      options: {{ responsive: true, maintainAspectRatio: false, scales: {{ y: {{ min: 5, max: 12, title: {{ display: true, text: 'Avg Rounds' }} }} }} }}
    }});

    new Chart(document.getElementById('exactChart'), {{
      type: 'line',
      data: {{
        labels: pLabels,
        datasets: [
          {{ label: 'N_OP_N_OP_N', data: {[r['exact_round_pct'] for r in by_l['N_OP_N_OP_N']]}, borderColor: '#fbbf24', tension: 0.2 }},
          {{ label: 'NN_OP_N', data: {[r['exact_round_pct'] for r in by_l['NN_OP_N']]}, borderColor: '#34d399', borderWidth: 3, tension: 0.2 }},
          {{ label: 'NN_OP_N_OP_N', data: {[r['exact_round_pct'] for r in by_l['NN_OP_N_OP_N']]}, borderColor: '#38bdf8', borderWidth: 3, tension: 0.2 }}
        ]
      }},
      options: {{ responsive: true, maintainAspectRatio: false, scales: {{ y: {{ min: 50, max: 100, title: {{ display: true, text: 'Exact-Hit Rounds (%)' }} }} }} }}
    }});

    new Chart(document.getElementById('p95Chart'), {{
      type: 'bar',
      data: {{
        labels: pLabels,
        datasets: [
          {{ label: 'N_OP_N_OP_N', data: {[r['p95_abs_target'] for r in by_l['N_OP_N_OP_N']]}, backgroundColor: '#fbbf24', borderRadius: 4 }},
          {{ label: 'NN_OP_N', data: {[r['p95_abs_target'] for r in by_l['NN_OP_N']]}, backgroundColor: '#34d399', borderRadius: 4 }},
          {{ label: 'NN_OP_N_OP_N', data: {[r['p95_abs_target'] for r in by_l['NN_OP_N_OP_N']]}, backgroundColor: '#38bdf8', borderRadius: 4 }}
        ]
      }},
      options: {{ responsive: true, maintainAspectRatio: false, scales: {{ y: {{ beginAtZero: true, max: 300, title: {{ display: true, text: 'p95 |Target|' }} }} }} }}
    }});

    new Chart(document.getElementById('leadChart'), {{
      type: 'line',
      data: {{
        labels: pLabels,
        datasets: [
          {{ label: 'N_OP_N_OP_N', data: {[r['leader_changes'] for r in by_l['N_OP_N_OP_N']]}, borderColor: '#fbbf24', tension: 0.2 }},
          {{ label: 'NN_OP_N', data: {[r['leader_changes'] for r in by_l['NN_OP_N']]}, borderColor: '#34d399', borderWidth: 3, tension: 0.2 }},
          {{ label: 'NN_OP_N_OP_N', data: {[r['leader_changes'] for r in by_l['NN_OP_N_OP_N']]}, borderColor: '#38bdf8', borderWidth: 3, tension: 0.2 }}
        ]
      }},
      options: {{ responsive: true, maintainAspectRatio: false, scales: {{ y: {{ beginAtZero: true, max: 2.0, title: {{ display: true, text: 'Avg Lead Changes / Game' }} }} }} }}
    }});
    """
    return render_shell("layouts_scaling.html", "2–6p Scaling", body, scripts)


def build_hands_replacements(data: dict) -> str:
    hands = data["sections"]["tighter_hands"]
    repls = data["sections"]["replacements"]

    body = f"""
    <section class="hero">
      <h1>Tighter Hands &amp; Table Replacement Dynamics</h1>
      <p>
        Finding the optimal hand split <code>(N, O)</code> on <code>NN_OP_N</code>, and comparing
        <code>loser_last</code> (catch-up) vs. <code>winner_last</code> (snowball) at 6 players.
      </p>
    </section>

    <div class="callout good">
      <strong>Clear Winners:</strong><br/>
      1. <strong>Hand Size:</strong> <code>4N / 2O</code> hits <strong>9.9 rounds</strong> right in the 8–12 round target window (whereas <code>3N/2O</code> stretches to 16.8 rounds and <code>4N/1O</code> to 14.3).<br/>
      2. <strong>Replacement Order:</strong> On non-saturated 6p tables, <strong><code>loser_last</code></strong> produces more lead changes (<strong>2.86 vs. 2.03</strong> on 3N/2O; <strong>1.34 vs. 1.09</strong> on 4N/2O) while <code>winner_last</code> lets leaders close games earlier.
    </div>

    <div class="grid-2">
      <div class="card">
        <h2>Hand Size Split on NN_OP_N (4p)</h2>
        <p class="subtitle">Rounds played vs. Exact-Hit % across 3N/2O, 4N/1O, 4N/2O, and 4N/3O</p>
        <div class="chart-wrap"><canvas id="handsChart"></canvas></div>
      </div>
      <div class="card">
        <h2>6p Replacement Order: loser_last vs. winner_last</h2>
        <p class="subtitle">Lead changes per game — loser_last reliably drives more comebacks</p>
        <div class="chart-wrap"><canvas id="replChart"></canvas></div>
      </div>
    </div>

    <div class="card">
      <h2>Tighter Hands Table (4p, NN_OP_N, 3/1 &rarr; 15)</h2>
      {make_table(hands)}
    </div>

    <div class="card">
      <h2>6-Player Replacement Order &amp; Scaling Table (NN_OP_N)</h2>
      {make_table(repls)}
    </div>
    """

    scripts = f"""
    new Chart(document.getElementById('handsChart'), {{
      type: 'bar',
      data: {{
        labels: {[r['label'] for r in hands]},
        datasets: [
          {{ label: 'Avg Rounds', data: {[r['avg_rounds'] for r in hands]}, backgroundColor: '#38bdf8', borderRadius: 5, yAxisID: 'y' }},
          {{ label: 'Exact-Hit %', data: {[r['exact_round_pct'] for r in hands]}, type: 'line', borderColor: '#34d399', backgroundColor: '#34d399', borderWidth: 3, tension: 0.2, yAxisID: 'y1' }}
        ]
      }},
      options: {{
        responsive: true, maintainAspectRatio: false,
        scales: {{
          y: {{ beginAtZero: true, max: 20, title: {{ display: true, text: 'Avg Rounds' }} }},
          y1: {{ beginAtZero: true, max: 100, position: 'right', grid: {{ drawOnChartArea: false }}, title: {{ display: true, text: 'Exact-Hit %' }} }}
        }}
      }}
    }});

    new Chart(document.getElementById('replChart'), {{
      type: 'bar',
      data: {{
        labels: {[r['label'] for r in repls]},
        datasets: [
          {{ label: 'Lead Changes / Game', data: {[r['leader_changes'] for r in repls]}, backgroundColor: ['#34d399','#34d399','#fbbf24','#fbbf24','#34d399','#34d399','#fbbf24','#fbbf24'], borderRadius: 5 }}
        ]
      }},
      options: {{ responsive: true, maintainAspectRatio: false, scales: {{ y: {{ beginAtZero: true, max: 3.2, title: {{ display: true, text: 'Avg Lead Changes' }} }} }} }}
    }});
    """
    return render_shell("hands_replacements.html", "Hands & Replacements", body, scripts)


def build_skills_teams(data: dict) -> str:
    skills = data["sections"]["skill_profiles"]
    divs = data["sections"]["division_rules"]
    teams = data["sections"]["team_modes"]

    by_prof = {p: [r for r in skills if r["profile"] == p] for p in ("optimal", "casual", "mixed")}
    mixed_rows = by_prof["mixed"]
    by_team = {m: [r for r in teams if r["mode"] == m] for m in ("shared_best", "shared_sum", "partner_assist")}

    body = f"""
    <section class="hero">
      <h1>Mixed-Skill Families, Division Rules &amp; Team Modes</h1>
      <p>
        Validating how <strong>NumUp</strong> plays when adults (<code>optimal</code> 2-op) play alongside younger/novice players
        (<code>casual</code> 1-op), testing division rules, and comparing 2v2 / 2v2v2 / 3v3 team modes.
      </p>
    </section>

    <div class="callout good">
      <strong>Family-Game Gold Standard:</strong> In <code>mixed</code> games (half adults, half kids/novices) on <code>NN_OP_N</code> + <code>4N/2O</code>,
      game length stays rock-solid at <strong>9.9–10.6 rounds</strong> and adults win <strong>57–63%</strong> of games—rewarding math skill while keeping kids genuinely competitive (<strong>37–43%</strong> win share)!
    </div>

    <div class="grid-2">
      <div class="card">
        <h2>Mixed-Skill Win Share: Adults vs. Kids/Novices</h2>
        <p class="subtitle">Healthy skill edge (~60/40) across 2p, 4p, and 6p tables</p>
        <div class="chart-wrap"><canvas id="mixedWinChart"></canvas></div>
      </div>
      <div class="card">
        <h2>Game Length by Skill Profile (2p / 4p / 6p)</h2>
        <p class="subtitle">Optimal, Casual, and Mixed tables all finish within 9.4–11.3 rounds</p>
        <div class="chart-wrap"><canvas id="skillRoundsChart"></canvas></div>
      </div>
    </div>

    <div class="grid-2">
      <div class="card">
        <h2>Refined Team Modes: Avg Rounds (2v2 / 2v2v2 / 3v3)</h2>
        <p class="subtitle">Scaled shared_sum (tgt=20/30) lands cleanly at 7.6–8.6 rounds with 1.0–1.3 lead changes</p>
        <div class="chart-wrap"><canvas id="teamRoundsChart"></canvas></div>
      </div>
      <div class="card">
        <h2>Division Rules: Exact vs. Round vs. Floor (4p)</h2>
        <p class="subtitle">Rounding gives younger/casual players a gentle +4% exact-hit boost</p>
        <div class="chart-wrap"><canvas id="divChart"></canvas></div>
      </div>
    </div>

    <div class="card">
      <h2>Skill Profiles Table (NN_OP_N, 4N/2O, 3/1 &rarr; 15)</h2>
      {make_table(skills, show_even_win=True)}
    </div>

    <div class="card">
      <h2>Division Rules Table (NN_OP_N, 4N/2O, 4p)</h2>
      {make_table(divs)}
    </div>

    <div class="card">
      <h2>Refined Team Modes Table (NN_OP_N, 4N/2O)</h2>
      {make_table(teams)}
    </div>
    """

    scripts = f"""
    new Chart(document.getElementById('mixedWinChart'), {{
      type: 'bar',
      data: {{
        labels: ['2 Players', '4 Players', '6 Players'],
        datasets: [
          {{ label: 'Adult / Optimal Win %', data: {[r['even_win_pct'] for r in mixed_rows]}, backgroundColor: '#38bdf8', borderRadius: 5 }},
          {{ label: 'Kid / Casual Win %', data: {[round(100 - r['even_win_pct'], 1) for r in mixed_rows]}, backgroundColor: '#34d399', borderRadius: 5 }}
        ]
      }},
      options: {{ responsive: true, maintainAspectRatio: false, scales: {{ x: {{ stacked: true }}, y: {{ stacked: true, max: 100, title: {{ display: true, text: 'Win Share (%)' }} }} }} }}
    }});

    new Chart(document.getElementById('skillRoundsChart'), {{
      type: 'line',
      data: {{
        labels: ['2 Players', '4 Players', '6 Players'],
        datasets: [
          {{ label: 'Optimal', data: {[r['avg_rounds'] for r in by_prof['optimal']]}, borderColor: '#38bdf8', borderWidth: 3, tension: 0.2 }},
          {{ label: 'Casual (1-op)', data: {[r['avg_rounds'] for r in by_prof['casual']]}, borderColor: '#34d399', borderWidth: 3, tension: 0.2 }},
          {{ label: 'Mixed (Adult+Kid)', data: {[r['avg_rounds'] for r in by_prof['mixed']]}, borderColor: '#a78bfa', borderWidth: 3, tension: 0.2 }}
        ]
      }},
      options: {{ responsive: true, maintainAspectRatio: false, scales: {{ y: {{ min: 7, max: 13, title: {{ display: true, text: 'Avg Rounds' }} }} }} }}
    }});

    new Chart(document.getElementById('teamRoundsChart'), {{
      type: 'bar',
      data: {{
        labels: ['2v2 (4p)', '2v2v2 (6p)', '3v3 (6p)'],
        datasets: [
          {{ label: 'shared_best (tgt=15)', data: {[r['avg_rounds'] for r in by_team['shared_best']]}, backgroundColor: '#38bdf8', borderRadius: 5 }},
          {{ label: 'shared_sum (tgt=20/30)', data: {[r['avg_rounds'] for r in by_team['shared_sum']]}, backgroundColor: '#34d399', borderRadius: 5 }},
          {{ label: '1-card partner_assist (tgt=15)', data: {[r['avg_rounds'] for r in by_team['partner_assist']]}, backgroundColor: '#a78bfa', borderRadius: 5 }}
        ]
      }},
      options: {{ responsive: true, maintainAspectRatio: false, scales: {{ y: {{ beginAtZero: true, max: 11, title: {{ display: true, text: 'Avg Rounds' }} }} }} }}
    }});

    new Chart(document.getElementById('divChart'), {{
      type: 'bar',
      data: {{
        labels: ['exact', 'round', 'floor'],
        datasets: [
          {{ label: 'Optimal Exact-Hit %', data: {[r['exact_round_pct'] for r in divs if r['profile'] == 'optimal']}, backgroundColor: '#38bdf8', borderRadius: 5 }},
          {{ label: 'Casual Exact-Hit %', data: {[r['exact_round_pct'] for r in divs if r['profile'] == 'casual']}, backgroundColor: '#34d399', borderRadius: 5 }}
        ]
      }},
      options: {{ responsive: true, maintainAspectRatio: false, scales: {{ y: {{ min: 60, max: 90, title: {{ display: true, text: 'Exact-Hit Rounds (%)' }} }} }} }}
    }});
    """
    return render_shell("skills_teams.html", "Skills, Div & Teams", body, scripts)


def generate_report_v2(
    input_json: str = "reports/tuning_v2_results.json",
    output_dir: str = "reports/tuning_v2",
):
    data = json.loads(Path(input_json).read_text())
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    (out / "styles.css").write_text(CSS)
    (out / "index.html").write_text(build_index(data))
    (out / "layouts_scaling.html").write_text(build_layouts_scaling(data))
    (out / "hands_replacements.html").write_text(build_hands_replacements(data))
    (out / "skills_teams.html").write_text(build_skills_teams(data))
    print(f"Generated Round 2 4-page HTML report in {out.resolve()}")


if __name__ == "__main__":
    generate_report_v2()
