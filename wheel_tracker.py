"""High-FPS (100+ FPS) timing wheel (Perfect / Good / Poor) detector & solver for Blue Lock Farm."""

from __future__ import annotations

import math
import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional, Tuple

import cv2
import mss
import numpy as np

import input_win32 as inp


def wrap_deg(angle: float) -> float:
    """Wrap angle in degrees to [-180, 180)."""
    return (angle + 180.0) % 360.0 - 180.0


def circular_mean_deg(angles_deg: np.ndarray) -> float:
    """Compute circular mean of angles in degrees without ±180° discontinuity."""
    rad = np.radians(angles_deg)
    return float(np.degrees(np.arctan2(np.mean(np.sin(rad)), np.mean(np.cos(rad)))))


@dataclass
class WheelTarget:
    """Locked geometry and opaque masks of an active timing wheel inside its crop."""

    cx: float
    cy: float
    radius: float
    yellow_mask: np.ndarray        # bool mask (H, W) of opaque Good (yellow) zone
    yellow_arc_band: np.ndarray    # bool mask (H, W) full angular span of yellow arc (includes needle cutout)
    green_mask: np.ndarray         # bool mask (H, W) of opaque Perfect (neon green) zone
    yellow_px: int
    green_px: int
    green_center_deg: float
    green_half_width_deg: float
    yellow_center_deg: float
    yellow_half_width_deg: float
    angle_map: np.ndarray          # float32 (H, W) angle in degrees around (cx, cy)
    ring_band_mask: np.ndarray     # bool mask (H, W) covering the ring radius ± thickness


@dataclass
class WheelSolveResult:
    detected: bool = False
    clicked: bool = False
    grade: str = "NONE"            # Verified real grade: "PERFECT", "GOOD", "MISSED", "NONE"
    intended_grade: str = "NONE"   # What the solver aimed for at click time
    verified_by: str = ""          # e.g. "Oyun: Perfect!", "Oyun: Good!", "İğne konumu"
    overshoot_deg: Optional[float] = None  # >0 = landed LATE past green, <0 = landed EARLY before green
    recommended_lead_delta_ms: float = 0.0
    detail: str = ""
    frames_processed: int = 0
    elapsed_ms: float = 0.0


def get_wheel_capture_rect(rx: int, ry: int, rw: int, rh: int) -> Tuple[int, int, int, int]:
    """
    Compute the centered square capture box covering the timing wheel around screen center.
    Sized generously (~52% of height) so the full ring always fits regardless of resolution.
    """
    side = max(240, int(rh * 0.54))
    side = min(side, rw, rh)
    left = rx + (rw - side) // 2
    top = ry + (rh - side) // 2
    return int(left), int(top), int(side), int(side)


def _fit_circle_to_arc(xs: np.ndarray, ys: np.ndarray, default_cx: float, default_cy: float, h: int, w: int) -> Tuple[float, float, float]:
    """Estimate wheel center (cx, cy) and median radius using constrained least squares."""
    if len(xs) < 40:
        r = float(np.median(np.hypot(xs - default_cx, ys - default_cy))) if len(xs) else min(w, h) * 0.34
        return default_cx, default_cy, r

    # Subsample for sub-millisecond speed
    step = max(1, len(xs) // 250)
    sx = xs[::step].astype(np.float64)
    sy = ys[::step].astype(np.float64)

    # Kasa algebraic circle fit: x^2 + y^2 = 2*cx*x + 2*cy*y + (R^2 - cx^2 - cy^2)
    A = np.column_stack([2.0 * sx, 2.0 * sy, np.ones_like(sx)])
    b = sx * sx + sy * sy
    try:
        sol, _, _, _ = np.linalg.lstsq(A, b, rcond=None)
        cx, cy = float(sol[0]), float(sol[1])
        r2 = sol[2] + cx * cx + cy * cy
        r = math.sqrt(max(1.0, r2))
        # Sanity check: wheel is centered on screen; keep circle fit within +-6% of crop center
        if (
            abs(cx - default_cx) <= w * 0.06
            and abs(cy - default_cy) <= h * 0.06
            and min(w, h) * 0.20 <= r <= min(w, h) * 0.46
        ):
            return cx, cy, r
    except Exception:
        pass

    r = float(np.median(np.hypot(xs - default_cx, ys - default_cy)))
    return default_cx, default_cy, r


def detect_wheel_target(bgr: np.ndarray) -> Optional[WheelTarget]:
    """
    Detect whether the circular timing wheel is present in a centered crop.
    Returns locked WheelTarget with exact opaque yellow (Good) and neon-green (Perfect) masks.
    Runs in ~1.5-2.5 ms.
    """
    if bgr is None or bgr.size == 0:
        return None
    h, w = bgr.shape[:2]
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)

    # 1) Neon yellow Good arc — uniquely distinguishes the timing wheel from the green soccer field
    ymask_u8 = cv2.inRange(hsv, (20, 175, 195), (39, 255, 255))
    min_yellow = max(140, int(h * w * 0.0020))
    yellow_px_raw = int(np.count_nonzero(ymask_u8))
    if yellow_px_raw < min_yellow:
        return None

    # Filter out tiny scattered yellow sparks (e.g. player Flow State aura) by keeping larger arc blobs
    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(ymask_u8, connectivity=8)
    clean_y = np.zeros_like(ymask_u8)
    min_blob = max(45, int(h * w * 0.0006))
    for lbl in range(1, num_labels):
        if stats[lbl, cv2.CC_STAT_AREA] >= min_blob:
            clean_y[labels == lbl] = 255

    yellow_px = int(np.count_nonzero(clean_y))
    if yellow_px < min_yellow:
        return None

    y_ys, y_xs = np.where(clean_y > 0)
    cx, cy, radius = _fit_circle_to_arc(y_xs, y_ys, w / 2.0, h / 2.0, h, w)

    # Verify yellow pixels actually lie on a circular ring (reject flat/filled blobs)
    y_dists = np.hypot(y_xs - cx, y_ys - cy)
    r_spread = float(np.percentile(y_dists, 90) - np.percentile(y_dists, 10))
    if r_spread > max(48.0, radius * 0.42):
        return None

    # 2) Locate neon green Perfect box directly adjacent to the yellow arc
    # Grass has mean S~160, V~201; Perfect green box has S>=215, V>=210 AND touches dilated yellow arc
    gmask_raw = cv2.inRange(hsv, (48, 212, 205), (72, 255, 255))
    dil_k = max(9, int(radius * 0.14))
    if dil_k % 2 == 0:
        dil_k += 1
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (dil_k, dil_k))
    near_yellow = cv2.dilate(clean_y, kernel, iterations=1)

    # Precompute pixel polar grid for the crop
    yy_grid, xx_grid = np.mgrid[0:h, 0:w].astype(np.float32)
    dx = xx_grid - cx
    dy = yy_grid - cy
    rad_grid = np.hypot(dx, dy)
    angle_map = np.degrees(np.arctan2(dy, dx))

    ring_tol = max(14.0, radius * 0.22)
    ring_band = (rad_grid >= radius - ring_tol) & (rad_grid <= radius + ring_tol)

    # Keep only solid neon-green connected components inside the ring band that touch near_yellow
    g_ring = np.where((gmask_raw > 0) & ring_band, 255, 0).astype(np.uint8)
    # Erode/open 3x3 to strip 1-2px yellow/grass anti-aliasing fringes along the arc border
    g_ring = cv2.morphologyEx(g_ring, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    g_num, g_labels, g_stats, _ = cv2.connectedComponentsWithStats(g_ring, connectivity=8)
    best_g_lbl = -1
    best_g_area = 0
    for lbl in range(1, g_num):
        area = int(g_stats[lbl, cv2.CC_STAT_AREA])
        if area < max(35, int(h * w * 0.00035)):
            continue
        comp = g_labels == lbl
        if np.any(comp & (near_yellow > 0)):
            if area > best_g_area:
                best_g_area = area
                best_g_lbl = lbl

    if best_g_lbl < 0:
        # Rare edge case: needle was ALREADY covering green on frame 0!
        # Infer green zone as the gap/center of the yellow arc.
        y_angles = angle_map[clean_y > 0]
        y_center = circular_mean_deg(y_angles)
        y_rel = np.array([wrap_deg(a - y_center) for a in y_angles])
        y_hw = float(max(12.0, np.percentile(np.abs(y_rel), 97)))
        g_center = y_center
        g_hw = min(8.5, y_hw * 0.25)
        green_bool = ring_band & (np.abs(((angle_map - g_center + 180.0) % 360.0) - 180.0) <= g_hw)
        green_px = int(np.count_nonzero(green_bool))
    else:
        green_bool = g_labels == best_g_lbl
        green_px = best_g_area
        g_angles = angle_map[green_bool]
        g_center = circular_mean_deg(g_angles)
        g_rel = np.array([wrap_deg(a - g_center) for a in g_angles])
        g_hw = float(max(4.5, np.percentile(np.abs(g_rel), 95)))

        y_angles = angle_map[clean_y > 0]
        y_center = circular_mean_deg(y_angles)
        y_rel = np.array([wrap_deg(a - y_center) for a in y_angles])
        y_hw = float(max(15.0, np.percentile(np.abs(y_rel), 98)))

    y_rel_grid = np.abs(((angle_map - y_center + 180.0) % 360.0) - 180.0)
    # Tight radial band strictly inside the opaque yellow+green ring so white grass lines never leak in
    r_in = float(np.percentile(y_dists, 16))
    r_out = float(np.percentile(y_dists, 84))
    tight_ring = (rad_grid >= r_in) & (rad_grid <= r_out)
    yellow_arc_band = tight_ring & (y_rel_grid <= (y_hw + 5.0))

    return WheelTarget(
        cx=cx,
        cy=cy,
        radius=radius,
        yellow_mask=(clean_y > 0),
        yellow_arc_band=yellow_arc_band,
        green_mask=green_bool,
        yellow_px=yellow_px,
        green_px=max(1, green_px),
        green_center_deg=g_center,
        green_half_width_deg=g_hw,
        yellow_center_deg=y_center,
        yellow_half_width_deg=y_hw,
        angle_map=angle_map,
        ring_band_mask=ring_band,
    )


def measure_needle_on_frame(
    bgr: np.ndarray,
    target: WheelTarget,
    baseline_white_ring: Optional[np.ndarray] = None,
) -> Tuple[float, float, Optional[float], Optional[float], bool]:
    """
    Analyze a single wheel frame in <1ms.
    Returns:
        white_in_green_ratio: fraction of green_mask pixels currently white (needle directly on green)
        green_covered_ratio:  fraction of green_mask pixels no longer neon green (needle/outline on green)
        yellow_needle_deg:    exact angle of white needle overlapping the opaque yellow arc (or None)
        ring_needle_deg:      angle of moving white needle on gray ring (or None)
        wheel_still_present:  True if the wheel is still visible on screen
    """
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    s = hsv[:, :, 1]
    v = hsv[:, :, 2]
    h_ch = hsv[:, :, 0]

    # Check if wheel is still on screen (yellow or green pixels remain)
    cur_yellow = (h_ch >= 20) & (h_ch <= 39) & (s >= 165) & (v >= 185)
    cur_green = (h_ch >= 48) & (h_ch <= 72) & (s >= 205) & (v >= 195)
    rem_yellow = int(np.count_nonzero(cur_yellow & target.yellow_mask))
    rem_green = int(np.count_nonzero(cur_green & target.green_mask))
    if rem_yellow < max(30, int(target.yellow_px * 0.12)) and rem_green < max(15, int(target.green_px * 0.12)):
        return 0.0, 0.0, None, None, False

    # Pure white needle pixels
    white = (s < 52) & (v > 225)

    white_in_green = int(np.count_nonzero(white & target.green_mask))
    white_in_green_ratio = white_in_green / float(target.green_px)
    green_covered_ratio = 1.0 - (rem_green / float(target.green_px))

    # Needle overlapping opaque yellow arc (zero field-line interference, even if needle started on yellow!)
    white_on_yellow = (white & target.yellow_arc_band).astype(np.uint8)
    yellow_needle_deg: Optional[float] = None
    if int(np.count_nonzero(white_on_yellow)) >= 20:
        n_cc, cc_labels, cc_stats, _ = cv2.connectedComponentsWithStats(white_on_yellow, connectivity=8)
        best_lbl, best_area = -1, 0
        for lbl in range(1, n_cc):
            a = int(cc_stats[lbl, cv2.CC_STAT_AREA])
            if a > best_area:
                best_area = a
                best_lbl = lbl
        if best_lbl > 0 and best_area >= 20:
            yellow_needle_deg = circular_mean_deg(target.angle_map[cc_labels == best_lbl])

    # Needle moving on gray ring (compared to baseline white field lines)
    ring_needle_deg: Optional[float] = None
    if baseline_white_ring is not None:
        new_white = white & target.ring_band_mask & (~baseline_white_ring)
        if int(np.count_nonzero(new_white)) >= 25:
            ring_needle_deg = circular_mean_deg(target.angle_map[new_white])

    return white_in_green_ratio, green_covered_ratio, yellow_needle_deg, ring_needle_deg, True


def _read_game_wheel_verdict(
    ocr: object,
    sct: mss.mss,
    rx: int,
    ry: int,
    rw: int,
    rh: int,
) -> Optional[Tuple[str, str]]:
    """Read the actual game feedback popup ('Perfect!', 'Good!', 'Poor!', 'Missed!') via Fast Windows OCR."""
    mon = {
        "left": int(rx + rw * 0.22),
        "top": int(ry + rh * 0.12),
        "width": max(180, int(rw * 0.56)),
        "height": max(140, int(rh * 0.56)),
    }
    try:
        raw = np.asarray(sct.grab(mon), dtype=np.uint8)
        bgr = cv2.cvtColor(raw, cv2.COLOR_BGRA2BGR)
        boxes = ocr.recognize(bgr)  # type: ignore[attr-defined]
    except Exception:
        return None

    for b in boxes:
        txt = (b.text or "").strip().lower()
        if not txt:
            continue
        if "perfect" in txt or "perfec" in txt:
            return "PERFECT", f"Oyun: {b.text.strip()}"
        if "good" in txt or "great" in txt or "nice" in txt:
            return "GOOD", f"Oyun: {b.text.strip()}"
        if "poor" in txt or "miss" in txt or "bad" in txt:
            return "MISSED", f"Oyun: {b.text.strip()}"
    return None


def _verify_post_click_outcome(
    res: WheelSolveResult,
    target: WheelTarget,
    omega_ema: Optional[float],
    sct: mss.mss,
    wheel_mon: dict,
    rx: int,
    ry: int,
    rw: int,
    rh: int,
    ocr: Optional[object],
    stop_event: Optional[threading.Event],
) -> None:
    """
    After clicking the wheel, verify what ACTUALLY happened in the real game:
      1) Sample the frozen needle angle (~40-90ms after click) to measure exact overshoot/undershoot.
      2) Read the game's actual 'Perfect!' / 'Good!' / 'Poor!' / 'Missed!' popup via OCR.
      3) Set res.grade strictly to the TRUE outcome and compute an auto-calibration lead_ms adjustment.
    """
    res.intended_grade = res.grade
    if ocr is None:
        # Headless simulation mode: skip real post-click wait
        return

    # 1) Measure where the needle actually stopped / passed right after click (~35ms, ~65ms, ~95ms)
    frozen_samples: list[float] = []
    frozen_in_green = False
    frozen_on_yellow = False

    for delay in (0.035, 0.030, 0.030):
        if stop_event and stop_event.is_set():
            return
        time.sleep(delay)
        try:
            raw = np.asarray(sct.grab(wheel_mon), dtype=np.uint8)
            bgr = cv2.cvtColor(raw, cv2.COLOR_BGRA2BGR)
            w_in_g, _g_cov, y_deg, _r_deg, alive = measure_needle_on_frame(bgr, target, None)
            if not alive:
                break
            if w_in_g >= 0.22:
                frozen_in_green = True
            if y_deg is not None:
                frozen_samples.append(y_deg)
                frozen_on_yellow = True
        except Exception:
            break

    if frozen_samples:
        # Use median/last frozen sample to measure true angular offset from green center
        land_deg = frozen_samples[-1]
        signed_from_green = wrap_deg(land_deg - target.green_center_deg)
        if omega_ema is not None and abs(omega_ema) >= 30.0:
            dir_sign = 1.0 if omega_ema > 0 else -1.0
            # Positive overshoot = landed LATE (past green); negative = landed EARLY (before green)
            res.overshoot_deg = signed_from_green * dir_sign
        else:
            res.overshoot_deg = abs(signed_from_green)

    # 2) Read the game's TRUE verdict text ('Perfect!' / 'Good!' / 'Poor!' / 'Missed!')
    ocr_verdict: Optional[Tuple[str, str]] = None
    for idx in range(4):
        if stop_event and stop_event.is_set():
            return
        if idx > 0:
            time.sleep(0.065)
        ocr_verdict = _read_game_wheel_verdict(ocr, sct, rx, ry, rw, rh)
        if ocr_verdict is not None:
            break

    if ocr_verdict is not None:
        res.grade, res.verified_by = ocr_verdict
    elif frozen_samples:
        abs_err = abs(wrap_deg(frozen_samples[-1] - target.green_center_deg))
        if frozen_in_green or abs_err <= target.green_half_width_deg * 1.05:
            res.grade = "PERFECT"
            res.verified_by = f"İğne yeşil ({abs_err:.1f}°)"
        elif frozen_on_yellow and abs_err <= target.yellow_half_width_deg + 4.0:
            res.grade = "GOOD"
            res.verified_by = f"İğne sarı ({abs_err:.1f}°)"
        else:
            res.grade = "MISSED"
            res.verified_by = f"İğne dışarıda ({abs_err:.1f}°)"

    # 3) Auto-calibrate lead_ms when we aimed for PERFECT so the bot self-tunes to exact monitor/Roblox lag!
    if res.intended_grade == "PERFECT":
        eff_omega = abs(omega_ema) if (omega_ema is not None and abs(omega_ema) >= 60.0) else 260.0
        if res.overshoot_deg is not None and (
            res.grade != "PERFECT" or abs(res.overshoot_deg) > target.green_half_width_deg * 0.55
        ):
            # Positive overshoot -> clicked LATE -> INCREASE lead_ms
            raw_delta_ms = (res.overshoot_deg / eff_omega) * 1000.0 * 0.65
            res.recommended_lead_delta_ms = max(-14.0, min(14.0, raw_delta_ms))
        elif res.grade != "PERFECT":
            # Game explicitly scored Good/Missed without frozen needle readout -> gently nudge earlier (+5ms)
            res.recommended_lead_delta_ms = 5.0


def solve_timing_wheel(
    rx: int,
    ry: int,
    rw: int,
    rh: int,
    lead_ms: float = 52.0,
    settle_ms: float = 160.0,
    appear_timeout_sec: float = 1.8,
    active_timeout_sec: float = 3.5,
    stop_event: Optional[threading.Event] = None,
    click_fn: Callable[[], None] = inp.fast_left_click,
    ocr: Optional[object] = None,
) -> WheelSolveResult:
    """
    Watch the center of the Roblox window right after an option is selected.
    Waits patiently until the wheel has fully settled AND the white bar physically enters
    the opaque yellow/green arc (preventing premature 'Poor' clicks on the gray ring),
    then predicts dead-center entry into the neon green 'Perfect' zone, and verifies the
    actual game verdict ('Perfect!' / 'Good!' / 'Poor!') after clicking.
    """
    res = WheelSolveResult()
    left, top, width, height = get_wheel_capture_rect(rx, ry, rw, rh)
    monitor = {"left": left, "top": top, "width": width, "height": height}
    t_start = time.perf_counter()

    with mss.mss() as sct:
        # Phase 1: Wait for wheel to appear cleanly (require 2 consecutive detections to reject flash/spark)
        target: Optional[WheelTarget] = None
        wait_deadline = time.perf_counter() + appear_timeout_sec
        seen_streak = 0

        while time.perf_counter() < wait_deadline:
            if stop_event and stop_event.is_set():
                return res
            raw = np.asarray(sct.grab(monitor), dtype=np.uint8)
            bgr = cv2.cvtColor(raw, cv2.COLOR_BGRA2BGR)
            res.frames_processed += 1

            probe = detect_wheel_target(bgr)
            if probe is not None:
                seen_streak += 1
                target = probe
                if seen_streak >= 2:
                    res.detected = True
                    break
            else:
                seen_streak = 0
            time.sleep(0.012)

        if target is None or not res.detected:
            res.elapsed_ms = (time.perf_counter() - t_start) * 1000.0
            return res

        # Phase 1b: Short settle pause so the wheel finishes fading/scaling in before re-locking masks
        settle_until = time.perf_counter() + (max(0.0, float(settle_ms)) / 1000.0)
        while time.perf_counter() < settle_until:
            if stop_event and stop_event.is_set():
                return res
            time.sleep(0.015)

        raw_settled = np.asarray(sct.grab(monitor), dtype=np.uint8)
        bgr_settled = cv2.cvtColor(raw_settled, cv2.COLOR_BGRA2BGR)
        relocked = detect_wheel_target(bgr_settled)
        if relocked is not None:
            target = relocked

        # Phase 2: Patient, ultra-fast tracking loop (~100-150 FPS)
        # IMPORTANT: NEVER trigger a click based on gray-ring noise! Only arm & click once the
        # white needle is physically confirmed inside the opaque yellow/green arc.
        active_deadline = time.perf_counter() + active_timeout_sec
        lead_sec = max(0.0, float(lead_ms)) / 1000.0

        prev_y_theta: Optional[float] = None
        prev_y_t: Optional[float] = None
        omega_ema: Optional[float] = None  # degrees/sec measured strictly inside opaque yellow/green arc
        yellow_hits = 0
        green_hits = 0
        min_abs_dist_to_green = 999.0
        approached_green_on_yellow = False
        lost_frames = 0

        while time.perf_counter() < active_deadline:
            if stop_event and stop_event.is_set():
                return res

            t_now = time.perf_counter()
            raw = np.asarray(sct.grab(monitor), dtype=np.uint8)
            bgr = cv2.cvtColor(raw, cv2.COLOR_BGRA2BGR)
            res.frames_processed += 1

            w_in_g, g_cov, y_deg, _r_deg, alive = measure_needle_on_frame(bgr, target, None)
            if not alive:
                lost_frames += 1
                if lost_frames >= 4:
                    res.grade = "MISSED"
                    res.detail = "Çember kayboldu"
                    res.elapsed_ms = (time.perf_counter() - t_start) * 1000.0
                    return res
                continue
            lost_frames = 0

            # 1) Direct white bar core inside neon green (ONLY for very slow needles or no speed yet —
            #    at fast speeds >110°/s, waiting until white is ALREADY inside green guarantees a LATE Yellow hit!)
            if w_in_g >= 0.28 and (omega_ema is None or abs(omega_ema) < 110.0):
                green_hits += 1
                if green_hits >= 2 or w_in_g >= 0.44:
                    click_fn()
                    res.clicked = True
                    res.grade = "PERFECT"
                    res.detail = f"Doğrudan yeşil merkez (beyaz={w_in_g:.0%})"
                    res.elapsed_ms = (time.perf_counter() - t_start) * 1000.0
                    _verify_post_click_outcome(res, target, omega_ema, sct, monitor, rx, ry, rw, rh, ocr, stop_event)
                    return res
            else:
                green_hits = 0

            # 2) Track needle strictly inside the OPAQUE yellow+green arc (zero gray-ring/grass false positives!)
            if y_deg is None:
                continue

            yellow_hits += 1
            dist_to_green = wrap_deg(target.green_center_deg - y_deg)
            abs_dist = abs(dist_to_green)

            if prev_y_theta is not None and prev_y_t is not None:
                dt = t_now - prev_y_t
                if 0.002 <= dt <= 0.10:
                    dtheta = wrap_deg(y_deg - prev_y_theta)
                    # Reject jitter (< 0.45 deg) and impossible jumps (> 28 deg)
                    if 0.45 <= abs(dtheta) <= 28.0:
                        inst_omega = dtheta / dt
                        if omega_ema is None:
                            omega_ema = inst_omega
                        elif (inst_omega * omega_ema) > 0:
                            # Consistent direction -> smooth EMA
                            omega_ema = 0.55 * inst_omega + 0.45 * omega_ema
                        else:
                            # Direction flip (bounce/glitch) -> reset slowly
                            omega_ema = inst_omega

            prev_y_theta = y_deg
            prev_y_t = t_now

            # Require at least 2 confirmed needle sightings on the opaque yellow arc + smooth angular speed
            if yellow_hits >= 2 and omega_ema is not None and 35.0 <= abs(omega_ema) <= 650.0:
                pred_theta = wrap_deg(y_deg + omega_ema * lead_sec)
                pred_dist = abs(wrap_deg(target.green_center_deg - pred_theta))
                moving_toward = (dist_to_green * omega_ema) > 0

                # Fire when predicted landing lands squarely inside the inner 45% of green Perfect zone
                if pred_dist <= target.green_half_width_deg * 0.45:
                    click_fn()
                    res.clicked = True
                    res.grade = "PERFECT"
                    res.detail = f"Öngörülü yeşil vuruş (ω={omega_ema:+.0f}°/s, sapma={pred_dist:.1f}°)"
                    res.elapsed_ms = (time.perf_counter() - t_start) * 1000.0
                    _verify_post_click_outcome(res, target, omega_ema, sct, monitor, rx, ry, rw, rh, ocr, stop_event)
                    return res

                # Fast-needle guard: if next frame (~8ms) would overshoot center while currently inside inner 80%
                next_theta = wrap_deg(pred_theta + omega_ema * 0.008)
                next_dist = abs(wrap_deg(target.green_center_deg - next_theta))
                if moving_toward and pred_dist <= target.green_half_width_deg * 0.80 and next_dist > pred_dist:
                    click_fn()
                    res.clicked = True
                    res.grade = "PERFECT"
                    res.detail = f"Hızlı geçiş yeşil vuruş (ω={omega_ema:+.0f}°/s, sapma={pred_dist:.1f}°)"
                    res.elapsed_ms = (time.perf_counter() - t_start) * 1000.0
                    _verify_post_click_outcome(res, target, omega_ema, sct, monitor, rx, ry, rw, rh, ocr, stop_event)
                    return res

            # 3) Yellow safety fallback (Good): ONLY after 3+ yellow frames and needle visibly passed green
            if abs_dist < min_abs_dist_to_green:
                min_abs_dist_to_green = abs_dist
                if abs_dist <= target.green_half_width_deg + 8.0:
                    approached_green_on_yellow = True
            elif (
                yellow_hits >= 3
                and approached_green_on_yellow
                and omega_ema is not None
                and (dist_to_green * omega_ema) < 0
                and abs_dist > target.green_half_width_deg + 3.5
            ):
                click_fn()
                res.clicked = True
                res.grade = "GOOD"
                res.detail = f"Sarı güvenlik vuruşu (yeşil geçti, uzaklık={abs_dist:.1f}°)"
                res.elapsed_ms = (time.perf_counter() - t_start) * 1000.0
                _verify_post_click_outcome(res, target, omega_ema, sct, monitor, rx, ry, rw, rh, ocr, stop_event)
                return res

        res.grade = "MISSED"
        res.detail = "Zaman aşımı"
        res.elapsed_ms = (time.perf_counter() - t_start) * 1000.0
        return res
