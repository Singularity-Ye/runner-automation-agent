import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional, Tuple

_COMMON_MUMU_ADB_PATHS = tuple(
    Path(f"{drive}/{sub}")
    for drive in ("D:", "C:", "E:", "F:")
    for sub in (
        "Program Files/Netease/MuMu/nx_device/15.0/shell/adb.exe",
        "Program Files/Netease/MuMu/nx_main/adb.exe",
        "Program Files/Netease/MuMu/shell/adb.exe",
        "Program Files/Netease/MuMuPlayer-12.0/shell/adb.exe",
        "Program Files/Netease/MuMuPlayerGlobal-12.0/shell/adb.exe",
        "Netease/MuMu/nx_device/15.0/shell/adb.exe",
        "Netease/MuMu/shell/adb.exe",
    )
)

_DEFAULT_SERIALS = ("127.0.0.1:16384", "127.0.0.1:7555", "emulator-5554", "127.0.0.1:5555", "127.0.0.1:62001")


def find_mumu_adb(explicit_path: Optional[str | Path] = None) -> Optional[Path]:
    for cand in (explicit_path, os.environ.get("ADB_PATH", "").strip() or None):
        if cand:
            p = Path(cand)
            if p.is_file():
                return p
    # Discover adb.exe inside any running or configured MuMu install directory
    try:
        from runner_agent.capture.mumu_ipc import _discover_mumu_roots

        for root in _discover_mumu_roots():
            for rel in ("nx_device/15.0/shell/adb.exe", "nx_main/adb.exe", "shell/adb.exe"):
                p = root / rel
                if p.is_file():
                    return p
    except Exception:
        pass
    for candidate in _COMMON_MUMU_ADB_PATHS:
        if candidate.is_file():
            return candidate
    which = shutil.which("adb")
    return Path(which) if which else None


def _popen_kwargs() -> dict:
    if sys.platform == "win32":
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}
    return {}


class AdbTouchController:
    """
    Translates high-level runner decisions into direct Android touchscreen swipes
    through a persistent `adb shell` pipe, bypassing desktop keymapper issues.
    """

    def __init__(
        self,
        adb_path: str | Path,
        serial: str,
        screen_size: Tuple[int, int] = (1080, 1920),
        cooldown_seconds: float = 0.22,
        *,
        swipe_duration_ms: int = 35,
        async_swipe: bool = False,
        clock=time.monotonic,
    ):
        import queue
        import threading

        self.adb_path = str(adb_path)
        self.serial = serial
        self.screen_w, self.screen_h = screen_size
        self.cooldown_seconds = cooldown_seconds
        self.swipe_duration_ms = max(20, int(swipe_duration_ms))
        self.async_swipe = bool(async_swipe)
        self.last_action_time = float("-inf")
        self.last_swipe_latency_ms = float(self.swipe_duration_ms) + 65.0
        self._clock = clock
        self._shell: Optional[subprocess.Popen] = None
        self._queue: Optional[queue.Queue] = None
        self._worker: Optional[threading.Thread] = None
        self._open_shell()
        if self.async_swipe:
            self._queue = queue.Queue(maxsize=2)
            self._worker = threading.Thread(target=self._worker_loop, daemon=True)
            self._worker.start()

    def _worker_loop(self) -> None:
        assert self._queue is not None
        while True:
            item = self._queue.get()
            if item is None:
                self._queue.task_done()
                break
            kind, arg = item
            try:
                if kind == "SWIPE":
                    self._send_swipe(arg)
                elif kind == "DOUBLE":
                    self._send_swipe(arg)
                    time.sleep(0.11)
                    self._send_swipe(arg)
                elif kind == "HOLD":
                    nx, ny, ms = arg
                    self._send_hold(nx, ny, ms)
            except Exception:
                pass
            finally:
                self._queue.task_done()

    def _open_shell(self, *, handshake_timeout: float = 3.0) -> None:
        import threading

        self._shell = subprocess.Popen(
            [self.adb_path, "-s", self.serial, "shell"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            **_popen_kwargs(),
        )
        assert self._shell.stdin is not None and self._shell.stdout is not None
        timer = threading.Timer(handshake_timeout, self._shell.terminate)
        timer.start()
        try:
            self._shell.stdin.write(b"echo __ADB_READY__\n")
            self._shell.stdin.flush()
            line = self._shell.stdout.readline()
        finally:
            timer.cancel()
        if b"__ADB_READY__" not in line:
            self.close()
            raise RuntimeError(f"ADB shell handshake failed for {self.serial}: {line!r}")

    @classmethod
    def auto_connect(
        cls,
        *,
        adb_path: Optional[str | Path] = None,
        cooldown_seconds: float = 0.20,
        swipe_duration_ms: int = 28,
        async_swipe: bool = True,
    ) -> Optional["AdbTouchController"]:
        exe = find_mumu_adb(adb_path)
        if exe is None:
            return None

        kwargs = _popen_kwargs()
        env_serial = os.environ.get("ADB_SERIAL", "").strip()
        probe_targets = [env_serial] if env_serial and ":" in env_serial else ["127.0.0.1:16384", "127.0.0.1:7555"]
        for target in probe_targets:
            try:
                subprocess.run(
                    [str(exe), "connect", target],
                    capture_output=True,
                    timeout=3,
                    **kwargs,
                )
            except Exception:
                pass

        try:
            devices_out = subprocess.check_output(
                [str(exe), "devices"], text=True, timeout=3, **kwargs
            )
        except Exception:
            return None

        online = []
        for line in devices_out.splitlines()[1:]:
            parts = line.strip().split()
            if len(parts) >= 2 and parts[1] == "device":
                online.append(parts[0])

        # Fallback probe for BlueStacks / Nox if no MuMu/USB device is online yet
        if not online and not env_serial:
            for extra in ("127.0.0.1:5555", "127.0.0.1:62001"):
                try:
                    subprocess.run([str(exe), "connect", extra], capture_output=True, timeout=2, **kwargs)
                except Exception:
                    pass
            try:
                devices_out = subprocess.check_output([str(exe), "devices"], text=True, timeout=3, **kwargs)
                for line in devices_out.splitlines()[1:]:
                    parts = line.strip().split()
                    if len(parts) >= 2 and parts[1] == "device":
                        online.append(parts[0])
            except Exception:
                pass

        chosen = env_serial if (env_serial and env_serial in online) else None
        if chosen is None:
            for preferred in _DEFAULT_SERIALS:
                if preferred in online:
                    chosen = preferred
                    break
        if chosen is None and online:
            chosen = online[0]
        if chosen is None:
            return None

        screen_size = (1080, 1920)
        try:
            wm_out = subprocess.check_output(
                [str(exe), "-s", chosen, "shell", "wm", "size"],
                text=True,
                timeout=3,
                **kwargs,
            )
            m = re.search(r"(\d+)\s*x\s*(\d+)", wm_out)
            if m:
                screen_size = (int(m.group(1)), int(m.group(2)))
        except Exception:
            return None

        try:
            return cls(
                adb_path=exe,
                serial=chosen,
                screen_size=screen_size,
                cooldown_seconds=cooldown_seconds,
                swipe_duration_ms=swipe_duration_ms,
                async_swipe=async_swipe,
            )
        except Exception:
            return None

    def _swipe_coords(self, direction: str) -> Optional[Tuple[int, int, int, int]]:
        cx = int(self.screen_w * 0.50)
        cy = int(self.screen_h * 0.62)
        dx = max(120, int(self.screen_w * 0.28))
        dy = max(180, int(self.screen_h * 0.20))
        if direction == "UP":
            return cx, cy, cx, cy - dy
        if direction == "DOWN":
            return cx, cy, cx, cy + dy
        if direction == "LEFT":
            return cx, cy, cx - dx, cy
        if direction == "RIGHT":
            return cx, cy, cx + dx, cy
        return None

    def _send_swipe(self, direction: str) -> None:
        coords = self._swipe_coords(direction)
        if coords is None:
            return
        if self._shell is None or self._shell.poll() is not None:
            self._open_shell()
        assert self._shell is not None and self._shell.stdin is not None and self._shell.stdout is not None
        x1, y1, x2, y2 = coords
        t_start = time.monotonic()
        cmd = f"input swipe {x1} {y1} {x2} {y2} {self.swipe_duration_ms}; echo __SWIPE_OK__\n"
        self._shell.stdin.write(cmd.encode("ascii"))
        self._shell.stdin.flush()
        while True:
            line = self._shell.stdout.readline()
            if not line:
                raise RuntimeError("ADB shell pipe closed unexpectedly")
            if b"__SWIPE_OK__" in line:
                break
        self.last_swipe_latency_ms = max(20.0, (time.monotonic() - t_start) * 1000.0)

    def tap(self, norm_x: float, norm_y: float) -> None:
        """Tap a normalized screen coordinate [0..1, 0..1] via the persistent ADB shell."""
        if self._shell is None or self._shell.poll() is not None:
            self._open_shell()
        assert self._shell is not None and self._shell.stdin is not None and self._shell.stdout is not None
        x = max(0, min(self.screen_w - 1, round(self.screen_w * norm_x)))
        y = max(0, min(self.screen_h - 1, round(self.screen_h * norm_y)))
        cmd = f"input tap {x} {y}; echo __TAP_OK__\n"
        self._shell.stdin.write(cmd.encode("ascii"))
        self._shell.stdin.flush()
        while True:
            line = self._shell.stdout.readline()
            if not line:
                raise RuntimeError("ADB shell pipe closed unexpectedly")
            if b"__TAP_OK__" in line:
                break

    def _send_hold(self, norm_x: float, norm_y: float, duration_ms: int = 420) -> None:
        if self._shell is None or self._shell.poll() is not None:
            self._open_shell()
        assert self._shell is not None and self._shell.stdin is not None and self._shell.stdout is not None
        x = max(0, min(self.screen_w - 1, round(self.screen_w * norm_x)))
        y = max(0, min(self.screen_h - 1, round(self.screen_h * norm_y)))
        ms = max(80, int(duration_ms))
        cmd = f"input swipe {x} {y} {x} {y} {ms}; echo __HOLD_OK__\n"
        self._shell.stdin.write(cmd.encode("ascii"))
        self._shell.stdin.flush()
        while True:
            line = self._shell.stdout.readline()
            if not line:
                raise RuntimeError("ADB shell pipe closed unexpectedly")
            if b"__HOLD_OK__" in line:
                break

    def hold(self, norm_x: float, norm_y: float, duration_ms: int = 420) -> None:
        """Press and hold a normalized coordinate [0..1, 0..1] via ADB swipe-in-place (async when worker active)."""
        ms = max(80, int(duration_ms))
        if self._queue is not None:
            try:
                self._queue.put_nowait(("HOLD", (norm_x, norm_y, ms)))
                return
            except Exception:
                pass
        self._send_hold(norm_x, norm_y, ms)

    def execute(self, action: str) -> bool:
        if action == "NOOP":
            return False
        now = self._clock()
        if now - self.last_action_time < self.cooldown_seconds:
            return False

        if action in ("UP", "DOWN", "LEFT", "RIGHT"):
            if self._queue is not None:
                try:
                    self._queue.put_nowait(("SWIPE", action))
                except Exception:
                    return False
            else:
                self._send_swipe(action)
            self.last_action_time = now
            return True
        if action == "DOUBLE_LEFT":
            if self._queue is not None:
                try:
                    self._queue.put_nowait(("DOUBLE", "LEFT"))
                except Exception:
                    return False
            else:
                self._send_swipe("LEFT")
                time.sleep(0.11)
                self._send_swipe("LEFT")
            self.last_action_time = now + 0.18
            return True
        if action == "DOUBLE_RIGHT":
            if self._queue is not None:
                try:
                    self._queue.put_nowait(("DOUBLE", "RIGHT"))
                except Exception:
                    return False
            else:
                self._send_swipe("RIGHT")
                time.sleep(0.11)
                self._send_swipe("RIGHT")
            self.last_action_time = now + 0.18
            return True
        return False

    def close(self) -> None:
        if self._queue is not None:
            try:
                self._queue.put_nowait(None)
            except Exception:
                pass
            if self._worker is not None:
                self._worker.join(timeout=0.5)
            self._worker = None
            self._queue = None
        if self._shell is not None:
            try:
                if self._shell.stdin:
                    self._shell.stdin.write(b"exit\n")
                    self._shell.stdin.flush()
            except Exception:
                pass
            try:
                self._shell.terminate()
            except Exception:
                pass
            self._shell = None
