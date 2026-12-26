<p align="center">
  <img src="assets/images/numup_logo.png" alt="NumUp Logo" width="180">
</p>

# NumUp Mobile & Desktop (Flutter)

Native **Android**, **iOS**, **macOS**, **Windows**, and **Linux** client for **NumUp** — the 2–6 player simultaneous math card game. Supports **Solo vs. AI Bots** and **Host-Authoritative LAN Multiplayer** over local Wi-Fi with zero external servers required.

## Screenshots (Android & iOS)

| Android — Home / Foyer | iOS — Room Lobby | iOS — Active Play (Portrait) |
| :---: | :---: | :---: |
| <img src="../reports/assets/screenshots/mobile_android_home.png" alt="Android Home" width="220" /> | <img src="../reports/assets/screenshots/mobile_ios_lobby.png" alt="iOS Lobby" width="220" /> | <img src="../reports/assets/screenshots/mobile_ios_play_portrait.png" alt="iOS Active Play" width="220" /> |

| Android — Landscape Play (Always-Visible Scoreboard) | iOS — Landscape Play (Always-Visible Scoreboard) |
| :---: | :---: |
| <img src="../reports/assets/screenshots/mobile_android_play_landscape.png" alt="Android Landscape" width="400" /> | <img src="../reports/assets/screenshots/mobile_ios_play_landscape.png" alt="iOS Landscape" width="400" /> |

## Features

- **Full NumUp Rule Parity**
  - Fixed **4 Number (0–9) + 2 Operator (`+`, `−`, `×`, `÷`)** hands, strict **BODMAS/PEMDAS** precedence, compound digits, negatives allowed, and configurable division rules (`Exact Integer` / `Round Nearest`).
  - **Scoring (First to 15)**: Exact `+3`, Closest `+1`, **All-In** (all 6 cards used) `+1` bonus on win / `−1` penalty on miss, and **Time Up** `−1` penalty (all scores floor at `0`).
  - **Optional Hand Discard**: Discard up to 1 unused Number and 1 unused Operator before refilling back to `4N / 2O`.
  - **Catch-Up Table Replacement**: Configurable `Loser Last` / `Winner Last` turn order, `NN op N` / `NN op N op N` table layouts, and configurable round & replacement timers (including Unlimited).
- **LAN Multiplayer & Solo vs. Bots**
  - **Host-Authoritative WebSocket Server** embedded directly on the host device (`dart:io` `HttpServer`).
  - **Automatic Wi-Fi Discovery** via mDNS/Bonjour (`bonsoir`), **in-app QR code scanner** (`mobile_scanner`), or **manual IP:Port** entry.
  - **5-second WebSocket Heartbeat**: Detects disconnects, alerts remaining players, and automatically hands disconnected seats to an AI bot so games never stall.
  - **4 AI Bot Tiers** (`Rookie`, `Casual`, `Sharp`, `Expert`) configurable directly in the Lobby before or after adding a bot.
- **Responsive Game UI**
  - **Portrait Mode**: Zero-scroll play stack (`Table` + `Equation Builder` + 6-card `Hand`) with drag-and-drop or tap placement and a `SafeArea`-protected Scores bottom sheet.
  - **Landscape Mode**: Automatic 2-column layout (**70% Left Play Stack | 30% Right Always-Visible Scoreboard**) plus a side-by-side Round Results & Optional Discard screen.
  - **Polish**: Synthesized audio feedback, haptic feedback toggles, animated card reveals, and confetti celebrations.

## Project Structure

```text
mobile/
├── assets/
│   ├── images/          # NumUp logo & card watermark
│   └── sounds/          # Royalty-free synthesized WAV sound effects
├── lib/
│   ├── core/            # Pure Dart models, BODMAS solver, game engine & app_version.dart
│   ├── net/             # LAN host WebSocket server, mDNS discovery & GameSession controller
│   ├── screens/         # Home/Foyer, Lobby, Active Play (Portrait & Landscape), QR Scanner
│   ├── services/        # Player profile persistence & sound/haptics service
│   ├── theme/           # Dark tabletop theme & styling
│   └── widgets/         # 2:3 PlayingCardWidget & animated FlipRevealCard
└── test/
    └── numup_test.dart  # Engine, solver, LAN WebSocket, version sync & Portrait/Landscape UI tests
```

## Getting Started

### Prerequisites

- **Flutter SDK** (`>= 3.32` / Dart `^3.8.0`)
- **Android**: Android SDK & platform-tools (for Android builds/emulators)
- **iOS / macOS**: Xcode & CocoaPods (macOS only)
- **Windows Desktop**: Visual Studio 2022 with "Desktop development with C++" workload
- **Linux Desktop**: `clang`, `cmake`, `ninja-build`, `pkg-config`, `libgtk-3-dev`, `libgstreamer1.0-dev`

### Install Dependencies & Run

```bash
cd mobile
flutter pub get

# Run on a connected device or desktop target
flutter run -d android
# or: flutter run -d linux / flutter run -d windows / flutter run -d macos / flutter run -d ios
```

### Build Android Release APK

```bash
cd mobile
flutter build apk --release
```

The signed release APK is output to:

```text
mobile/build/app/outputs/flutter-apk/app-release.apk
```

To install over an existing build via USB:

```bash
adb install -r mobile/build/app/outputs/flutter-apk/app-release.apk
```

### Automated Multi-Platform Builds (GitHub Actions)

The [`.github/workflows/build-mobile.yml`](../.github/workflows/build-mobile.yml) workflow automatically builds and uploads artifacts for all 5 platforms:

- **Android** (`numup-android.apk`)
- **Linux x64** (`numup-linux-x64.tar.gz`)
- **Windows x64** (`numup-windows-x64.zip`)
- **macOS** (`numup-macos.zip`)
- **iOS (Unsigned)** (`numup-ios-unsigned.ipa`, built with `--no-codesign`)

Pushing a version tag (e.g. `git tag v1.0.1 && git push origin v1.0.1`) publishes all 5 archives directly to a GitHub Release.

## Testing & Analysis

```bash
cd mobile
flutter analyze
flutter test -r expanded
```

The test suite verifies:
- BODMAS evaluation, negative values, compound digits, and AI solver tiers
- Scoring rules (Exact, Closest, All-In `+1`/`−1`, Time-Up `−1` floored at `0`)
- Full round lifecycle (`SOLVING → CYCLING → REPLACING → next round`)
- Loopback LAN Host ↔ Guest WebSocket synchronization and `numup://` QR URI parsing
- Full-phase UI widget tests in both **Portrait (`375×667`)** and **Tight Landscape (`667×320`)**
- Version sync between `pubspec.yaml` and `lib/core/app_version.dart`

## Versioning

App version (`major.minor.patch+buildNumber`) is defined in [`pubspec.yaml`](pubspec.yaml) and mirrored in [`lib/core/app_version.dart`](lib/core/app_version.dart) (displayed in the **Settings / Sound** sheet). A unit test ensures both stay in sync.

## License

Licensed under the **GNU General Public License v3.0 (GPLv3)** — see [`../LICENSE.md`](../LICENSE.md).
