"""
launcher_server.py

Local helper for launcher.html.

Features:
    - Serves launcher.html and assets
    - Opens Google Chrome automatically in kiosk mode, with Edge as a fallback
    - Launches local .exe games
    - Finds the actual game window (including child processes
      spawned by launcher/bootstrapper executables)
    - Attempts to force the game window to the foreground
    - Keeps the launcher server running while games are open

USAGE
-----

1. Put this file in the SAME folder as launcher.html.

2. Run:

       python launcher_server.py

3. Chrome will automatically open the launcher in kiosk mode. If Chrome is
   unavailable, Microsoft Edge opens in fullscreen kiosk mode.

4. Click a game poster to launch the game.

5. The game should be brought to the foreground automatically.

6. When the game closes, the browser remains open with the launcher.
"""


import json
import os
import re
import shutil
import subprocess
import webbrowser
import time
import threading
import ctypes
import ctypes.wintypes as wintypes
import uuid
import validators

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from urllib.parse import parse_qs, urlparse


# ============================================================
# CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent

HTML_FILE = BASE_DIR / "launcher.html"

PORT = 8765


# Static files live one level above this script.
#
# Example:
#
# LauncherInternado/
# ├── ArcadeGames/
# │
# └── LauncherInternship/
#     └── Launcher/
#         ├── launcher.html
#         └── launcher_server.py
#

WEB_ROOT = BASE_DIR.parent

ARCADE_GAMES_DIR = WEB_ROOT.parent / "ArcadeGames"

WEBGL_GAMES_DIR = BASE_DIR / "WebGLGames"

POSTERS_DIR = WEB_ROOT / "assets" / "images" / "posters"

UPLOADS_DIR = ARCADE_GAMES_DIR / ".uploads"

ACTIVE_UPLOADS = {}

SUPPORTED_POSTER_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}


# ============================================================
# CONTENT TYPES
# ============================================================

CONTENT_TYPES = {

    ".html": "text/html; charset=utf-8",

    ".css": "text/css; charset=utf-8",

    ".js": "application/javascript; charset=utf-8",

    ".json": "application/json; charset=utf-8",

    ".png": "image/png",

    ".jpg": "image/jpeg",

    ".jpeg": "image/jpeg",

    ".gif": "image/gif",

    ".webp": "image/webp",

    ".svg": "image/svg+xml",

    ".ico": "image/x-icon",

    ".ttf": "font/ttf",

    ".otf": "font/otf",

    ".woff": "font/woff",

    ".woff2": "font/woff2",
}


def _resolve_manifest_path(value, base_dir, allowed_root, field_name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"'{field_name}' must be a non-empty relative path")

    relative_path = Path(value)

    if relative_path.is_absolute():
        raise ValueError(f"'{field_name}' must be a relative path")

    resolved_path = (base_dir / relative_path).resolve()

    try:
        resolved_path.relative_to(allowed_root.resolve())
    except ValueError as error:
        raise ValueError(f"'{field_name}' must stay inside {allowed_root}") from error

    return resolved_path


def _read_game_manifest(manifest_path, manifest_root, game_kind):
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        print(f"[launcher_server] Could not read {manifest_path}: {error}")
        return None

    try:
        if not isinstance(manifest, dict):
            raise ValueError("manifest must contain a JSON object")

        name = manifest.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("'name' must be a non-empty string")

        poster = _resolve_manifest_path(
            manifest.get("poster"),
            POSTERS_DIR,
            POSTERS_DIR,
            "poster",
        )
        if poster.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
            raise ValueError("'poster' must point to a supported image file")

        if not poster.is_file():
            print(f"[launcher_server] Skipping {name}: poster not found: {poster}")
            return None

        if game_kind == "desktop":
            game_file = _resolve_manifest_path(
                manifest.get("exe"),
                manifest_path.parent,
                manifest_root,
                "exe",
            )
            if game_file.suffix.lower() != ".exe":
                raise ValueError("'exe' must point to a .exe file")
            if not game_file.is_file():
                print(
                    f"[launcher_server] Skipping {name}: executable not found: "
                    f"{game_file}"
                )
                return None
            launch_target = os.path.relpath(game_file, BASE_DIR)
        else:
            game_file = _resolve_manifest_path(
                manifest.get("html"),
                manifest_path.parent,
                manifest_root,
                "html",
            )
            if game_file.suffix.lower() != ".html":
                raise ValueError("'html' must point to an .html file")
            if not game_file.is_file():
                print(
                    f"[launcher_server] Skipping {name}: game page not found: "
                    f"{game_file}"
                )
                return None
            page_path = game_file.relative_to(WEB_ROOT).as_posix()
            launch_target = f"http://127.0.0.1:{PORT}/{page_path}"

        poster_path = poster.relative_to(WEB_ROOT).as_posix()
        return {
            "name": name.strip(),
            "type": manifest.get("type", "Game"),
            "poster": f"/{poster_path}",
            "exe": launch_target,
        }
    except (TypeError, ValueError) as error:
        print(f"[launcher_server] Invalid game manifest {manifest_path}: {error}")
        return None


def discover_games():
    games = []

    for root, game_kind in (
        (ARCADE_GAMES_DIR, "desktop"),
        (WEBGL_GAMES_DIR, "web"),
    ):
        if not root.is_dir():
            continue

        for manifest_path in sorted(root.rglob("game.json")):
            if UPLOADS_DIR in manifest_path.parents:
                continue
            game = _read_game_manifest(manifest_path, root, game_kind)
            if game is not None:
                games.append(game)

    return games


def _safe_upload_relative_path(value):
    if (
        not isinstance(value, str)
        or not value
        or "\\" in value
        or ":" in value
        or "\0" in value
    ):
        raise ValueError("File path must be a non-empty relative path")

    relative_path = PurePosixPath(value)

    if relative_path.is_absolute() or any(
        part in {"", ".", ".."} for part in relative_path.parts
    ):
        raise ValueError("File path must stay inside the selected game folder")

    return Path(*relative_path.parts)


# ============================================================
# WINDOWS PROCESS TREE HELPERS
#
# Some packaged games (this shows up a lot with Unreal builds)
# are shipped with a small "bootstrapper" .exe at the path you
# actually launch. That bootstrapper checks/install prereqs and
# then spawns the REAL game binary as a CHILD PROCESS, often
# from a different folder and with a different file name
# (e.g. "Binaries\\Win64\\Game-Win64-Shipping.exe").
#
# The original version of this script only looked for windows
# owned by (a) a process whose exe path matched the launched
# exe exactly, or (b) the exact PID returned by Popen(). Both
# checks fail for a bootstrapper/child-process setup, because
# the window actually belongs to a *different* process with a
# *different* exe path and a *different* PID.
#
# Unity builds usually don't have this indirection - the exe
# you launch IS the process that owns the window - which is
# why those already worked.
#
# To fix this generally (regardless of engine or bootstrapper
# behavior) we walk the whole process tree rooted at the PID we
# launched, and match against ANY process in that tree.
# ============================================================

TH32CS_SNAPPROCESS = 0x00000002

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

STILL_ACTIVE = 259


class PROCESSENTRY32(ctypes.Structure):

    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_void_p),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", ctypes.c_char * 260),
    ]


def get_pid_to_parent_map():
    """
    Snapshots every running process on the system and returns
    a dict of {pid: parent_pid}.
    """

    kernel32 = ctypes.windll.kernel32

    mapping = {}


    snapshot = kernel32.CreateToolhelp32Snapshot(
        TH32CS_SNAPPROCESS,
        0
    )


    # INVALID_HANDLE_VALUE
    if snapshot in (0, -1, 0xFFFFFFFFFFFFFFFF):

        return mapping


    try:

        entry = PROCESSENTRY32()

        entry.dwSize = ctypes.sizeof(PROCESSENTRY32)


        has_entry = kernel32.Process32First(
            snapshot,
            ctypes.byref(entry)
        )


        while has_entry:

            mapping[entry.th32ProcessID] = (
                entry.th32ParentProcessID
            )


            has_entry = kernel32.Process32Next(
                snapshot,
                ctypes.byref(entry)
            )


    finally:

        kernel32.CloseHandle(
            snapshot
        )


    return mapping


def get_process_tree_pids(root_pid):
    """
    Returns the set of {root_pid} plus every descendant PID
    (children, grandchildren, etc).

    This is recomputed fresh on every call, so it also picks
    up child processes that are spawned AFTER the initial
    launch (e.g. a bootstrapper that takes a moment before it
    spawns the real game binary).
    """

    pid_to_parent = get_pid_to_parent_map()

    parent_to_children = {}

    for pid, parent_pid in pid_to_parent.items():

        parent_to_children.setdefault(
            parent_pid,
            []
        ).append(pid)


    tree = set()

    queue = [root_pid]


    while queue:

        pid = queue.pop()

        if pid in tree:

            continue


        tree.add(pid)


        for child_pid in parent_to_children.get(pid, []):

            queue.append(child_pid)


    return tree


def is_any_process_alive(pids):
    """
    Returns True if any PID in the given collection still
    refers to a running process.
    """

    kernel32 = ctypes.windll.kernel32


    for pid in pids:

        handle = kernel32.OpenProcess(
            PROCESS_QUERY_LIMITED_INFORMATION,
            False,
            pid
        )


        if not handle:

            continue


        try:

            exit_code = wintypes.DWORD()


            got_code = kernel32.GetExitCodeProcess(
                handle,
                ctypes.byref(exit_code)
            )


            if got_code and exit_code.value == STILL_ACTIVE:

                return True


        finally:

            kernel32.CloseHandle(
                handle
            )


    return False


# ============================================================
# WINDOWS GAME WINDOW HANDLING
# ============================================================

def find_windows_for_pids(pids):
    """
    Finds visible, titled top-level windows owned by any
    process in the given set of PIDs.
    """

    user32 = ctypes.windll.user32

    windows = []


    EnumWindowsProc = ctypes.WINFUNCTYPE(
        ctypes.c_bool,
        ctypes.c_void_p,
        ctypes.c_long
    )


    def enum_window_callback(hwnd, lParam):

        if not user32.IsWindowVisible(hwnd):

            return True


        if user32.GetWindowTextLengthW(hwnd) == 0:

            return True


        process_id = ctypes.c_ulong()

        user32.GetWindowThreadProcessId(
            hwnd,
            ctypes.byref(process_id)
        )


        if process_id.value in pids:

            windows.append(hwnd)


        return True


    callback = EnumWindowsProc(
        enum_window_callback
    )


    user32.EnumWindows(
        callback,
        0
    )


    return windows


def find_game_windows(exe_path):
    """
    Finds visible top-level windows belonging to exe_path.

    Kept as a secondary fallback: it matches purely by full
    resolved executable path, independent of the process
    tree. This still helps in edge cases where a game window
    ends up owned by a process that isn't a descendant of the
    one we launched (for example, a launcher that hands off
    to an already-running process via IPC instead of spawning
    a child).
    """

    user32 = ctypes.windll.user32

    kernel32 = ctypes.windll.kernel32

    windows = []


    def get_window_process_path(hwnd):

        process_id = ctypes.c_ulong()

        user32.GetWindowThreadProcessId(
            hwnd,
            ctypes.byref(process_id)
        )

        if process_id.value == 0:

            return None


        process_handle = kernel32.OpenProcess(
            PROCESS_QUERY_LIMITED_INFORMATION,
            False,
            process_id.value
        )

        if not process_handle:

            return None


        try:

            buffer_size = ctypes.c_ulong(32768)

            buffer = ctypes.create_unicode_buffer(
                buffer_size.value
            )


            success = kernel32.QueryFullProcessImageNameW(
                process_handle,
                0,
                buffer,
                ctypes.byref(buffer_size)
            )


            if success:

                return buffer.value


        finally:

            kernel32.CloseHandle(
                process_handle
            )


        return None


    EnumWindowsProc = ctypes.WINFUNCTYPE(
        ctypes.c_bool,
        ctypes.c_void_p,
        ctypes.c_long
    )


    def enum_window_callback(hwnd, lParam):

        if not user32.IsWindowVisible(hwnd):

            return True


        title_length = (
            user32.GetWindowTextLengthW(hwnd)
        )

        if title_length == 0:

            return True


        window_path = get_window_process_path(
            hwnd
        )


        if window_path:

            try:

                if (
                    Path(window_path).resolve()
                    == exe_path.resolve()
                ):

                    windows.append(hwnd)


            except Exception:

                pass


        return True


    callback = EnumWindowsProc(
        enum_window_callback
    )


    user32.EnumWindows(
        callback,
        0
    )


    return windows


# ============================================================
# FORCE WINDOW TO FOREGROUND
# ============================================================

def force_window_to_front(hwnd):
    """
    Attempts to force a Windows window to the foreground.

    Several Windows APIs are used because Windows normally
    restricts applications from stealing foreground focus.
    """

    user32 = ctypes.windll.user32

    kernel32 = ctypes.windll.kernel32


    # --------------------------------------------------------
    # Window constants
    # --------------------------------------------------------

    SW_RESTORE = 9

    HWND_TOPMOST = -1

    HWND_NOTOPMOST = -2

    SWP_NOSIZE = 0x0001

    SWP_NOMOVE = 0x0002

    SWP_SHOWWINDOW = 0x0040


    # --------------------------------------------------------
    # Restore the window
    # --------------------------------------------------------

    user32.ShowWindow(
        hwnd,
        SW_RESTORE
    )


    # --------------------------------------------------------
    # Get thread IDs
    # --------------------------------------------------------

    game_thread_id = (
        user32.GetWindowThreadProcessId(
            hwnd,
            None
        )
    )


    current_thread_id = (
        kernel32.GetCurrentThreadId()
    )


    foreground_hwnd = (
        user32.GetForegroundWindow()
    )


    foreground_thread_id = 0


    if foreground_hwnd:

        foreground_thread_id = (
            user32.GetWindowThreadProcessId(
                foreground_hwnd,
                None
            )
        )


    # --------------------------------------------------------
    # Attach input queues
    # --------------------------------------------------------

    attached_game = False

    attached_foreground = False


    try:

        if (
            game_thread_id
            and game_thread_id != current_thread_id
        ):

            attached_game = bool(
                user32.AttachThreadInput(
                    current_thread_id,
                    game_thread_id,
                    True
                )
            )


        if (
            foreground_thread_id
            and foreground_thread_id != current_thread_id
            and foreground_thread_id != game_thread_id
        ):

            attached_foreground = bool(
                user32.AttachThreadInput(
                    current_thread_id,
                    foreground_thread_id,
                    True
                )
            )


        # ----------------------------------------------------
        # Make sure the window is restored.
        # ----------------------------------------------------

        user32.ShowWindow(
            hwnd,
            SW_RESTORE
        )


        # ----------------------------------------------------
        # Bring window to top.
        # ----------------------------------------------------

        user32.BringWindowToTop(
            hwnd
        )


        # ----------------------------------------------------
        # Temporarily make the game TOPMOST.
        #
        # This helps the game get in front of the browser kiosk window
        # mode.
        # ----------------------------------------------------

        user32.SetWindowPos(
            hwnd,

            HWND_TOPMOST,

            0,
            0,
            0,
            0,

            SWP_NOMOVE
            | SWP_NOSIZE
            | SWP_SHOWWINDOW
        )


        # ----------------------------------------------------
        # Remove TOPMOST again.
        #
        # The game should remain in front but won't stay
        # permanently "always on top".
        # ----------------------------------------------------

        user32.SetWindowPos(
            hwnd,

            HWND_NOTOPMOST,

            0,
            0,
            0,
            0,

            SWP_NOMOVE
            | SWP_NOSIZE
            | SWP_SHOWWINDOW
        )


        # ----------------------------------------------------
        # Activate the window.
        # ----------------------------------------------------

        user32.SetActiveWindow(
            hwnd
        )


        user32.SetForegroundWindow(
            hwnd
        )


        # ----------------------------------------------------
        # Additional Windows foreground attempt.
        # ----------------------------------------------------

        try:

            user32.SwitchToThisWindow(
                hwnd,
                True
            )

        except Exception:

            pass


        # ----------------------------------------------------
        # Final foreground attempt.
        # ----------------------------------------------------

        user32.BringWindowToTop(
            hwnd
        )


        user32.SetForegroundWindow(
            hwnd
        )


        return True


    finally:

        # ----------------------------------------------------
        # Detach game thread.
        # ----------------------------------------------------

        if attached_game:

            user32.AttachThreadInput(
                current_thread_id,
                game_thread_id,
                False
            )


        # ----------------------------------------------------
        # Detach foreground thread.
        # ----------------------------------------------------

        if attached_foreground:

            user32.AttachThreadInput(
                current_thread_id,
                foreground_thread_id,
                False
            )


# ============================================================
# BRING GAME PROCESS TO FRONT
# ============================================================

def bring_process_to_front(root_pid, exe_path):
    """
    Finds the actual game window and brings it to the front.

    Search order:

        1. Any process in the launched process's full tree
           (the launched process plus all of its descendants,
           recomputed fresh so newly-spawned children are
           picked up). This is the primary fix for
           bootstrapper-style launchers (common in Unreal
           builds) that spawn the real game as a child
           process with a different exe path/PID.

        2. Fallback: match purely by resolved exe path, as
           before, in case the real game window ends up owned
           by a process that isn't a descendant (e.g. handed
           off to an already-running process via IPC).

        3. Fallback: match the original PID directly, as a
           last resort.
    """

    windows = []


    # --------------------------------------------------------
    # 1. Search the whole process tree.
    # --------------------------------------------------------

    try:

        tree_pids = get_process_tree_pids(
            root_pid
        )


        windows = find_windows_for_pids(
            tree_pids
        )


    except Exception as e:

        print(
            "[launcher_server] "
            f"Process tree window search failed: {e}"
        )


    # --------------------------------------------------------
    # 2. Fallback: search by executable path.
    # --------------------------------------------------------

    if not windows:

        try:

            windows = find_game_windows(
                exe_path
            )

        except Exception as e:

            print(
                "[launcher_server] "
                f"Executable window search failed: {e}"
            )


    # --------------------------------------------------------
    # 3. Fallback: search by original PID only.
    # --------------------------------------------------------

    if not windows:

        windows = find_windows_for_pids(
            {root_pid}
        )


    # --------------------------------------------------------
    # No window found.
    # --------------------------------------------------------

    if not windows:

        return False


    # --------------------------------------------------------
    # Try each matching window.
    # --------------------------------------------------------

    for hwnd in windows:

        try:

            print(
                "[launcher_server] "
                f"Found game window: {hwnd}"
            )


            if force_window_to_front(
                hwnd
            ):

                print(
                    "[launcher_server] "
                    "Game window brought to foreground."
                )


                return True


        except Exception as e:

            print(
                "[launcher_server] "
                f"Could not activate window "
                f"{hwnd}: {e}"
            )


    return False


# ============================================================
# WAIT FOR GAME WINDOW
# ============================================================

def wait_for_game_window(process, exe_path):
    """
    Waits for the game window to appear.

    Unity games can take several seconds to initialize, so
    we keep checking for up to 15 seconds.

    Note: we deliberately do NOT stop just because
    `process` (the process we originally launched via
    Popen) has exited. Some packaged games - this is common
    with Unreal builds - use a small bootstrapper exe that
    launches the real game as a child process and then exits
    itself almost immediately. If we bailed out here based on
    `process.poll()`, we'd give up before the real game window
    ever had a chance to appear. Instead we keep polling as
    long as SOMETHING in the process's tree is still alive.
    """

    # --------------------------------------------------------
    # 60 attempts × 0.25 seconds = 15 seconds.
    # --------------------------------------------------------

    for attempt in range(60):


        # ----------------------------------------------------
        # Try to find and activate the window. This also
        # covers child processes spawned by a bootstrapper.
        # ----------------------------------------------------

        if bring_process_to_front(
            process.pid,
            exe_path
        ):

            print(
                "[launcher_server] "
                "Game successfully activated."
            )

            return


        # ----------------------------------------------------
        # Stop if nothing in the process's tree is alive
        # anymore (the launched process AND any children it
        # may have spawned). This replaces the old check that
        # only looked at the original process, which false-
        # positived on bootstrapper-style launchers.
        # ----------------------------------------------------

        tree_pids = get_process_tree_pids(
            process.pid
        )


        if not is_any_process_alive(tree_pids):

            print(
                "[launcher_server] "
                "Game process tree exited before its window "
                "appeared."
            )

            return


        # ----------------------------------------------------
        # Wait before trying again.
        # ----------------------------------------------------

        time.sleep(0.25)


    print(
        "[launcher_server] "
        "Could not find the game window after "
        "15 seconds:"
    )

    print(
        f"    {exe_path}"
    )


# ============================================================
# HTTP HANDLER
# ============================================================

class Handler(BaseHTTPRequestHandler):


    # ========================================================
    # GET
    # ========================================================

    def do_GET(self):

        url_path = (
            urlparse(self.path).path
        )

        if url_path == "/games":
            self._json_response(200, discover_games())
            return


        # ----------------------------------------------------
        # Root URL -> launcher.html
        # ----------------------------------------------------

        if url_path == "/":

            target = HTML_FILE


        else:

            target = (
                WEB_ROOT
                / url_path.lstrip("/")
            ).resolve()


        # ----------------------------------------------------
        # Check file
        # ----------------------------------------------------

        if (
            not target.exists()
            or not target.is_file()
        ):

            self.send_error(
                404,
                f"Not found: {url_path}"
            )

            return


        # ----------------------------------------------------
        # Content type
        # ----------------------------------------------------

        content_type = CONTENT_TYPES.get(
            target.suffix.lower(),
            "application/octet-stream"
        )


        # ----------------------------------------------------
        # Read file
        # ----------------------------------------------------

        try:

            data = target.read_bytes()

        except Exception as e:

            self.send_error(
                500,
                f"Could not read file: {e}"
            )

            return


        # ----------------------------------------------------
        # Send response
        # ----------------------------------------------------

        self.send_response(
            200
        )


        self.send_header(
            "Content-Type",
            content_type
        )


        self.send_header(
            "Content-Length",
            str(len(data))
        )


        self.end_headers()


        self.wfile.write(
            data
        )

    def _is_same_origin_request(self):
        origin = self.headers.get("Origin")
        if not origin:
            return False

        try:
            parsed_origin = urlparse(origin)
            origin_port = parsed_origin.port
            origin_host = parsed_origin.hostname
        except ValueError:
            return False

        return (
            parsed_origin.scheme == "http"
            and origin_host in {"127.0.0.1", "localhost"}
            and origin_port == self.server.server_port
        )

    def _read_json_payload(self, maximum_bytes=65536):
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self._json_response(400, {"ok": False, "error": "Invalid Content-Length"})
            return None

        if length < 0 or length > maximum_bytes:
            self._json_response(413, {"ok": False, "error": "Request body is too large"})
            return None

        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._json_response(400, {"ok": False, "error": "Invalid JSON request body"})
            return None

        if not isinstance(payload, dict):
            self._json_response(400, {"ok": False, "error": "Expected a JSON object"})
            return None

        return payload

    def _get_upload_stage(self):
        query = parse_qs(urlparse(self.path).query)
        upload_id = query.get("id", [""])[0]

        if not re.fullmatch(r"[0-9a-f]{32}", upload_id):
            self._json_response(400, {"ok": False, "error": "Invalid upload ID"})
            return None

        stage = ACTIVE_UPLOADS.get(upload_id)
        if stage is None or not stage.is_dir():
            self._json_response(404, {"ok": False, "error": "Upload session not found"})
            return None

        return upload_id, stage

    def _begin_game_upload(self):
        try:
            UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
            upload_id = uuid.uuid4().hex
            stage = UPLOADS_DIR / upload_id
            (stage / "files").mkdir(parents=True)
            ACTIVE_UPLOADS[upload_id] = stage
        except OSError as error:
            self._json_response(500, {"ok": False, "error": f"Could not start upload: {error}"})
            return

        self._json_response(201, {"ok": True, "uploadId": upload_id})

    def _receive_upload_file(self, destination):
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self._json_response(411, {"ok": False, "error": "Content-Length is required"})
            return False

        if length < 0:
            self._json_response(400, {"ok": False, "error": "Invalid file size"})
            return False

        try:
            if length > shutil.disk_usage(UPLOADS_DIR).free:
                self._json_response(507, {"ok": False, "error": "Not enough disk space"})
                return False

            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open("xb") as uploaded_file:
                remaining = length
                while remaining:
                    chunk = self.rfile.read(min(1024 * 1024, remaining))
                    if not chunk:
                        raise OSError("Upload ended before all file data arrived")
                    uploaded_file.write(chunk)
                    remaining -= len(chunk)
        except FileExistsError:
            self._json_response(409, {"ok": False, "error": "That file was already uploaded"})
            return False
        except OSError as error:
            destination.unlink(missing_ok=True)
            self._json_response(500, {"ok": False, "error": f"Could not save uploaded file: {error}"})
            return False

        return True

    def _upload_game_file(self):
        upload = self._get_upload_stage()
        if upload is None:
            return
        _, stage = upload

        query = parse_qs(urlparse(self.path).query)
        try:
            relative_path = _safe_upload_relative_path(query.get("path", [""])[0])
        except ValueError as error:
            self._json_response(400, {"ok": False, "error": str(error)})
            return

        destination = stage / "files" / relative_path
        if self._receive_upload_file(destination):
            self._json_response(200, {"ok": True})

    def _upload_game_poster(self):
        upload = self._get_upload_stage()
        if upload is None:
            return
        _, stage = upload

        query = parse_qs(urlparse(self.path).query)
        filename = query.get("name", [""])[0]
        extension = Path(filename).suffix.lower()
        if (
            not filename
            or "/" in filename
            or "\\" in filename
            or extension not in SUPPORTED_POSTER_EXTENSIONS
        ):
            self._json_response(400, {"ok": False, "error": "Choose a supported image file"})
            return

        if self._receive_upload_file(stage / f"poster{extension}"):
            self._json_response(200, {"ok": True})

    def _cancel_game_upload(self):
        upload = self._get_upload_stage()
        if upload is None:
            return
        upload_id, stage = upload

        try:
            shutil.rmtree(stage)
        except OSError as error:
            self._json_response(500, {"ok": False, "error": f"Could not remove upload: {error}"})
            return

        ACTIVE_UPLOADS.pop(upload_id, None)
        self._json_response(200, {"ok": True})

    def _finish_game_upload(self):
        payload = self._read_json_payload()
        if payload is None:
            return

        upload_id = payload.get("uploadId")
        if not isinstance(upload_id, str) or not re.fullmatch(r"[0-9a-f]{32}", upload_id):
            self._json_response(400, {"ok": False, "error": "Invalid upload ID"})
            return

        stage = ACTIVE_UPLOADS.get(upload_id)
        if stage is None or not stage.is_dir():
            self._json_response(404, {"ok": False, "error": "Upload session not found"})
            return

        name = payload.get("name")
        game_type = payload.get("type", "Game")
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 100:
            self._json_response(400, {"ok": False, "error": "Enter a game name (up to 100 characters)"})
            return
        if not isinstance(game_type, str) or len(game_type) > 50:
            self._json_response(400, {"ok": False, "error": "Game type must be 50 characters or fewer"})
            return

        game_kind = payload.get("gameKind")
        if not isinstance(game_kind, str) or game_kind not in {"desktop", "webgl"}:
            self._json_response(400, {"ok": False, "error": "Choose Windows or WebGL game format"})
            return

        try:
            entry_point = _safe_upload_relative_path(payload.get("entryPoint"))
        except ValueError as error:
            self._json_response(400, {"ok": False, "error": str(error)})
            return

        game_file = stage / "files" / entry_point
        expected_extension = ".exe" if game_kind == "desktop" else ".html"
        if game_file.suffix.lower() != expected_extension or not game_file.is_file():
            description = "an executable" if game_kind == "desktop" else "an HTML entry page"
            self._json_response(400, {"ok": False, "error": f"Select {description} from the uploaded folder"})
            return

        poster_files = [
            path
            for path in stage.glob("poster.*")
            if path.suffix.lower() in SUPPORTED_POSTER_EXTENSIONS and path.is_file()
        ]
        if len(poster_files) != 1:
            self._json_response(400, {"ok": False, "error": "Select a poster image"})
            return
        uploaded_poster = poster_files[0]

        slug = re.sub(r"[^a-z0-9]+", "-", name.strip().casefold()).strip("-")[:64]
        if not slug:
            slug = f"game-{upload_id[:8]}"

        games_root = ARCADE_GAMES_DIR if game_kind == "desktop" else WEBGL_GAMES_DIR
        game_dir = games_root / slug
        poster_path = POSTERS_DIR / f"{slug}{uploaded_poster.suffix.lower()}"
        if game_dir.exists() or poster_path.exists():
            self._json_response(409, {"ok": False, "error": "A game with that name is already installed"})
            return

        game_dir_created = False
        poster_created = False
        try:
            games_root.mkdir(parents=True, exist_ok=True)
            POSTERS_DIR.mkdir(parents=True, exist_ok=True)
            game_dir.mkdir()
            game_dir_created = True
            shutil.move(str(stage / "files"), str(game_dir / "files"))
            with uploaded_poster.open("rb") as source, poster_path.open("xb") as target:
                poster_created = True
                shutil.copyfileobj(source, target)

            manifest = {
                "name": name.strip(),
                "type": game_type.strip() or "Game",
                "poster": poster_path.name,
            }
            manifest["exe" if game_kind == "desktop" else "html"] = (
                Path("files") / entry_point
            ).as_posix()
            (game_dir / "game.json").write_text(
                json.dumps(manifest, indent=2) + "\n",
                encoding="utf-8",
            )
        except OSError as error:
            if game_dir_created and game_dir.exists():
                try:
                    shutil.rmtree(game_dir)
                except OSError as cleanup_error:
                    print(f"[launcher_server] Could not clean up {game_dir}: {cleanup_error}")
            if poster_created and poster_path.exists():
                try:
                    poster_path.unlink()
                except OSError as cleanup_error:
                    print(f"[launcher_server] Could not clean up {poster_path}: {cleanup_error}")
            self._json_response(500, {"ok": False, "error": f"Could not install game files: {error}"})
            return

        ACTIVE_UPLOADS.pop(upload_id, None)
        try:
            shutil.rmtree(stage)
        except OSError as error:
            print(f"[launcher_server] Could not remove completed upload {stage}: {error}")

        self._json_response(201, {"ok": True, "game": manifest})

    # ========================================================
    # POST /launch
    # ========================================================

    def do_POST(self):

        url_path = urlparse(self.path).path

        if url_path.startswith("/games") and not self._is_same_origin_request():
            self._json_response(403, {"ok": False, "error": "Request origin is not allowed"})
            return

        if url_path == "/games/upload":
            self._begin_game_upload()
            return
        if url_path == "/games/upload-file":
            self._upload_game_file()
            return
        if url_path == "/games/upload-poster":
            self._upload_game_poster()
            return
        if url_path == "/games/cancel-upload":
            self._cancel_game_upload()
            return
        if url_path == "/games":
            self._finish_game_upload()
            return
        if url_path != "/launch":
            self.send_error(404, "Unknown POST endpoint")
            return


        # ----------------------------------------------------
        # Read request body
        # ----------------------------------------------------

        try:

            length = int(
                self.headers.get(
                    "Content-Length",
                    0
                )
            )

        except ValueError:

            length = 0


        body = (
            self.rfile.read(length)
            if length
            else b"{}"
        )


        # ----------------------------------------------------
        # Parse JSON
        # ----------------------------------------------------

        try:

            payload = json.loads(
                body or b"{}"
            )


            exe_arg = payload.get(
                "exe",
                ""
            )

            webgl_arg = payload.get(
                "html",
                ""
            )


        except Exception:

            self._json_response(
                400,
                {
                    "ok": False,
                    "error": "Invalid request body"
                }
            )

            return


        # ----------------------------------------------------
        # Validate executable path
        # ----------------------------------------------------

        if not exe_arg and not webgl_arg:

            self._json_response(
                400,
                {
                    "ok": False,
                    "error": "Missing 'exe' path"
                }
            )

            return


        # ----------------------------------------------------
        # Resolve executable path.
        # ----------------------------------------------------

        if  not validators.url(exe_arg):
            exe = Path(
                exe_arg
            )

        
            

            if not exe.is_absolute():

                exe = (
                    BASE_DIR
                    / exe
                ).resolve()
        


            # ----------------------------------------------------
            # Check executable exists.
            # ----------------------------------------------------

            if not exe.exists():

                self._json_response(
                    404,
                    {
                        "ok": False,
                        "error": (
                            f"Could not find: {exe}"
                        )
                    }
                )

                return


            if not exe.is_file() :

                self._json_response(
                    400,
                    {
                        "ok": False,
                        "error": (
                            f"Not a file: {exe}"
                        )
                    }
                )

                return


            # ----------------------------------------------------
            # Launch game.
            # ----------------------------------------------------

            try:
                url_path = (
                    urlparse(self.path).path
                )

                print()

                
                print(
                    "[launcher_server] "
                    f"Launching: {exe}"
                )

                
                process = subprocess.Popen(
                    [str(exe)],
                    cwd=str(exe.parent),
                    shell=True,
                )
                

                print(
                    "[launcher_server] "
                    f"Game PID: {process.pid}"
                )
            

            except Exception as e:

                print(
                    "[launcher_server] "
                    f"Launch failed: {e}"
                )


                self._json_response(
                    500,
                    {
                        "ok": False,
                        "error": str(e)
                    }
                )

                return


            # ----------------------------------------------------
            # Wait for the game window and bring it forward.
            #
            # This runs separately so the HTTP request can
            # immediately return to the browser.
            # ----------------------------------------------------

            threading.Thread(
                target=wait_for_game_window,
                args=(
                    process,
                    exe
                ),
                daemon=True
            ).start()


            # ----------------------------------------------------
            # Tell browser launch succeeded.
            # ----------------------------------------------------

            self._json_response(
                200,
                {
                    "ok": True,
                    "pid": process.pid
                }
            )

        else:
            #Launch url instead of executable
            #webgl = Path(
            #    exe_arg
            #)

            webgl = exe_arg
            
            # ----------------------------------------------------
            # Launch game from url.
            # ----------------------------------------------------
    
            try:
                print()
                print(
                    "[launcher_server] "
                    f"Opening WebGL game in kiosk mode: {webgl}"
                )
                process = open_webgl_game(webgl)
            except (OSError, RuntimeError) as error:
                print(
                    "[launcher_server] "
                    f"Launch failed: {error}"
                )
                self._json_response(
                    500,
                    {
                        "ok": False,
                        "error": str(error)
                    }
                )
                return

            if process:
                print(
                    "[launcher_server] "
                    f"WebGL browser PID: {process.pid}"
                )

            # ----------------------------------------------------
            # Tell browser launch succeeded.
            # ----------------------------------------------------

            self._json_response(
                200,
                {
                    "ok": True,
                    "pid": process.pid if process else None
                }
            )


    # ========================================================
    # JSON RESPONSE
    # ========================================================

    def _json_response(
        self,
        status,
        payload
    ):

        data = json.dumps(
            payload
        ).encode("utf-8")


        self.send_response(
            status
        )


        self.send_header(
            "Content-Type",
            "application/json; charset=utf-8"
        )


        self.send_header(
            "Content-Length",
            str(len(data))
        )


        self.end_headers()


        self.wfile.write(
            data
        )


    # ========================================================
    # QUIET REQUEST LOGGING
    # ========================================================

    def log_message(
        self,
        format,
        *args
    ):

        print(
            "[launcher_server] "
            f"{self.address_string()} - "
            f"{format % args}"
        )


# ============================================================
# OPEN BROWSER IN KIOSK MODE
# ============================================================

def _find_kiosk_browser():
    chrome_paths = [
        Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
        Path(Path.home() / r"AppData\Local\Google\Chrome\Application\chrome.exe"),
    ]
    edge_paths = [
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
        Path(Path.home() / r"AppData\Local\Microsoft\Edge\Application\msedge.exe"),
    ]

    chrome = next((path for path in chrome_paths if path.exists()), None)
    if chrome:
        return chrome, "chrome"

    edge = next((path for path in edge_paths if path.exists()), None)
    if edge:
        return edge, "edge"

    return None


def _kiosk_browser_command(browser, url):
    executable, browser_kind = browser
    command = [str(executable), "--kiosk", "--no-first-run", "--new-window"]

    if browser_kind == "edge":
        command.append("--edge-kiosk-type=fullscreen")

    command.append(url)
    return command


def open_webgl_game(url):
    browser = _find_kiosk_browser()
    if browser:
        return subprocess.Popen(_kiosk_browser_command(browser, url))

    print(
        "[launcher_server] Chrome and Edge were not found; "
        "opening WebGL game in the default browser (fullscreen is not guaranteed)."
    )
    if not webbrowser.open(url):
        raise RuntimeError("Could not open the WebGL game in the default browser")

    return None


def open_kiosk_browser(url):
    """
    Opens Chrome in kiosk mode, with Microsoft Edge as a fullscreen kiosk
    fallback when Chrome is not installed.
    """
    browser = _find_kiosk_browser()
    if browser:
        executable, browser_kind = browser
        if browser_kind == "edge":
            print(
                "[launcher_server] Chrome was not found; opening Microsoft "
                "Edge in fullscreen kiosk mode."
            )
        else:
            print("[launcher_server] Opening Chrome in kiosk mode...")

        subprocess.Popen(_kiosk_browser_command(browser, url))
        return True

    print(
        "[launcher_server] Chrome and Edge were not found; "
        "opening launcher using the default browser instead."
    )
    webbrowser.open(url)
    return False


# ============================================================
# MAIN
# ============================================================

def main():

    # --------------------------------------------------------
    # Check launcher.html.
    # --------------------------------------------------------

    if not HTML_FILE.exists():

        print(
            "[launcher_server] "
            "Could not find launcher.html:"
        )


        print(
            f"    {HTML_FILE}"
        )


        print(
            "\nPut launcher_server.py in the same folder "
            "as launcher.html and try again."
        )


        return


    # --------------------------------------------------------
    # Create server.
    # --------------------------------------------------------

    server = ThreadingHTTPServer(
        (
            "127.0.0.1",
            PORT
        ),
        Handler
    )


    url = (
        f"http://127.0.0.1:{PORT}/"
    )


    # --------------------------------------------------------
    # Console information.
    # --------------------------------------------------------

    print()

    print(
        "=" * 60
    )

    print(
        "       INTER ARCADE GAMES LAUNCHER"
    )

    print(
        "=" * 60
    )

    print()

    print(
        f"Server running at: {url}"
    )

    print()

    print(
        "Chrome will open in kiosk mode; Edge is the fullscreen kiosk fallback."
    )

    print(
        "Games will automatically be brought to the foreground."
    )

    print()

    print(
        "Press Ctrl+C in this window to stop the launcher."
    )

    print()


    # --------------------------------------------------------
    # Open the launcher in a kiosk browser.
    # --------------------------------------------------------

    open_kiosk_browser(
        url
    )


    # --------------------------------------------------------
    # Start server.
    # --------------------------------------------------------

    try:

        server.serve_forever()


    except KeyboardInterrupt:

        print()

        print(
            "[launcher_server] "
            "Shutting down..."
        )


        server.shutdown()


        print(
            "[launcher_server] "
            "Launcher stopped."
        )


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":

    main()