import importlib.util
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from types import SimpleNamespace
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import Mock, call, patch


LAUNCHER_PATH = (
    Path(__file__).resolve().parents[1]
    / "LauncherInternship"
    / "Launcher"
    / "__launcher.py"
)
SPEC = importlib.util.spec_from_file_location("launcher_for_edit_tests", LAUNCHER_PATH)
LAUNCHER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(LAUNCHER)


class GameEditApiTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        root = Path(self.temp_dir.name)
        self.original_paths = {
            "BASE_DIR": LAUNCHER.BASE_DIR,
            "WEB_ROOT": LAUNCHER.WEB_ROOT,
            "ARCADE_GAMES_DIR": LAUNCHER.ARCADE_GAMES_DIR,
            "WEBGL_GAMES_DIR": LAUNCHER.WEBGL_GAMES_DIR,
            "POSTERS_DIR": LAUNCHER.POSTERS_DIR,
            "UPLOADS_DIR": LAUNCHER.UPLOADS_DIR,
            "ACTIVE_UPLOADS": LAUNCHER.ACTIVE_UPLOADS,
        }
        self.original_webgl_process = LAUNCHER._WEBGL_BROWSER_PROCESS
        self.original_launcher_window = LAUNCHER._WEBGL_LAUNCHER_WINDOW
        self.original_webgl_window_title = LAUNCHER._WEBGL_BROWSER_WINDOW_TITLE
        LAUNCHER._WEBGL_BROWSER_PROCESS = None
        LAUNCHER._WEBGL_LAUNCHER_WINDOW = None
        LAUNCHER._WEBGL_BROWSER_WINDOW_TITLE = None

        LAUNCHER.BASE_DIR = root / "LauncherInternship" / "Launcher"
        LAUNCHER.WEB_ROOT = LAUNCHER.BASE_DIR.parent
        LAUNCHER.ARCADE_GAMES_DIR = root / "ArcadeGames"
        LAUNCHER.WEBGL_GAMES_DIR = LAUNCHER.BASE_DIR / "WebGLGames"
        LAUNCHER.POSTERS_DIR = LAUNCHER.WEB_ROOT / "assets" / "images" / "posters"
        LAUNCHER.UPLOADS_DIR = LAUNCHER.ARCADE_GAMES_DIR / ".uploads"
        LAUNCHER.ACTIVE_UPLOADS = {}

        self.desktop_dir = LAUNCHER.ARCADE_GAMES_DIR / "sample-desktop"
        old_exe = self.desktop_dir / "files" / "OldBuild" / "Old.exe"
        old_exe.parent.mkdir(parents=True)
        old_exe.write_bytes(b"old executable")

        self.webgl_dir = LAUNCHER.WEBGL_GAMES_DIR / "sample-webgl"
        old_html = self.webgl_dir / "files" / "OldBuild" / "index.html"
        old_html.parent.mkdir(parents=True)
        old_html.write_text("<html>old</html>", encoding="utf-8")

        LAUNCHER.POSTERS_DIR.mkdir(parents=True)
        (LAUNCHER.POSTERS_DIR / "sample-desktop.png").write_bytes(b"desktop poster")
        (LAUNCHER.POSTERS_DIR / "sample-webgl.png").write_bytes(b"webgl poster")
        (self.desktop_dir / "game.json").write_text(
            json.dumps({
                "name": "Desktop sample",
                "type": "Arcade",
                "exe": "files/OldBuild/Old.exe",
                "poster": "sample-desktop.png",
            }),
            encoding="utf-8",
        )
        (self.webgl_dir / "game.json").write_text(
            json.dumps({
                "name": "WebGL sample",
                "type": "Puzzle",
                "html": "files/OldBuild/index.html",
                "poster": "sample-webgl.png",
            }),
            encoding="utf-8",
        )

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), LAUNCHER.Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

        for name, value in self.original_paths.items():
            setattr(LAUNCHER, name, value)
        LAUNCHER._WEBGL_BROWSER_PROCESS = self.original_webgl_process
        LAUNCHER._WEBGL_LAUNCHER_WINDOW = self.original_launcher_window
        LAUNCHER._WEBGL_BROWSER_WINDOW_TITLE = self.original_webgl_window_title
        self.temp_dir.cleanup()

    def request(self, method, path, payload=None, content_type="application/json"):
        if isinstance(payload, bytes):
            body = payload
        elif payload is not None:
            body = json.dumps(payload).encode("utf-8")
        else:
            body = None

        headers = {"Origin": self.base_url}
        if body is not None:
            headers["Content-Type"] = content_type

        request = urllib.request.Request(
            self.base_url + path,
            data=body,
            headers=headers,
            method=method,
        )
        try:
            response = urllib.request.urlopen(request)
        except urllib.error.HTTPError as error:
            response = error

        with response:
            return response.status, json.loads(response.read())

    def create_upload(self):
        status, response = self.request("POST", "/games/upload")
        self.assertEqual(status, 201)
        return response["uploadId"]

    def upload_file(self, upload_id, path, content):
        query = urllib.parse.urlencode({"id": upload_id, "path": path})
        return self.request(
            "POST",
            f"/games/upload-file?{query}",
            content,
            "application/octet-stream",
        )

    def upload_poster(self, upload_id, name, content):
        query = urllib.parse.urlencode({"id": upload_id, "name": name})
        return self.request(
            "POST",
            f"/games/upload-poster?{query}",
            content,
            "application/octet-stream",
        )

    def catalog_game(self, name):
        status, games = self.request("GET", "/games")
        self.assertEqual(status, 200)
        return next(game for game in games if game["name"] == name)

    def test_replaces_desktop_build_and_poster(self):
        game = self.catalog_game("Desktop sample")
        upload_id = self.create_upload()
        entry_point = "NewBuild/New.exe"
        self.assertEqual(
            self.upload_file(upload_id, entry_point, b"new executable")[0],
            200,
        )
        self.assertEqual(
            self.upload_poster(upload_id, "new.png", b"new poster")[0],
            200,
        )

        status, result = self.request("POST", "/games/edit", {
            "uploadId": upload_id,
            "gameId": game["id"],
            "replaceFiles": True,
            "entryPoint": entry_point,
        })

        self.assertEqual(status, 200)
        self.assertEqual((self.desktop_dir / "files" / entry_point).read_bytes(), b"new executable")
        self.assertFalse((self.desktop_dir / "files" / "OldBuild").exists())
        manifest = json.loads((self.desktop_dir / "game.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["exe"], "files/NewBuild/New.exe")
        self.assertEqual((LAUNCHER.POSTERS_DIR / manifest["poster"]).read_bytes(), b"new poster")
        self.assertFalse((LAUNCHER.POSTERS_DIR / "sample-desktop.png").exists())
        self.assertFalse(any(self.desktop_dir.parent.glob(".launcher-edit-*")))
        self.assertEqual(result["warnings"], [])

    def test_updates_webgl_poster_without_replacing_files(self):
        game = self.catalog_game("WebGL sample")
        upload_id = self.create_upload()
        self.assertEqual(
            self.upload_poster(upload_id, "new.webp", b"updated poster")[0],
            200,
        )

        status, _ = self.request("POST", "/games/edit", {
            "uploadId": upload_id,
            "gameId": game["id"],
            "replaceFiles": False,
            "entryPoint": "",
        })

        self.assertEqual(status, 200)
        self.assertTrue((self.webgl_dir / "files" / "OldBuild" / "index.html").is_file())
        manifest = json.loads((self.webgl_dir / "game.json").read_text(encoding="utf-8"))
        self.assertTrue(manifest["poster"].endswith(".webp"))
        self.assertEqual((LAUNCHER.POSTERS_DIR / manifest["poster"]).read_bytes(), b"updated poster")
        self.assertFalse((LAUNCHER.POSTERS_DIR / "sample-webgl.png").exists())

    def test_rejects_missing_replacement_entry_point_without_changing_game(self):
        game = self.catalog_game("Desktop sample")
        upload_id = self.create_upload()

        status, result = self.request("POST", "/games/edit", {
            "uploadId": upload_id,
            "gameId": game["id"],
            "replaceFiles": True,
            "entryPoint": "Missing.exe",
        })

        self.assertEqual(status, 400)
        self.assertIn("Select an executable", result["error"])
        self.assertTrue((self.desktop_dir / "files" / "OldBuild" / "Old.exe").is_file())
        cancel_status, _ = self.request(
            "POST",
            f"/games/cancel-upload?id={upload_id}",
        )
        self.assertEqual(cancel_status, 200)

    def test_webgl_launch_returns_same_window_wrapper_url(self):
        game = self.catalog_game("WebGL sample")
        with patch.object(LAUNCHER, "open_webgl_game") as open_webgl_game:
            with patch.object(LAUNCHER.subprocess, "Popen") as popen:
                status, result = self.request(
                    "POST",
                    "/launch",
                    {"html": game["exe"]},
                )

        self.assertEqual(status, 200)
        wrapper_url = urllib.parse.urlparse(result["url"])
        self.assertEqual(wrapper_url.path, "/webgl-wrapper")
        wrapper_query = urllib.parse.parse_qs(wrapper_url.query)
        self.assertEqual(wrapper_query["id"], [game["id"]])
        open_webgl_game.assert_not_called()
        popen.assert_not_called()

        wrapper_path = f"{wrapper_url.path}?{wrapper_url.query}"
        with urllib.request.urlopen(self.base_url + wrapper_path) as response:
            wrapper = response.read().decode("utf-8")
        self.assertIn(
            f'src="{self.base_url}{urllib.parse.urlparse(game["exe"]).path}"',
            wrapper,
        )
        self.assertIn('id="close-game"', wrapper)
        self.assertIn('aria-label="Close game">X</button>', wrapper)
        self.assertIn('window.location.replace("/")', wrapper)

    def test_close_webgl_endpoint_requests_game_window_close(self):
        with patch.object(
            LAUNCHER,
            "close_webgl_game",
            return_value=(True, "Closing WebGL game."),
        ) as close_game:
            status, result = self.request("POST", "/close-webgl")

        self.assertEqual(status, 200)
        self.assertTrue(result["ok"])
        close_game.assert_called_once_with()

        with patch.object(
            LAUNCHER,
            "close_webgl_game",
            return_value=(False, "Could not find the WebGL kiosk window."),
        ):
            status, result = self.request("POST", "/close-webgl")

        self.assertEqual(status, 409)
        self.assertFalse(result["ok"])
        self.assertIn("Could not find", result["error"])


class WebGLKioskLaunchTests(unittest.TestCase):
    def setUp(self):
        self.original_webgl_process = LAUNCHER._WEBGL_BROWSER_PROCESS
        self.original_launcher_window = LAUNCHER._WEBGL_LAUNCHER_WINDOW
        self.original_webgl_window_title = LAUNCHER._WEBGL_BROWSER_WINDOW_TITLE
        LAUNCHER._WEBGL_BROWSER_PROCESS = None
        LAUNCHER._WEBGL_LAUNCHER_WINDOW = None
        LAUNCHER._WEBGL_BROWSER_WINDOW_TITLE = None

    def tearDown(self):
        LAUNCHER._WEBGL_BROWSER_PROCESS = self.original_webgl_process
        LAUNCHER._WEBGL_LAUNCHER_WINDOW = self.original_launcher_window
        LAUNCHER._WEBGL_BROWSER_WINDOW_TITLE = self.original_webgl_window_title

    def test_chrome_command_uses_isolated_kiosk_profile(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            chrome = Path(temp_dir) / "chrome.exe"
            profile_root = Path(temp_dir) / "AppData"
            with patch.object(
                LAUNCHER,
                "_find_kiosk_browser",
                return_value=(chrome, "chrome"),
            ):
                with patch.object(
                    LAUNCHER.subprocess,
                    "Popen",
                    return_value="process",
                ) as popen:
                    with patch.object(
                        LAUNCHER,
                        "schedule_window_activation",
                    ) as schedule_activation:
                        with patch.object(
                            LAUNCHER,
                            "get_foreground_window",
                            return_value=1234,
                        ):
                            with patch.object(
                                LAUNCHER,
                                "minimize_launcher_window",
                            ) as minimize_launcher:
                                with patch.object(
                                    LAUNCHER,
                                    "schedule_webgl_close_monitor",
                                ) as schedule_close_monitor:
                                    with patch.dict(
                                        LAUNCHER.os.environ,
                                        {"LOCALAPPDATA": str(profile_root)},
                                    ):
                                        result = LAUNCHER.open_webgl_game(
                                            "http://127.0.0.1:8765/game/index.html",
                                            "WebGL sample",
                                        )

            self.assertEqual(result, "process")
            schedule_activation.assert_called_once_with(
                "process",
                chrome,
                "WebGL kiosk browser",
                keep_topmost=True,
                expected_title="WebGL sample",
                minimize_window_handle=1234,
            )
            minimize_launcher.assert_not_called()
            schedule_close_monitor.assert_called_once_with(
                "process",
                1234,
                expected_title="WebGL sample",
            )
            command = popen.call_args.args[0]
            self.assertIn("--kiosk", command)
            self.assertIn("--new-window", command)
            self.assertIn(
                f"--user-data-dir={profile_root / 'InterArcade' / 'WebGLBrowserProfiles' / 'chrome'}",
                command,
            )

    def test_edge_command_uses_fullscreen_kiosk_mode(self):
        edge = Path("msedge.exe")
        command = LAUNCHER._kiosk_browser_command(
            (edge, "edge"),
            "http://127.0.0.1:8765/game/index.html",
        )

        self.assertIn("--kiosk", command)
        self.assertIn("--edge-kiosk-type=fullscreen", command)

    def test_webgl_launch_fails_instead_of_opening_non_kiosk_default_browser(self):
        with patch.object(LAUNCHER, "_find_kiosk_browser", return_value=None):
            with patch.object(LAUNCHER.webbrowser, "open") as open_default_browser:
                with self.assertRaisesRegex(
                    RuntimeError,
                    "requires Google Chrome or Microsoft Edge",
                ):
                    LAUNCHER.open_webgl_game(
                        "http://127.0.0.1:8765/game/index.html"
                    )

        open_default_browser.assert_not_called()

    def test_close_webgl_game_posts_window_close_to_tracked_browser(self):
        process = Mock(pid=4321)
        process.poll.return_value = None
        LAUNCHER._WEBGL_BROWSER_PROCESS = process
        LAUNCHER._WEBGL_BROWSER_WINDOW_TITLE = "WebGL sample"
        post_message = Mock(return_value=1)
        user32 = SimpleNamespace(PostMessageW=post_message)

        with patch.object(LAUNCHER, "get_process_tree_pids", return_value={4321}):
            with patch.object(
                LAUNCHER,
                "find_windows_for_pids",
                return_value=[1111, 9876],
            ):
                with patch.object(
                    LAUNCHER,
                    "get_window_title",
                    side_effect=lambda hwnd: {
                        1111: "Inter Arcade Games",
                        9876: "WebGL sample - Inter Arcade",
                    }[hwnd],
                ):
                    with patch.object(
                        LAUNCHER.ctypes,
                        "windll",
                        SimpleNamespace(user32=user32),
                        create=True,
                    ):
                        closed, message = LAUNCHER.close_webgl_game()

        self.assertTrue(closed)
        self.assertEqual(message, "Closing WebGL game.")
        post_message.assert_called_once_with(9876, 0x0010, 0, 0)

    def test_webgl_activation_ignores_launcher_window_with_different_title(self):
        windows = [1111, 9876]
        with patch.object(LAUNCHER, "get_process_tree_pids", return_value={4321}):
            with patch.object(LAUNCHER, "find_windows_for_pids", return_value=windows):
                with patch.object(
                    LAUNCHER,
                    "get_window_title",
                    side_effect=lambda hwnd: {
                        1111: "Inter Arcade Games",
                        9876: "WebGL sample - Inter Arcade",
                    }[hwnd],
                ):
                    with patch.object(
                        LAUNCHER,
                        "force_window_to_front",
                        return_value=True,
                    ) as activate:
                        found = LAUNCHER.bring_process_to_front(
                            4321,
                            Path("msedge.exe"),
                            "WebGL kiosk browser",
                            keep_topmost=True,
                            expected_title="WebGL sample",
                        )

        self.assertTrue(found)
        activate.assert_called_once_with(9876, True)

    def test_webgl_activation_does_not_activate_launcher_as_game_window(self):
        with patch.object(LAUNCHER, "get_process_tree_pids", return_value={4321}):
            with patch.object(LAUNCHER, "find_windows_for_pids", return_value=[1111]):
                with patch.object(
                    LAUNCHER,
                    "find_game_windows",
                    return_value=[1111],
                ):
                    with patch.object(
                        LAUNCHER,
                        "get_window_title",
                        return_value="Inter Arcade Games",
                    ):
                        with patch.object(
                            LAUNCHER,
                            "force_window_to_front",
                            return_value=True,
                        ) as activate:
                            found = LAUNCHER.bring_process_to_front(
                                4321,
                                Path("msedge.exe"),
                                "WebGL kiosk browser",
                                keep_topmost=True,
                                expected_title="WebGL sample",
                            )

        self.assertFalse(found)
        activate.assert_not_called()

    def test_wait_minimizes_launcher_only_after_game_is_activated(self):
        events = []
        process = SimpleNamespace(pid=4321)

        with patch.object(
            LAUNCHER,
            "bring_process_to_front",
            side_effect=lambda *args: events.append("activate") or True,
        ):
            with patch.object(
                LAUNCHER,
                "minimize_launcher_window",
                side_effect=lambda hwnd: events.append(("minimize", hwnd)),
            ):
                LAUNCHER.wait_for_game_window(
                    process,
                    Path("msedge.exe"),
                    "WebGL kiosk browser",
                    keep_topmost=True,
                    expected_title="WebGL sample",
                    minimize_window_handle=1234,
                )

        self.assertEqual(events, ["activate", ("minimize", 1234)])

    def test_foreground_activation_reports_when_windows_keeps_another_window_active(self):
        user32 = SimpleNamespace(
            ShowWindow=Mock(),
            GetWindowThreadProcessId=Mock(side_effect=[10, 20]),
            GetForegroundWindow=Mock(side_effect=[123, 456]),
            AttachThreadInput=Mock(return_value=1),
            BringWindowToTop=Mock(),
            SetWindowPos=Mock(return_value=1),
            SetActiveWindow=Mock(),
            SetForegroundWindow=Mock(return_value=1),
            SwitchToThisWindow=Mock(),
        )
        kernel32 = SimpleNamespace(GetCurrentThreadId=Mock(return_value=30))

        with patch.object(
            LAUNCHER.ctypes,
            "windll",
            SimpleNamespace(user32=user32, kernel32=kernel32),
            create=True,
        ):
            activated = LAUNCHER.force_window_to_front(789, keep_topmost=True)

        self.assertFalse(activated)
        user32.SetWindowPos.assert_called_once()

    def test_monitor_restores_launcher_after_webgl_window_closes(self):
        process = Mock(pid=4321)
        user32 = SimpleNamespace(IsWindow=Mock(side_effect=[True, False]))

        with patch.object(LAUNCHER, "get_process_tree_pids", return_value={4321}):
            with patch.object(LAUNCHER, "find_windows_for_pids", return_value=[1111, 9876]):
                with patch.object(
                    LAUNCHER,
                    "get_window_title",
                    side_effect=lambda hwnd: {
                        1111: "Inter Arcade Games",
                        9876: "WebGL sample - Inter Arcade",
                    }[hwnd],
                ):
                    with patch.object(
                        LAUNCHER.ctypes,
                        "windll",
                        SimpleNamespace(user32=user32),
                        create=True,
                    ):
                        with patch.object(LAUNCHER.time, "sleep"):
                            with patch.object(
                                LAUNCHER,
                                "restore_launcher_window",
                            ) as restore_launcher:
                                LAUNCHER.monitor_webgl_window(
                                    process,
                                    1234,
                                    "WebGL sample",
                                )

        restore_launcher.assert_called_once_with(1234)

    def test_minimize_launcher_window_escalates_when_windows_ignores_first_request(self):
        user32 = SimpleNamespace(
            ShowWindow=Mock(),
            GetWindowThreadProcessId=Mock(),
            GetForegroundWindow=Mock(return_value=1234),
            AttachThreadInput=Mock(),
            BringWindowToTop=Mock(),
            SetWindowPos=Mock(),
            SetActiveWindow=Mock(),
            SetForegroundWindow=Mock(),
            IsIconic=Mock(side_effect=[False, False, True]),
            ShowWindowAsync=Mock(),
        )
        with patch.object(
            LAUNCHER.ctypes,
            "windll",
            SimpleNamespace(user32=user32),
            create=True,
        ):
            self.assertEqual(LAUNCHER.minimize_launcher_window(), 1234)
        user32.ShowWindow.assert_has_calls([
            call(1234, 6),
            call(1234, 11),
        ])
        user32.ShowWindowAsync.assert_called_once_with(1234, 6)


if __name__ == "__main__":
    unittest.main()
