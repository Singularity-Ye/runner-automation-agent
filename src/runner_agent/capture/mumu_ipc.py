"""Zero-occlusion background screen capture for NetEase MuMu 12/15 via external_renderer_ipc.dll."""
from __future__ import annotations

import ctypes
import os
from pathlib import Path
from typing import Dict, Optional

import cv2
import numpy as np


def _discover_mumu_roots() -> list[Path]:
    """Return candidate MuMu install root directories in priority order."""
    roots: list[Path] = []
    env_root = os.environ.get("MUMU_INSTALL_DIR", "").strip()
    if env_root:
        roots.append(Path(env_root))

    # Inspect running MuMu executable paths on Windows when available
    try:
        import psutil  # type: ignore

        for proc in psutil.process_iter(["name", "exe"]):
            name = (proc.info.get("name") or "").lower()
            exe = proc.info.get("exe") or ""
            if not exe or not any(tok in name for tok in ("mumunxmain", "mumuplayer", "mumunxdevice")):
                continue
            p = Path(exe).resolve()
            # Prefer top-level MuMu root containing nx_main/sdk (MuMu 15) before nested nx_device/15.0/shell
            for anc in p.parents:
                if (anc / "nx_main" / "sdk" / "external_renderer_ipc.dll").is_file():
                    roots.append(anc)
                    break
            else:
                for anc in p.parents:
                    if (anc / "shell" / "sdk" / "external_renderer_ipc.dll").is_file() and (anc / "vms").is_dir():
                        roots.append(anc)
                        break
    except Exception:
        pass

    for drive in ("D:", "C:", "E:", "F:"):
        for sub in (
            "Program Files/Netease/MuMu",
            "Program Files/Netease/MuMuPlayer-12.0",
            "Program Files/Netease/MuMuPlayerGlobal-12.0",
            "Netease/MuMu",
        ):
            roots.append(Path(f"{drive}/{sub}"))

    dedup: list[Path] = []
    seen: set[str] = set()
    for r in roots:
        key = str(r).lower()
        if key not in seen and r.is_dir():
            seen.add(key)
            dedup.append(r)
    return dedup


def find_mumu_ipc_dll(install_root: Path | None = None) -> tuple[Path, Path] | None:
    """Locate (dll_path, connect_folder) for MuMu external_renderer_ipc.dll."""
    candidates = [install_root] if install_root is not None else _discover_mumu_roots()
    for root in candidates:
        if root is None or not root.is_dir():
            continue
        for rel in (
            "nx_main/sdk/external_renderer_ipc.dll",
            "shell/sdk/external_renderer_ipc.dll",
            "nx_device/15.0/shell/sdk/external_renderer_ipc.dll",
        ):
            dll = root / rel
            if dll.is_file():
                return dll, root
    return None


class MuMuIpcCapture:
    """
    Captures MuMu 12/15 rendered frames directly from shared renderer memory.
    Works even when the MuMu window is completely covered in the background.
    """

    def __init__(
        self,
        dll_path: Path,
        install_root: Path,
        *,
        instance_index: int = 0,
        display_id: int = 0,
        max_height: int = 960,
    ) -> None:
        self.dll_path = Path(dll_path)
        self.install_root = Path(install_root)
        self.instance_index = int(instance_index)
        self.display_id = int(display_id)
        self.max_height = max(0, int(max_height))

        self._lib = ctypes.WinDLL(str(self.dll_path))
        self._lib.nemu_connect.argtypes = [ctypes.c_wchar_p, ctypes.c_int]
        self._lib.nemu_connect.restype = ctypes.c_int
        self._lib.nemu_disconnect.argtypes = [ctypes.c_int]
        self._lib.nemu_disconnect.restype = None
        self._lib.nemu_capture_display.argtypes = [
            ctypes.c_int,
            ctypes.c_uint,
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_int),
            ctypes.c_void_p,
        ]
        self._lib.nemu_capture_display.restype = ctypes.c_int

        self._handle = int(self._lib.nemu_connect(str(self.install_root), self.instance_index))
        if self._handle <= 0:
            raise RuntimeError(
                f"nemu_connect failed for {self.install_root} (index={self.instance_index}, handle={self._handle})"
            )

        self._raw_w = 0
        self._raw_h = 0
        self._buf: np.ndarray | None = None
        self._out_w = 0
        self._out_h = 0
        self._query_size()

    def _query_size(self) -> tuple[int, int]:
        w = ctypes.c_int(0)
        h = ctypes.c_int(0)
        ret = int(self._lib.nemu_capture_display(self._handle, self.display_id, 0, ctypes.byref(w), ctypes.byref(h), None))
        if ret != 0 or w.value <= 0 or h.value <= 0:
            raise RuntimeError(f"nemu_capture_display size query failed (ret={ret}, size={w.value}x{h.value})")
        if w.value != self._raw_w or h.value != self._raw_h or self._buf is None:
            self._raw_w = int(w.value)
            self._raw_h = int(h.value)
            self._buf = np.empty((self._raw_h, self._raw_w, 4), dtype=np.uint8)
            if self.max_height > 0 and self._raw_h > self.max_height:
                scale = self.max_height / float(self._raw_h)
                self._out_w = max(2, int(round(self._raw_w * scale)))
                self._out_h = self.max_height
            else:
                self._out_w = self._raw_w
                self._out_h = self._raw_h
        return self._raw_w, self._raw_h

    @property
    def width(self) -> int:
        return self._out_w

    @property
    def height(self) -> int:
        return self._out_h

    @property
    def region(self) -> Dict[str, object]:
        return {
            "left": 0,
            "top": 0,
            "width": self._out_w,
            "height": self._out_h,
            "native_width": self._raw_w,
            "native_height": self._raw_h,
            "backend": "mumu_ipc",
        }

    def refresh_mumu_window(self) -> bool:
        """Check whether MuMu display orientation/size changed."""
        if self._handle <= 0:
            return False
        try:
            self._query_size()
            return True
        except Exception:
            return False

    def grab(self) -> np.ndarray:
        """Grab one clean BGR frame directly from MuMu's background renderer."""
        if self._handle <= 0:
            raise RuntimeError("MuMuIpcCapture is already closed")
        if self._buf is None:
            self._query_size()
        assert self._buf is not None
        w = ctypes.c_int(self._raw_w)
        h = ctypes.c_int(self._raw_h)
        ret = int(
            self._lib.nemu_capture_display(
                self._handle,
                self.display_id,
                self._buf.nbytes,
                ctypes.byref(w),
                ctypes.byref(h),
                self._buf.ctypes.data,
            )
        )
        if ret != 0 or w.value != self._raw_w or h.value != self._raw_h:
            self._query_size()
            assert self._buf is not None
            w = ctypes.c_int(self._raw_w)
            h = ctypes.c_int(self._raw_h)
            ret = int(
                self._lib.nemu_capture_display(
                    self._handle,
                    self.display_id,
                    self._buf.nbytes,
                    ctypes.byref(w),
                    ctypes.byref(h),
                    self._buf.ctypes.data,
                )
            )
            if ret != 0:
                raise RuntimeError(f"nemu_capture_display failed (ret={ret})")

        # MuMu IPC returns bottom-up RGBA; flip vertically and convert to OpenCV BGR.
        bgr = cv2.cvtColor(cv2.flip(self._buf, 0), cv2.COLOR_RGBA2BGR)
        if self._out_w != self._raw_w or self._out_h != self._raw_h:
            bgr = cv2.resize(bgr, (self._out_w, self._out_h), interpolation=cv2.INTER_AREA)
        return bgr

    def close(self) -> None:
        if self._handle > 0:
            try:
                self._lib.nemu_disconnect(self._handle)
            except Exception:
                pass
            self._handle = 0

    @classmethod
    def auto_connect(
        cls,
        *,
        install_root: Path | None = None,
        instance_index: int = 0,
        display_id: int = 0,
        max_height: int = 960,
    ) -> Optional["MuMuIpcCapture"]:
        """Try to attach to a running MuMu instance via external_renderer_ipc.dll."""
        found = find_mumu_ipc_dll(install_root=install_root)
        if found is None:
            return None
        dll_path, connect_root = found
        try:
            return cls(
                dll_path,
                connect_root,
                instance_index=instance_index,
                display_id=display_id,
                max_height=max_height,
            )
        except Exception:
            return None
