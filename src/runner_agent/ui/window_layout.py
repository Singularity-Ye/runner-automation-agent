"""Place the clean game and its separate observer on one Windows work area."""

import ctypes
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class WindowBounds:
    left: int
    top: int
    width: int
    height: int

    def browser_bounds(self, scale):
        return {key: round(value/scale) for key, value in vars(self).items()}


def split_work_area(area, padding=8, gap=12):
    usable = area.width-2*padding-gap
    if usable < 400 or area.height < 200:
        raise ValueError('Desktop work area is too small for two views')
    width = usable//2
    height = area.height-2*padding
    left = WindowBounds(area.left+padding, area.top+padding, width, height)
    right = WindowBounds(left.left+width+gap, left.top, usable-width, height)
    return left, right


def desktop_work_area():
    if os.name != 'nt':
        raise RuntimeError('Automatic desktop arrangement currently requires Windows')
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    # Use physical pixels for OpenCV and convert once for Chromium's DIP bounds.
    user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
    user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    rect = wintypes.RECT()
    if not user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):
        raise ctypes.WinError()
    scale = user32.GetDpiForSystem()/96
    return WindowBounds(rect.left, rect.top, rect.right-rect.left, rect.bottom-rect.top), scale
