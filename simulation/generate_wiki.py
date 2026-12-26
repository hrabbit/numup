#!/usr/bin/env python3
"""Build GitHub Wiki Markdown pages from NumUp's docs and simulation results.

Usage:
    python3 -m simulation.generate_wiki --out wiki_build
"""

import argparse
import json
from pathlib import Path

RAW_BASE = "https://raw.githubusercontent.com/hrabbit/numup/main"
REPO_BASE = "https://github.com/hrabbit/numup"


def _rewrite_repo_links(text: str) -> str:
    """Rewrite repo-relative asset/file paths so images and links work inside GitHub Wiki."""
    text = text.replace(
        'src="reports/assets/numup_logo.png"',
        f'src="{RAW_BASE}/reports/assets/numup_logo.png"',
    )
    text = text.replace(
        "(reports/numup_cards_a4_compact.pdf)",
        f"({RAW_BASE}/reports/numup_cards_a4_compact.pdf)",
    )
    text = text.replace(
        "(reports/numup_cards_a4_standard.pdf)",
        f"({RAW_BASE}/reports/numup_cards_a4_standard.pdf)",
    )
    text = text.replace("(RULEBOOK.md)", "(Player-Rulebook)")
    text = text.replace("(DESIGN_SPEC.md)", "(Game-Design-Specification)")
    return text


def _md_table(rows: list[dict], include_adult_win: bool = False) -> str:
    headers = [
        "Configuration",
        "Rounds",
        "Exact-Hit %",
        "Abs. Target (p50 / p95)",
        "Lead Changes",
        "Reshuffles",
    ]
    if include_adult_win:
        headers.append("Adult Win %")
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for r in rows:
        label = str(r["label"]).replace("|", r"\|")
        cols = [
            f"**{label}**",
            f"{r['avg_rounds']:.1f} ± {r['std_rounds']:.1f}",
            f"{r['exact_round_pct']:.1f}%",
            f"{r['p50_abs_target']} / {r['p95_abs_target']}",
            f"{r['leader_changes']:.2f}",
            f"{r['reshuffles']:.1f}",
        ]
        if include_adult_win:
            cols.append(f"{r.get('even_win_pct', 0.0):.1f}%")
        lines.append("| " + " | ".join(cols) + " |")
    return "\n".join(lines)


def build_home() -> str:
    return f"""<p align="center">
  <img src="{RAW_BASE}/reports/assets/numup_logo.png" alt="NumUp Logo" width="200" />
</p>

# Welcome to the NumUp Wiki

**NumUp** is a fast-paced, simultaneous-play **2–6 player** math card game designed for family game nights, classrooms, and tabletop play (15–20 minutes per game).

## Wiki Pages
- **[Player Rulebook](Player-Rulebook)** — Complete playtest rules, worked example round, team play modes, and quick-reference card.
- **[Game Design Specification](Game-Design-Specification)** — Locked mechanics, simulation test matrix, and balance KPIs.
- **[Balance Simulation Results](Balance-Simulation-Results)** — Monte Carlo data across 2–6 players (layouts, hand sizes, catch-up replacement, mixed adult/child parity, and team modes).
- **[Printable Card Decks](Printable-Card-Decks)** — Download and print the guillotine-ready A4 card decks (Compact 4-page & Standard playing-card size).
- **[Online Multiplayer Web UI](Online-Multiplayer-Web-UI)** — Run the zero-dependency multiplayer web game with AI opponents and drag-and-drop card play.
- **[Mobile & Desktop App (Flutter)](Mobile-and-Desktop-App)** — Native Android, iOS, macOS, Windows, and Linux app with LAN multiplayer, QR join, AI bots, and automated 5-platform GitHub Actions builds.

## Quickstart
```bash
git clone {REPO_BASE}.git
cd numup

# Run the online multiplayer web game (http://localhost:8080)
python3 -m web.server --port 8080

# Run the full test suite
python3 -m unittest discover -v
```
"""


def build_balance_page(root: Path) -> str:
    v2_path = root / "reports" / "tuning_v2_results.json"
    v1_path = root / "reports" / "baseline_results.json"

    parts = [
        "# Balance Simulation Results (2–6 Players)\n",
        "NumUp's ruleset was calibrated using a Monte Carlo **BODMAS / PEMDAS** simulation engine across 2 to 6 players, targeting **8–12 rounds (~15–20 minutes)**, manageable no-calculator targets, zero deck starvations, and fair mixed-skill play.\n",
        "## Recommended Balanced Configuration\n",
        "- **Table Layout**: `NN_OP_N` (Standard, 4 cards) or `NN_OP_N_OP_N` (Advanced BODMAS, 6 cards)\n"
        "- **Hand Size**: **4 Numbers + 2 Operations** (with optional discard of up to 1N + 1O before refilling)\n"
        "- **Deck**: 60 Number cards (`6× 0–9`) + 44 Operation cards (`14+, 14-, 10*, 6/`)\n"
        "- **Scoring**: Exact = **3 pts**, Closest = **1 pt** (ties get full points), First to **15 pts**\n"
        "- **Table Replacement**: **`loser_last`** (furthest-from-target goes last for catch-up)\n"
        "- **Team Play**: `shared_sum` to `10 × team_size` (`20` for 2v2/2v2v2, `30` for 3v3)\n",
    ]

    if v2_path.exists():
        v2 = json.loads(v2_path.read_text())["sections"]
        parts.append("## 1. 2–6 Player Scaling (Mid-Range Layouts, 4N/2O, 3/1 → 15)\n")
        parts.append(_md_table(v2["mid_range_layouts"]))
        parts.append("\n## 2. Hand Size Split on `NN_OP_N` (4p)\n")
        parts.append(_md_table(v2["tighter_hands"]))
        parts.append("\n## 3. Replacement Order & Scaling (6p, `NN_OP_N`)\n")
        parts.append(_md_table(v2["replacements"]))
        parts.append("\n## 4. Mixed-Skill Families (Optimal Adults vs. Casual/Kid 1-Op)\n")
        parts.append(_md_table(v2["skill_profiles"], include_adult_win=True))
        parts.append("\n## 5. Team Play Modes (`NN_OP_N`, 4N/2O)\n")
        parts.append(_md_table(v2["team_modes"]))

    if v1_path.exists():
        v1 = json.loads(v1_path.read_text())["sections"]
        parts.append("\n## Baseline (v1) Layout Comparison (5N/3O)\n")
        parts.append(_md_table(v1["layouts"]))

    return "\n\n".join(parts) + "\n"


def build_printable_decks_page() -> str:
    return f"""# Printable A4 Card Decks

NumUp uses a **104-card deck**:
- **60 Number Cards**: 6 copies each of `0`–`9` (with orientation underlines on both center and corner `6` and `9` digits).
- **44 Operation Cards**: `14 × +` (sky blue), `14 × −` (emerald), `10 × ×` (amber), `6 × ÷` (violet) — matching the **NumUp** logo palette and labeled `OPERATOR` so they remain distinct even in black-and-white printing.

## Download Ready-to-Print PDFs

| Edition | Download | Card Size (2:3) | Grid | A4 Pages |
|---|---|---|---|---|
| **Compact Playtest Deck** | [numup_cards_a4_compact.pdf]({RAW_BASE}/reports/numup_cards_a4_compact.pdf) | `30 mm × 45 mm` | 5 × 6 (30/page) | 4 pages |
| **Standard Playing Card Deck** | [numup_cards_a4_standard.pdf]({RAW_BASE}/reports/numup_cards_a4_standard.pdf) | `60 mm × 90 mm` | 3 × 3 (9/page) | 12 pages |

## Printing & Guillotine Cutting Tips
1. Print at **100% / Actual Size** on A4 paper or 250–300 gsm cardstock (disable "Fit to Page").
2. Both PDFs use **`0 mm` shared cut lines** and **outer margin crop marks**, so every sheet cuts cleanly with a paper guillotine in a single pass per column and row.
3. In the Compact edition, Pages 1–2 contain all 60 Number cards and Pages 3–4 contain all 44 Operator cards.

## Regenerating the PDFs
```bash
pip install -r requirements.txt
python3 -m simulation.generate_cards_pdf
```
"""


def build_web_ui_page() -> str:
    return f"""# Online Multiplayer Web UI

NumUp includes a zero-dependency Python multiplayer web server (`ThreadingHTTPServer` + Server-Sent Events + SQLite) with a responsive drag-and-drop tabletop interface.

## Screenshots

### Tabletop Play (Equation Builder, Live Total & Scoreboard)
![NumUp Web UI — Active Tabletop Play]({RAW_BASE}/reports/assets/screenshots/web_active_play.png)

### Room Creation & Open Tables Dashboard
![NumUp Web UI — Create & Join Rooms Dashboard]({RAW_BASE}/reports/assets/screenshots/web_dashboard.png)

<details>
<summary>Sign-In & Registration Screen</summary>

![NumUp Web UI — Sign-In & Registration]({RAW_BASE}/reports/assets/screenshots/web_login.png)

</details>

## Launch Locally
```bash
python3 -m web.server --port 8080
```
Open **`http://localhost:8080`** in your browser.

## Key Features
- **Accounts & Stats**: Register and sign in (salted PBKDF2 passwords stored locally in `web/numup.db`).
- **Configurable Rooms (2–6 Players)**:
  - Table layouts: **Standard (`NN op N`)** or **Advanced BODMAS (`NN op N op N`)**
  - Timers: **Unlimited (No Timer)** or shared countdown clocks (`45s`, `60s`, `90s`, `120s`)
  - Division: **Exact Whole Numbers** or **Rounded (Kid Friendly)**
  - Table replacement order: **Catch-Up (`loser_last`)** or **Reward (`winner_last`)**
  - Host can **Abandon Room** from either the main dashboard or inside the room.
- **AI Bot Opponents**: Fill empty seats with bots at three skill levels:
  - **Novice (Kid)** — 1-op single-digit math
  - **Casual** — 1-op with compound digits
  - **Expert (Adult)** — full 2-op BODMAS solver
- **Drag-and-Drop Gameplay**:
  - Drag cards from your hand into the **Equation Builder** (or click to add).
  - Drag staged cards **left and right** to reorder, or drag them **back to your hand**.
  - Live **`YOUR TOTAL`** hero readout mirrors the **`TARGET`** hero above it—no paper required.
  - Optional discard of up to **1 unused Number + 1 unused Operator** before refilling.
  - Interactive **Table Replacement**: draw a Number or Operator card face up, inspect your hand, and drag it onto any highlighted table slot.
"""


def build_mobile_app_page() -> str:
    return f"""# Mobile & Desktop App (Flutter)

NumUp includes a native **Flutter** client in [`mobile/`]({REPO_BASE}/tree/main/mobile) targeting **Android**, **iOS**, **macOS**, **Windows**, and **Linux** with full NumUp rule parity.

## Screenshots (Android & iOS)

### Portrait — Home, Lobby & Active Play

| Android — Home / Foyer | iOS — LAN & Solo Room Lobby | iOS — Active Play (Portrait) |
| :---: | :---: | :---: |
| <img src="{RAW_BASE}/reports/assets/screenshots/mobile_android_home.png" alt="NumUp Android Home" width="240" /> | <img src="{RAW_BASE}/reports/assets/screenshots/mobile_ios_lobby.png" alt="NumUp iOS Lobby" width="240" /> | <img src="{RAW_BASE}/reports/assets/screenshots/mobile_ios_play_portrait.png" alt="NumUp iOS Active Play Portrait" width="240" /> |

### Landscape — 2-Column Play Mode with Always-Visible Scoreboard

| Android — Landscape Play | iOS — Landscape Play |
| :---: | :---: |
| <img src="{RAW_BASE}/reports/assets/screenshots/mobile_android_play_landscape.png" alt="NumUp Android Landscape Play" width="420" /> | <img src="{RAW_BASE}/reports/assets/screenshots/mobile_ios_play_landscape.png" alt="NumUp iOS Landscape Play" width="420" /> |

<details>
<summary>Android — Active Play (Portrait)</summary>

<p align="center">
  <img src="{RAW_BASE}/reports/assets/screenshots/mobile_android_play_portrait.png" alt="NumUp Android Active Play Portrait" width="280" />
</p>

</details>

## Key Features
- **Full Rule Parity**: `4N / 2O` fixed hands, strict BODMAS/PEMDAS, compound digits, negatives, Exact `+3` / Closest `+1` / All-In `+1`/`−1` / Time-Up `−1` (floored at `0`), optional `1N / 1O` hand discard before refill, and catch-up table replacement.
- **Host-Authoritative LAN Multiplayer**:
  - Embedded WebSocket server on the host device (`dart:io` `HttpServer`) — no internet or external server required.
  - Automatic Wi-Fi discovery via mDNS/Bonjour (`bonsoir`), in-app **QR code scanner** (`mobile_scanner`), or manual `IP:Port` join.
  - **5-second WebSocket heartbeat** detects disconnects, alerts players, and hands disconnected seats to an AI bot automatically.
- **Solo vs. AI Bots**: 4 configurable difficulty tiers (**Rookie**, **Casual**, **Sharp**, **Expert**) selectable directly on Lobby seat cards before or after adding a bot.
- **Responsive Game UI**:
  - **Portrait Mode**: Zero-scroll play stack (`Table` + `Equation Builder` + 6-card `Hand`) with `SafeArea`-protected Rules, Settings/Sound, and Scores sheets.
  - **Landscape Mode**: Automatic 2-column layout (**70% Left Play Stack | 30% Right Always-Visible Scoreboard**) and side-by-side Round Results & Optional Discard screen.
  - Synthesized audio effects, haptic feedback toggles, animated card flips, confetti celebrations, and visible app version in Settings.

## Building From Source (Step-by-Step by Platform)

### Common Prerequisites (All Platforms)
1. Install **Git** and the **Flutter SDK** (`>= 3.32` / Dart `^3.8.0`): <https://docs.flutter.dev/get-started/install>
2. Clone the repo and install Dart/Flutter packages:
```bash
git clone {REPO_BASE}.git
cd numup/mobile
flutter pub get
flutter doctor
```

---

### Android
**Requirements:** Java 17 (Temurin/OpenJDK) + Android SDK (`platform-tools`, Android SDK 35+).
```bash
# Run directly on a USB-connected phone (USB Debugging enabled) or emulator
flutter run -d android --release

# Or build a standalone release APK
flutter build apk --release
# Output: mobile/build/app/outputs/flutter-apk/app-release.apk

# Install or upgrade in-place over USB
adb install -r build/app/outputs/flutter-apk/app-release.apk
```

---

### iOS (iPhone / iPad)
Apple requires every iOS app installed on a physical device to be code-signed. You do **not** need a paid $99/yr Apple Developer account to build and install NumUp on your own iPhone/iPad—a **free Apple ID** works via Xcode (re-signed every 7 days). *All NumUp iOS plugins use Swift Package Manager, so CocoaPods is not required.*

**Requirements:** A Mac running macOS with **Xcode** installed (`xcode-select --install`, and open Xcode once to accept licenses).

1. Connect your iPhone/iPad via USB and enable **Developer Mode** on the device (*Settings → Privacy & Security → Developer Mode*).
2. Open the Xcode workspace:
   ```bash
   open ios/Runner.xcworkspace
   ```
3. In Xcode, select **Runner** → **Signing & Capabilities**:
   - Check **Automatically manage signing**.
   - Choose your **Apple ID (Personal Team)** under *Team*.
   - Change **Bundle Identifier** to a unique value (e.g. `com.yourname.numup`).
4. Build and install on your connected device (or click **Run ▶** in Xcode):
   ```bash
   flutter run -d ios --release
   ```
5. On your iPhone/iPad, trust your signing profile once:
   *Settings → General → VPN & Device Management → [Your Apple ID] → Trust*.

*(For an unsigned `.app` intended for sideloading tools such as AltStore/Sideloadly, run `flutter build ios --release --no-codesign`.)*

---

### macOS
**Requirements:** A Mac running macOS with **Xcode** installed.
```bash
# Run directly in release mode
flutter run -d macos --release

# Or build a standalone .app bundle
flutter build macos --release
# Output: mobile/build/macos/Build/Products/Release/numup_mobile.app
```
> **Running an unsigned GitHub Actions macOS download?** After extracting `numup-macos.zip`, either **Right-Click → Open** or remove the Gatekeeper quarantine attribute:
> ```bash
> xattr -cr /path/to/numup_mobile.app
> ```

---

### Windows
**Requirements:** Windows 10/11 + **Visual Studio 2022** with the **Desktop development with C++** workload.
```powershell
# Run directly in release mode
flutter run -d windows --release

# Or build a standalone Windows x64 bundle
flutter build windows --release
# Output: mobile\\build\\windows\\x64\\runner\\Release\\numup_mobile.exe
```
*(Keep the `.dll` files and `data\\` folder alongside `numup_mobile.exe`. If running an unsigned GitHub Actions `.zip`, click **More info → Run anyway** on SmartScreen.)*

---

### Linux
**Requirements:** Install GTK3, GStreamer, and C++ build tools (Ubuntu/Debian example):
```bash
sudo apt-get update
sudo apt-get install -y clang cmake ninja-build pkg-config \\
  libgtk-3-dev libgstreamer1.0-dev libgstreamer-plugins-base1.0-dev
```
Build and run:
```bash
flutter run -d linux --release

# Or build a standalone Linux x64 bundle
flutter build linux --release
./build/linux/x64/release/bundle/numup_mobile
```

---

### Static Analysis & Tests
```bash
cd mobile
flutter analyze && flutter test -r expanded
```

## Automated 5-Platform Builds (GitHub Actions)
The [`build-mobile.yml`]({REPO_BASE}/blob/main/.github/workflows/build-mobile.yml) workflow builds and uploads release artifacts for all 5 platforms on pushes, manual dispatches, and `v*` tags:

| Platform | Runner | Artifact | Notes |
|---|---|---|---|
| **Android** | `ubuntu-latest` | `numup-android.apk` | Ready to sideload on Android devices |
| **Linux x64** | `ubuntu-latest` | `numup-linux-x64.tar.gz` | Standalone Linux desktop bundle |
| **Windows x64** | `windows-latest` | `numup-windows-x64.zip` | Standalone Windows desktop bundle |
| **macOS** | `macos-latest` | `numup-macos.zip` | Unsigned `.app` bundle |
| **iOS** | `macos-latest` | `numup-ios-unsigned.ipa` | Unsigned (`--no-codesign`, iOS 15.5+) |

Pushing a version tag (e.g. `git tag v1.0.2 && git push origin v1.0.2`) automatically publishes all 5 archives to a GitHub Release.
"""


def build_sidebar() -> str:
    return """### NumUp Wiki
- [Home](Home)
- [Player Rulebook](Player-Rulebook)
- [Game Design Spec](Game-Design-Specification)
- [Balance Simulation Results](Balance-Simulation-Results)
- [Printable Card Decks](Printable-Card-Decks)
- [Online Multiplayer Web UI](Online-Multiplayer-Web-UI)
- [Mobile & Desktop App](Mobile-and-Desktop-App)
"""


def build_footer() -> str:
    return f"NumUp • Licensed under [GPLv3]({REPO_BASE}/blob/main/LICENSE.md) • Auto-generated from repository documentation"


def generate_wiki(out_dir: Path, repo_root: Path):
    out_dir.mkdir(parents=True, exist_ok=True)

    (out_dir / "Home.md").write_text(build_home(), encoding="utf-8")
    (out_dir / "_Sidebar.md").write_text(build_sidebar(), encoding="utf-8")
    (out_dir / "_Footer.md").write_text(build_footer(), encoding="utf-8")

    rulebook_src = repo_root / "RULEBOOK.md"
    if rulebook_src.exists():
        (out_dir / "Player-Rulebook.md").write_text(
            _rewrite_repo_links(rulebook_src.read_text(encoding="utf-8")),
            encoding="utf-8",
        )

    spec_src = repo_root / "DESIGN_SPEC.md"
    if spec_src.exists():
        (out_dir / "Game-Design-Specification.md").write_text(
            _rewrite_repo_links(spec_src.read_text(encoding="utf-8")),
            encoding="utf-8",
        )

    (out_dir / "Balance-Simulation-Results.md").write_text(
        build_balance_page(repo_root), encoding="utf-8"
    )
    (out_dir / "Printable-Card-Decks.md").write_text(
        build_printable_decks_page(), encoding="utf-8"
    )
    (out_dir / "Online-Multiplayer-Web-UI.md").write_text(
        build_web_ui_page(), encoding="utf-8"
    )
    (out_dir / "Mobile-and-Desktop-App.md").write_text(
        build_mobile_app_page(), encoding="utf-8"
    )

    pages = sorted(p.name for p in out_dir.glob("*.md"))
    print(f"Generated {len(pages)} wiki pages in {out_dir.resolve()}: {', '.join(pages)}")


def main():
    parser = argparse.ArgumentParser(description="Generate NumUp GitHub Wiki Markdown files")
    parser.add_argument("--out", default="wiki_build", help="Output directory for generated .md files")
    args = parser.parse_args()
    generate_wiki(Path(args.out), Path.cwd())


if __name__ == "__main__":
    main()
