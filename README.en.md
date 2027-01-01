<h1 align="center">Master Duel Tracker</h1>

<p align="center">
  <strong>MDTracker</strong> · Windows x64 · <a href="README.md">简体中文</a> / English
</p>

<p align="center">
  <a href="https://github.com/SaberElixis/MDTracker/releases/download/v0.3.7/MDTracker-Setup-v0.3.7-x64.exe"><strong>Download installer</strong></a>
  &nbsp; · &nbsp;
  <a href="https://github.com/SaberElixis/MDTracker/releases/download/v0.3.7/MDTracker-Portable-v0.3.7-x64.exe"><strong>Download portable EXE</strong></a>
  &nbsp; · &nbsp;
  <a href="https://github.com/SaberElixis/MDTracker/releases/tag/v0.3.7">v0.3.7 release notes and checksums</a>
</p>

MDTracker reads the Yu-Gi-Oh! Master Duel game window to record the coin toss, actual turn order, match mode and result. After a session, filter your history to see how often you won going first or second in Ranked, Event or Casual matches.

![MDTracker v0.3.7 showing 13 duels over seven days, five wins going first, three going second and one pending duel](docs/preview-en.png)

*The screenshots use sample data. A new profile starts with an empty history. Tracking is off at every launch.*

## Track your first duel

1. **Choose one download.** The installer adds a Start menu entry, an optional desktop shortcut and an uninstaller. The portable EXE runs directly. Both include Python, MaaFramework and the recognition models. Close any running copy before upgrading.
2. **Click English** at the top of the installer or main window. The app remembers your choice. You can change the interface language independently of the game.
3. **Click Start before matchmaking.** Open the Steam game and enter the lobby for the mode you want to play. On the first run, allow time for the models to load. Wait for **Window capture** or **Screen capture** under **Live duel** before joining the queue.
4. **Play as usual.** The tracker creates a pending row when it detects the toss or turn order. It updates that row when the duel ends. Leaving the result visible for a couple of seconds can help with brief transitions.
5. **Click Pause** when you finish or before watching replays. Switching to a browser hides the overlay, but tracking can continue in the background.

For best results, use Windows 10 or 11 x64 with the Steam client in a window or borderless mode at 16∶9 and 1280 × 720 or higher.

## Check your session in game

| Compact strip | Hold <kbd>Alt</kbd> for details |
| :---: | :---: |
| ![Compact strip showing Ranked, three wins and two losses](docs/strip-en.png) | ![Expanded session panel showing coin toss, turn order and results](docs/overlay-en.png) |
| The strip fades out near the pointer and lets clicks through. | See counts and win rates, drag the panel or control tracking. Release Alt to collapse. |

The overlay appears only when the game is in the foreground. It fits into free space outside the game window if possible. Otherwise it sits near the top edge. Hold <kbd>Alt</kbd> and drag to reposition it for the session. Click × to disable it and **Show overlay** in the main window to bring it back.

**Session totals start at launch.** Pausing, switching windows or filtering your history leaves those totals intact. Restarting the app resets the session and keeps your history.

## Review your matches

The dashboard opens on the last seven local calendar days, including today. To review **this month's Ranked matches**, click **Month** in Overview, then **Mode ▾ → Ranked** in History. The overview, last ten duels and history table update together. Select **All modes** to remove the mode filter.

- **Mode detection** uses the lobby title, season, tier and event information. The tracker locks in the mode at the opening. Old records and duels without enough evidence appear as a dash and are grouped under **Unclassified**.
- **Custom dates** let you choose one day or click a second date for an inclusive range. Click **Apply**. Duels that finish after midnight keep the date when the tracker first recorded them.
- **Export CSV** writes your entire history in the current interface language. The columns are Time, Coin toss, Turn, Result and Mode. Filters affect only the dashboard.

<details>
<summary>See the date picker</summary>

![Selecting a date range across two months](docs/dates-en.png)

</details>

### Why do 13 duels count as 12 results?

The screenshot shows eight wins, four losses and one pending duel. The final coin toss is known, so it counts before that duel ends.

| Metric | Calculation | Example |
| --- | --- | ---: |
| Win rate | Wins / completed duels | 8 / 12 = 66.7% |
| Coin toss | Tosses won / known tosses | 7 / 13 = 53.8% |
| Going first | Wins going first / completed duels going first | 5 / 7 = 71.4% |
| Going second | Wins going second / completed duels going second | 3 / 5 = 60.0% |

Draws count as completed duels. An unknown toss or turn order affects only the corresponding metric. If you win the toss, choose to go second and win, the tracker counts a toss win and a win going second. It records the actual turn order and cannot tell whether a timeout made the choice for you.

## Find, move or back up your data

Click **Data folder** to open the active database folder. The installer and portable EXE share history and preferences for the current Windows account. Changing the install directory leaves the database in place. Uninstalling preserves your records.

| File | Default location |
| --- | --- |
| SQLite history | `%LOCALAPPDATA%\MDTracker\战绩.db` |
| Custom folder setting | `%LOCALAPPDATA%\MDTracker\战绩目录.txt` |
| Language preference | `%LOCALAPPDATA%\MDTracker\language.txt` |
| Recognition log | `%LOCALAPPDATA%\MDTracker\识别诊断.log` |

<details>
<summary>Move your history to another drive</summary>

![Selecting a new folder for duel history](docs/storage-en.png)

Choose **Storage → Browse → Save changes**. The app copies and verifies all records before switching to the new folder. The old database stays as a backup. Logs and preferences stay in their default location.

If the destination contains a valid database, the app asks before renaming it to a timestamped backup. **The two histories stay separate.** If the drive is disconnected at startup, reconnect it or locate your existing database when prompted.

</details>

<details>
<summary>Back up your history or switch PCs</summary>

1. Open **Data folder** on both PCs. Older folder-based builds may keep the database beside the launcher.
2. Exit both copies of MDTracker and back up both databases.
3. Copy the original `战绩.db` into the destination data folder. Leave the old path preference behind. Replacing a database does not merge the records.
4. Reopen the app and select **All** and **All modes** to check your history.

</details>

## Recognition and troubleshooting

MaaFramework processes the game window locally. MDTracker does not save automatic screenshots, read game process memory or send game inputs. Mode detection reuses existing frames. During ordinary play, capture targets an interval of about 0.64 seconds. Short bursts help detect openings, results and surrender confirmations. See the [performance and test notes in Chinese](docs/performance.md).

| Symptom | What to check |
| --- | --- |
| Overlay missing | Enable it, focus the game and move the pointer away. Hold Alt to expand. Exclusive fullscreen can cover the overlay. Try borderless mode. |
| A duel is missing | Clear both filters. If loading fails before play and the tracker confirms a return to the lobby, it removes the canceled opening from the totals. |
| A surrender happened quickly | The tracker checks result text, confirmation clicks and the return to the lobby. Opening or canceling the menu alone does not count as a loss. Relevant click positions stay briefly in memory. |
| A result stays pending | Without reliable evidence after play begins, the app keeps the row. Use **Set result** on that row to avoid creating a duplicate. |
| A prompt is repeatedly missed | Use **Test image** on a full game screenshot. This test leaves history untouched. Brief transitions, obstructions and UI updates can affect recognition. |

When [reporting an issue](https://github.com/SaberElixis/MDTracker/issues), include the app version, game language, resolution and reproduction steps. Remove player names, IDs and personal paths from screenshots and logs before sharing.

## Run from source

Use Python 3.12 x64 with Tcl/Tk on Windows x64. Open PowerShell at the repository root.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

<details>
<summary>Test, build and publish</summary>

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe app.py --self-test
.\.venv\Scripts\python.exe build.py
.\.venv\Scripts\python.exe installer\build_setup.py
```

The build verifies resources and tests the packaged EXE. Building the installer also requires Python 3.12's `msilib` and the .NET Framework 4.x C# compiler. Output goes to `dist\`. The executables are unsigned. Compare `Get-FileHash -Algorithm SHA256 -LiteralPath .\MDTracker-Setup-v0.3.7-x64.exe` with `SHA256SUMS.txt` from the same release.

Manual runs of [Build Windows EXE](https://github.com/SaberElixis/MDTracker/actions/workflows/windows.yml) produce downloadable artifacts. Pushing a stable tag matching the app version to the upstream repository publishes a release after tests, builds and checksum verification pass.

</details>

## License and credits

Project code is licensed under [Apache License 2.0](LICENSE). Thanks to [MaaFramework](https://github.com/MaaXYZ/MaaFramework), MaaCommonAssets, PaddleOCR and MasterDuelCoin. See [third-party notices](licenses/NOTICE.md) for components, models, templates and artwork.

This is an unofficial tool with no affiliation to KONAMI. Game names, trademarks and original artwork belong to their respective owners.
