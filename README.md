# LauncherInternado

## Adding games to the launcher

Press **Ctrl+Shift+A** in the launcher to open the keyboard-accessible
add-game form. Select the complete game folder, choose the correct `.exe` from
the list, and select a poster image. To add a WebGL game, choose **WebGL game**,
select its build folder and main HTML page (usually `index.html`), then select
a poster. The launcher copies all files and the image into the appropriate
game and poster directories, creates the manifest, and refreshes the carousel.
Keep the terminal open while the files upload.

The catalog is built from `game.json` manifests, not a hard-coded JavaScript
list. A game appears only when its executable or WebGL page and poster image
both exist. For manual setup, a Windows game's manifest in its folder under
`ArcadeGames` looks like this:

```json
{
  "name": "My Game",
  "type": "Adventure",
  "exe": "MyGame.exe",
  "poster": "my_game.png"
}
```

The `exe` path is relative to that `game.json`. The poster path is relative to
`LauncherInternship/assets/images/posters/`. For a subfolder layout,
use a relative executable path such as `"Windows/MyGame.exe"`.

For a WebGL game, put the manifest beside its `index.html` under
`LauncherInternship/Launcher/WebGLGames/` and use `"html": "index.html"`
instead of `"exe"`. The launcher uses the same poster path rule. WebGL games
open in a fullscreen browser context created by the launcher, so the game's
close button can close it and reveal the launcher again.

