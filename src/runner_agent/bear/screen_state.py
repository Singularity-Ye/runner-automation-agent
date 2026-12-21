"""Lightweight HSV screen state classifier for Bear Run menus, canyon vine swings, and active play."""
from __future__ import annotations

import cv2
import numpy as np

HOME_START_TAP = (0.64, 0.78)
REVIVE_GIVEUP_TAP = (0.11, 0.96)
SCORE_RESTART_TAP = (0.50, 0.94)


def classify_bear_screen(frame: np.ndarray) -> str:
    """Classify a Bear Run BGR frame into: revive | score | home | ocean | canyon_vine | play | unknown."""
    if frame is None or frame.size == 0:
        return "unknown"
    h, w = frame.shape[:2]
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

    # Top-left || pause icon is ONLY visible during active gameplay (never on home, revive, or score screens).
    proi = hsv[int(h * 0.020) : int(h * 0.060), int(w * 0.032) : int(w * 0.092)]
    pause_bars = float(((proi[:, :, 1] < 70) & (proi[:, :, 2] > 180)).mean())
    pause_brown = float(((proi[:, :, 0] >= 10) & (proi[:, :, 0] <= 26) & (proi[:, :, 1] >= 80) & (proi[:, :, 2] >= 80)).mean())
    has_pause_hud = pause_brown >= 0.50 and pause_bars >= 0.03

    # 1. Crash / Revive screen: dual green + blue "免费复活" pills at y=0.77..0.83
    btn_l = hsv[int(h * 0.77) : int(h * 0.83), int(w * 0.12) : int(w * 0.42)]
    btn_r = hsv[int(h * 0.77) : int(h * 0.83), int(w * 0.60) : int(w * 0.90)]
    rev_green = float(((btn_l[:, :, 0] >= 38) & (btn_l[:, :, 0] <= 82) & (btn_l[:, :, 1] >= 90) & (btn_l[:, :, 2] >= 90)).mean())
    rev_blue = float(((btn_r[:, :, 0] >= 88) & (btn_r[:, :, 0] <= 112) & (btn_r[:, :, 1] >= 90) & (btn_r[:, :, 2] >= 90)).mean())
    if not has_pause_hud and rev_green >= 0.40 and rev_blue >= 0.40:
        return "revive"

    # 2. Score / Settlement screen: big yellow "重新开始" button at bottom center (must not have gameplay pause HUD)
    score_roi = hsv[int(h * 0.91) : int(h * 0.97), int(w * 0.33) : int(w * 0.67)]
    score_yellow = float(
        ((score_roi[:, :, 0] >= 18) & (score_roi[:, :, 0] <= 35) & (score_roi[:, :, 1] >= 90) & (score_roi[:, :, 2] >= 110)).mean()
    )
    if not has_pause_hud and score_yellow >= 0.68 and rev_green < 0.20:
        return "score"

    # 3. Bottom wooden boardwalk (center + wide strip for boost-pad overlays) vs waterfall canyon mist
    road_roi = hsv[int(h * 0.74) : int(h * 0.89), int(w * 0.24) : int(w * 0.76)]
    wide_roi = hsv[int(h * 0.74) : int(h * 0.89), int(w * 0.14) : int(w * 0.86)]
    wood_ratio = float(
        (
            (road_roi[:, :, 0] >= 10)
            & (road_roi[:, :, 0] <= 28)
            & (road_roi[:, :, 1] >= 45)
            & (road_roi[:, :, 1] <= 170)
            & (road_roi[:, :, 2] >= 110)
        ).mean()
    )
    wide_wood = float(
        (
            (wide_roi[:, :, 0] >= 10)
            & (wide_roi[:, :, 0] <= 28)
            & (wide_roi[:, :, 1] >= 45)
            & (wide_roi[:, :, 1] <= 170)
            & (wide_roi[:, :, 2] >= 110)
        ).mean()
    )
    mushroom_glow = float(
        (
            (road_roi[:, :, 0] >= 12)
            & (road_roi[:, :, 0] <= 32)
            & (road_roi[:, :, 1] >= 140)
            & (road_roi[:, :, 2] >= 150)
        ).mean()
    )

    # 4. Home screen: big green "开始跑酷" button at (0.45..0.84, 0.74..0.82) while boardwalk absent
    home_roi = hsv[int(h * 0.74) : int(h * 0.82), int(w * 0.45) : int(w * 0.84)]
    home_green = float(
        ((home_roi[:, :, 0] >= 35) & (home_roi[:, :, 0] <= 78) & (home_roi[:, :, 1] >= 100) & (home_roi[:, :, 2] >= 100)).mean()
    )
    if not has_pause_hud and home_green >= 0.38 and wood_ratio < 0.45:
        return "home"

    # 5. Shallow ocean / swimming stage (requires active pause HUD + dense saturated cyan water)
    ocean_aqua = float(
        (
            (road_roi[:, :, 0] >= 86)
            & (road_roi[:, :, 0] <= 114)
            & (road_roi[:, :, 1] >= 115)
            & (road_roi[:, :, 2] >= 135)
        ).mean()
    )
    if has_pause_hud and wood_ratio <= 0.15 and wide_wood <= 0.18 and ocean_aqua >= 0.45:
        return "ocean"

    # 6. Waterfall canyon / river chasm (requires active pause HUD; no wood floor, pale mist/chasm)
    mist_ratio = float(
        (
            ((road_roi[:, :, 1] < 55) & (road_roi[:, :, 2] > 140))
            | ((road_roi[:, :, 0] >= 85) & (road_roi[:, :, 0] <= 115) & (road_roi[:, :, 2] > 80))
        ).mean()
    )
    if has_pause_hud and wood_ratio <= 0.10 and wide_wood <= 0.12 and mist_ratio >= 0.35:
        return "canyon_vine"

    # 7. Active boardwalk play (also keep alive over boost pads and close mushroom-cap bounces)
    if has_pause_hud and (wood_ratio >= 0.25 or wide_wood >= 0.20 or mushroom_glow >= 0.25):
        return "play"

    return "unknown"
