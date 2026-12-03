# GameLauncher-Inter Arcade

Inter Arcade is a Windows arcade launcher for browsing and starting desktop games and Unity WebGL games. Its catalog is built from `game.json` manifests, so games can be added without editing a hard-coded list. The launcher includes a carousel interface, keyboard and Xbox-compatible gamepad controls, and a keyboard-accessible form for copying new game folders into the project.

---

## 🚀 Getting Started

### Prerequisites

- **Windows** — the startup scripts and desktop-game window management are Windows-specific.
- **Python 3** available on `PATH`. The included start script runs `pythonw`.
- The Python **`validators`** package.
- **Google Chrome** is preferred for kiosk mode. **Microsoft Edge** is used if Chrome is not found; the launcher's startup does not change your default browser.
- Enough disk space for the complete game folders you add.

### Setup & Run Instructions

1. **Clone the repository:**
   ```sh
   git clone https://github.com/Efel22/GameLauncher-InterArcade.git
   cd GameLauncher-InterArcade
   ```
2. **Install the Python dependency:**
   ```powershell
   py -m pip install validators
   ```
   If `py` is not available, use `python -m pip install validators`.
3. **Start the launcher** from the repository root:
   ```powershell
   .\LauncherInternship\Launcher\__start_launcher.bat
   ```
   The batch file starts the local server and opens the launcher in Chrome kiosk mode, or Edge fullscreen kiosk mode as a fallback. It restarts the server if it exits unexpectedly.
4. **Stop the launcher** with:
   ```powershell
   .\LauncherInternship\Launcher\__stop_launcher.bat
   ```
   This stops the launcher watchdog/server and kiosk browser windows. Regular browser windows are not targeted.

For console output while developing, run `python .\LauncherInternship\Launcher\__launcher.py` instead. It starts the same server and also attempts to open the kiosk browser. The launcher is served at **http://127.0.0.1:8765/**.

---

## ✨ Features

- **Dynamic game catalog:** The launcher reads `game.json` manifests from `ArcadeGames/` and `LauncherInternship/Launcher/WebGLGames/`. A game is listed only if its manifest, launch file, and poster are valid and present.
- **Carousel interface:** Browse game posters and launch the selected game.
- **Keyboard controls:** Use the left and right arrow keys to browse and **Enter** to launch.
- **Gamepad controls:** Use a connected browser-supported gamepad's D-pad or left stick to browse and **A** to launch the selected game.
- **Command menu:** Press **Ctrl+Shift+A** to open a keyboard-navigable list of commands: change text size, add a game, or edit a game.
- **Text-size preference:** Choose small, default, or large launcher text. The selection is saved in this browser on this computer.
- **Add-game dialog:** Add either a Windows executable game or a WebGL game without manually writing its manifest.
- **Edit-game dialog:** Replace a game's complete installed files folder, update its poster, or do both.
- **Windows game launching:** Starts the selected executable and attempts to bring its game window to the foreground, including windows created by child processes.
- **WebGL game serving:** Serves local game files over HTTP and navigates the existing launcher kiosk window to a shared wrapper with a **Close Game** button. Closing the game returns to the launcher in the same window.
- **Kiosk startup:** Starts Chrome in kiosk mode when installed; Edge fullscreen kiosk mode is the fallback. The system's default browser setting is left unchanged.

## 🖥️ Screens & Controls

- **Game carousel:** The centered poster is selected. Use the on-screen arrows, keyboard arrows, or gamepad D-pad/left stick to browse.
- **Launch:** Click a game card, press **Enter**, or press gamepad **A**.
- **Commands:** Press **Ctrl+Shift+A**, use the up and down arrows to choose a command, and press **Enter**. **Esc** closes the menu. Gamepad controls browse and launch games; they do not open the command menu.
- **Change text size:** Choose **Small**, **Default**, or **Large** and apply. The choice is kept in this browser's local storage.
- **Add a game:** Choose the command from the menu, then select the game folder, launch file, and poster.
- **Edit a game:** Choose the game to edit. Select a replacement folder to replace all installed files, a poster to change its artwork, or both. Leave either optional input empty to keep the current files or poster. A replacement folder must contain the complete build and its supporting files.
- **Loading screen:** Desktop-game launches show a short cartridge/loading animation while the server starts the executable.

---

## 🎮 Adding Games

### Add a game with the launcher

1. Start the launcher, press **Ctrl+Shift+A**, and choose **Add game**.
2. Enter the game's display name and optional type/category.
3. Choose **Windows executable** or **WebGL game**.
4. Select the **complete game folder**. The launcher copies its files; it does not move or delete the original.
5. Select the correct `.exe` (Windows) or main `.html` page (WebGL) from the entry-point list.
6. Select a poster image (`.png`, `.jpg`, `.jpeg`, `.webp`, or `.gif`) and choose **Add game**.
7. Keep the launcher server running until the upload and catalog refresh finish.

The launcher installs desktop games under `ArcadeGames/` and WebGL games under `LauncherInternship/Launcher/WebGLGames/`. It copies the poster into `LauncherInternship/assets/images/posters/`, creates a `game.json` manifest, and refreshes the carousel. A game name that would collide with an existing installed game or poster must be changed before adding.

### Add a game manually

Create a `game.json` inside the game's folder. Paths to the launch file are relative to that manifest; the poster filename is relative to the shared posters directory.

**Windows executable** — for example, `ArcadeGames/MyGame/game.json`:

```json
{
  "name": "My Game",
  "type": "Adventure",
  "exe": "files/MyGame.exe",
  "poster": "my-game.png"
}
```

**WebGL game** — for example, `LauncherInternship/Launcher/WebGLGames/MyWebGLGame/game.json`:

```json
{
  "name": "My WebGL Game",
  "type": "Puzzle",
  "html": "Build/index.html",
  "poster": "my-webgl-game.png"
}
```

The paths above are examples: set `exe` or `html` to the actual relative path inside the game folder, and put the matching poster file in `LauncherInternship/assets/images/posters/`. `name` is required; `type` is optional and defaults to `Game`. The Windows launch file must be an existing `.exe`; the WebGL entry point must be an existing `.html` page. Keep all supporting files from the original build together.

The catalog is rescanned when the launcher loads and after a successful add. If you manually add or change a manifest while the launcher is open, reload the launcher page to refresh the catalog.

### Edit an installed game

1. Press **Ctrl+Shift+A** and choose **Edit game**.
2. Select the Windows or WebGL game to update.
3. To replace its files, select the **complete replacement build folder** and choose the correct `.exe` or `.html` entry point. The replacement removes the old installed game folder, so include all required runtime files.
4. To change only the poster, leave the replacement folder empty and select a poster image. You may also select both a replacement folder and poster.
5. Choose **Save changes** and wait for the update to finish.

The game's display name and type are not changed by this form. If no files or poster need changing, cancel instead of saving.

---

## 🌐 WebGL Games & Closing

WebGL game files are stored under `LauncherInternship/Launcher/WebGLGames/` and are served from the launcher's local HTTP server. Do not open a Unity WebGL `index.html` directly as a `file://` page; WebGL builds commonly need to be served over HTTP to load their data and framework files correctly.

When a WebGL game is launched, the launcher navigates the existing kiosk window to a shared wrapper with a **Close Game** button. The browser stays in the same window and fullscreen mode; selecting **Close Game** returns to the launcher. Chrome kiosk mode is preferred at startup; if Chrome is not installed, Edge fullscreen kiosk mode is used. Because the game shares the launcher window and browser profile, its browser storage uses the launcher's profile.

**A game's own X/close control may still only end gameplay.** That is the current behavior of Inter Tiger Adventures. Use the wrapper's **Close Game** button to close the WebGL kiosk window; no Unity source changes are required.

---

## 🛠️ Tech Stack

- **Python 3** — local HTTP server, game discovery, uploads, and launching Windows executables.
- **Python standard library** — HTTP server, filesystem handling, subprocesses, and Windows process/window APIs.
- **`validators`** — URL detection in launch requests.
- **HTML, CSS, and vanilla JavaScript** — launcher interface, carousel, keyboard/gamepad input, and add-game form.
- **Unity WebGL builds** — games are served as exported build files; the Unity editor project/source is not included by the launcher.

No Node.js build step or database is used. Game catalog data comes from the files and manifests on disk.

## 📁 Project Structure

```text
GameLauncher-InterArcade/
├── ArcadeGames/                         # Windows games and their manifests
├── LauncherInternship/
│   ├── Launcher/
│   │   ├── __launcher.py                # Active server and launch entry point
│   │   ├── __start_launcher.bat         # Starts/restarts server and kiosk browser
│   │   ├── __stop_launcher.bat          # Stops launcher processes
│   │   ├── launcher.html                # Launcher page and add-game dialog
│   │   ├── launcher_scripts.js          # Catalog, controls, and upload UI
│   │   ├── css/                         # Launcher, command-menu, and dialog styles
│   │   └── WebGLGames/                  # WebGL builds and manifests
│   └── assets/
│       ├── font/                        # Bundled typefaces
│       ├── images/launcher/             # Branding and interface artwork
│       └── images/posters/              # Game posters referenced by manifests
├── tests/
│   └── test_launcher_game_edit.py       # Game-edit API regression tests
└── README.md
```

`launcher_server.py` is also present as an older server file; the included Windows start script runs `__launcher.py`.

---

## ⚙️ Server & Game Data

- The local server binds to **127.0.0.1:8765**; it is intended to be used on the same computer as the launcher.
- `GET /games` returns the discovered catalog.
- `POST /launch` starts a desktop executable and asks Windows to bring its game window forward, or opens a WebGL URL in Chrome/Edge kiosk mode and attempts to bring that kiosk window forward.
- `POST /close-webgl` closes the active WebGL kiosk window when requested by the game wrapper.
- `POST /games/edit` replaces a selected game's installed files and/or poster after validating the submitted game entry point.
- The add-game form uploads the selected files to a temporary staging folder, checks the selected entry point and poster, and then installs the game and manifest.
- Add-game write requests require a same-origin request from the local launcher page. Unsafe relative upload paths and unsupported poster extensions are rejected.
- `launcher_log.txt` records startup and server output. The start script rotates it to `launcher_log.old.txt` when it exceeds 5 MB.

Game folders and builds can be large. Keep the complete runtime files together, and make sure the computer has enough free disk space before copying a game through the add form.

---

## 🧰 Troubleshooting

- **The launcher does not start:** Confirm Python is installed and available on `PATH`, install `validators`, and check `LauncherInternship/Launcher/launcher_log.txt`.
- **The server cannot bind to port 8765:** Another process may already be using the port. Stop the previous launcher instance before starting another.
- **A game is missing from the carousel:** Check that its `game.json` is valid JSON, its launch file exists at the stated relative path, and its poster exists in `assets/images/posters/`. Reload the launcher after manual changes.
- **A desktop game does not start or appear in front:** Confirm the selected `.exe` and all supporting files are present. Some games use launchers or anti-cheat software that may not allow the game window to be detected or focused automatically.
- **A WebGL game shows a loading or missing-file error:** Make sure the manifest points to the correct HTML page and the full Unity build folders (`Build/`, `TemplateData/`, and any required assets) were copied. Keep the local server running.
- **A WebGL game does not open:** Confirm Chrome or Edge is installed. WebGL launches require one of these browsers for kiosk fullscreen; the launcher will not fall back to a normal default-browser tab.
- **Adding a game fails:** Keep the server running, check free disk space, choose the actual `.exe`/`.html` entry point and a supported poster format, and use a unique game name.
- **The game's X ends the game but leaves the page open:** This depends on the game's own exit behavior. Close its tab/window with the browser's close control. **Alt+F4** closes the active browser window and may also close the launcher if both pages share it.

---

## ⚠️ Limitations

- The launcher scripts and Windows executable launching are Windows-specific.
- Chrome is preferred and Edge is the fullscreen kiosk fallback for WebGL. WebGL launch requires at least one of them to be installed.
- Gamepad support depends on browser Gamepad API support and a connected controller. The add-game shortcut requires a keyboard.
- The add-game interface relies on Chromium's directory-upload support (`webkitdirectory`), available in Chrome and Edge.
- A `game.json` manifest registers a build; it does not install prerequisites, repair a broken build, or include missing game files.
- The launcher does not include the Unity source projects for its WebGL builds.
- Run the game-edit API regression tests with `python -m unittest discover -s tests -v`.

## 📚 License

No project license file is currently included. Check the licenses and usage terms for each game and bundled asset before redistributing them.
