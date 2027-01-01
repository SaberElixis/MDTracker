# Master Duel Tracker

[简体中文](README.md) · [Windows downloads](https://github.com/SaberElixis/MDTracker/releases/latest) · [Release notes](RELEASE_NOTES.md)

Track coin tosses, turn order and results in Yu-Gi-Oh! Master Duel on Windows. Compare your win rate going first and going second, with a separate record of how often you won the toss.

![English dashboard with sample duels](docs/preview-en.png)

## Get started

1. Download **MDTracker-Setup-v0.3.6-x64.exe** for the installer or **MDTracker-Portable-v0.3.6-x64.exe** to run directly. Both include MaaFramework and the OCR models. Close any running copy before upgrading. The executables are unsigned. You can compare the output of `Get-FileHash .\MDTracker-Setup-v0.3.6-x64.exe` in PowerShell with the release's `SHA256SUMS.txt`.
2. Click **English** at the top of the installer or app. The default is Simplified Chinese. Use **简体中文** to switch back. Both editions share the language preference in `%LOCALAPPDATA%\MDTracker\language.txt`. System dialogs use your Windows language. Switching the interface leaves game recognition, saved data and the current duel intact.
3. Open the game and click **Start** before matchmaking. Tracking is off at each launch. Wait for **Window capture** or **Screen capture** before starting your first duel. Keep the result screen visible for a couple of seconds when possible.
4. Click **Pause** to stop capture. Hiding the overlay or switching to another window does not pause tracking.

Use Windows 10 or 11 x64 and the Steam client, preferably in a 16:9 window or borderless mode at 1280 × 720 or higher. Recognition primarily targets Simplified Chinese and English game screens. Very short transitions, effects and game updates can cause missed detections.

## Read your stats

**Overview** and **History** default to the last seven local calendar days. Click **Custom** to select a single date or a range. Each duel keeps its opening date even if it finishes after midnight. **Export CSV** includes all dates in the current interface language.

- **Coin toss** shows tosses won over known tosses. Winning the toss gives a choice of turn order.
- **Going first** and **Going second** show wins over completed duels in each position, including draws in the denominator. Pending duels do not change these win rates.
- **Live duel** shows the current phase and the ten most recent results in your selected period. The latest result is on the right.
- **Test image** checks a screenshot without writing to history. **Edit** corrects a record. **Reset duel** stops following the current duel and leaves existing history intact.

![Draggable session overlay with sample data](docs/overlay-en.png)

The light interface renders text at the Windows display scale. The overlay appears only while the game is in the foreground. It starts near the upper right and follows the game window when you move it. Drag to reposition it. Click **×** to hide it and **Show overlay** to bring it back. Session counts start over when you restart the app and are independent of the date filter.

## Interrupted duels and privacy

During an active duel the tracker briefly checks relevant menu clicks in the foreground game to help recognize quick surrenders. Opening or canceling the menu alone does not count as a loss. When loading fails after a toss, a confirmed return to the lobby without evidence of gameplay removes that opening from pending totals. A timeout alone does not remove a duel.

Screenshots and click locations are not saved. The app uses local SQLite storage at `%LOCALAPPDATA%\MDTracker\战绩.db` by default. Choose **Storage → Browse → Save changes** to copy history to another folder. The old database remains as a backup. Existing destination records are backed up after confirmation and are not merged. Use **Data folder** to find the active file. Close the app before copying it to another PC. Uninstalling preserves your records.

## Build from source

On Windows x64, use Python 3.12 x64 with Tcl/Tk and the .NET Framework 4.x compiler.

```powershell
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python build.py
python installer/build_setup.py
```

Manual runs of **Build Windows EXE** produce downloadable artifacts. Pushing a stable version tag matching the application version to the upstream repository builds and publishes a release after tests and checksum verification.

Unofficial project, unaffiliated with KONAMI. See [LICENSE](LICENSE) and [third-party notices](licenses/NOTICE.md).
