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

## Building & Running From Source (By Platform)

### Common Prerequisites (All Platforms)

1. Install **Git** and the **Flutter SDK** (`>= 3.32` / Dart `^3.8.0`): <https://docs.flutter.dev/get-started/install>
2. Clone the repository and fetch Dart/Flutter packages:

```bash
git clone https://github.com/hrabbit/numup.git
cd numup/mobile
flutter pub get
```

Run `flutter doctor` to verify your platform toolchain is ready.

---

### Android

**Requirements:** Java 17 (Temurin/OpenJDK) + Android SDK (`platform-tools`, Android SDK 35+ via Android Studio or `sdkmanager`).

```bash
# Run directly on a USB-connected Android device (USB Debugging enabled) or emulator
flutter run -d android --release

# Or build a standalone release APK
flutter build apk --release
# Output: mobile/build/app/outputs/flutter-apk/app-release.apk

# Install (or upgrade in-place) over USB
adb install -r build/app/outputs/flutter-apk/app-release.apk
```

---

### iOS (iPhone / iPad)

Apple requires every iOS app installed on a physical device to be signed with an Apple certificate (even for free personal use). You do **not** need a paid $99/yr Apple Developer account to install NumUp on your own iPhone/iPad—a **free Apple ID** works via Xcode (re-signed every 7 days):

**Requirements:** A Mac running macOS with **Xcode** installed (`xcode-select --install`, then open Xcode once to accept licenses). *All NumUp iOS plugins use Swift Package Manager, so CocoaPods is not required.*

1. Connect your iPhone/iPad via USB and enable **Developer Mode** on the device (*Settings → Privacy & Security → Developer Mode*).
2. Open the Xcode workspace:
   ```bash
   open ios/Runner.xcworkspace
   ```
3. In Xcode, select **Runner** (left sidebar) → **Signing & Capabilities**:
   - Check **Automatically manage signing**.
   - Select your **Apple ID (Personal Team)** under *Team*.
   - Change **Bundle Identifier** to something unique (e.g. `com.yourname.numup`).
4. Build and install directly from the terminal (or press **Run ▶** in Xcode):
   ```bash
   flutter run -d ios --release
   ```
5. On your iPhone/iPad, trust your signing profile once:
   *Settings → General → VPN & Device Management → [Your Apple ID] → Trust*.

*(To build an unsigned `.app` for sideloading tools like AltStore/Sideloadly: `flutter build ios --release --no-codesign`.)*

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

> **Using an unsigned GitHub Actions macOS build?** macOS Gatekeeper blocks unsigned `.app` downloads by default. After unzipping `numup-macos.zip`, either **Right-Click → Open** or clear the quarantine flag:
> ```bash
> xattr -cr /path/to/numup_mobile.app
> ```

---

### Windows

**Requirements:** Windows 10/11 + **Visual Studio 2022** with the **Desktop development with C++** workload installed.

```powershell
# Run directly in release mode
flutter run -d windows --release

# Or build a standalone Windows release bundle
flutter build windows --release
# Output: mobile\build\windows\x64\runner\Release\numup_mobile.exe
```

*(Note: Keep all `.dll` files and the `data/` folder alongside `numup_mobile.exe` when copying/distributing. If running an unsigned GitHub Actions `.zip`, click **More info → Run anyway** on the Windows SmartScreen prompt.)*

---

### Linux

**Requirements:** Debian/Ubuntu packages (or distro equivalents):

```bash
sudo apt-get update
sudo apt-get install -y clang cmake ninja-build pkg-config \
  libgtk-3-dev libgstreamer1.0-dev libgstreamer-plugins-base1.0-dev
```

Build and run:

```bash
# Run directly in release mode
flutter run -d linux --release

# Or build a standalone Linux x64 bundle
flutter build linux --release
./build/linux/x64/release/bundle/numup_mobile
```

---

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
