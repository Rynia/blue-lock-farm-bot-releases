"""Fast Windows OCR + OpenCV computer vision detectors for Blue Lock Farm."""

from __future__ import annotations

import asyncio
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import cv2
import mss
import numpy as np
from winrt.windows.globalization import Language
from winrt.windows.graphics.imaging import (
    BitmapAlphaMode,
    BitmapPixelFormat,
    SoftwareBitmap,
)
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.storage.streams import DataWriter


@dataclass
class TextBox:
    text: str
    x1: int
    y1: int
    x2: int
    y2: int

    @property
    def cx(self) -> int:
        return (self.x1 + self.x2) // 2

    @property
    def cy(self) -> int:
        return (self.y1 + self.y2) // 2

    @property
    def width(self) -> int:
        return max(1, self.x2 - self.x1)

    @property
    def height(self) -> int:
        return max(1, self.y2 - self.y1)


@dataclass
class MenuInspection:
    menu_open: bool = False
    equip_best: Optional[TextBox] = None
    start_btn: Optional[TextBox] = None
    close_x: Optional[Tuple[int, int]] = None
    start_enabled: bool = False
    start_hsv: Optional[Tuple[float, float, float]] = None
    has_weak_warning: bool = False
    warning_text: str = ""
    raw_lines: List[TextBox] = field(default_factory=list)


@dataclass
class MatchScan:
    shoot_for_goal: Optional[TextBox] = None
    keep_ball: Optional[TextBox] = None
    pass_player_a: Optional[TextBox] = None
    other_passes: List[TextBox] = field(default_factory=list)
    forfeit_visible: bool = False
    match_ended: bool = False
    end_reason: str = ""
    won: bool = False
    raw_lines: List[TextBox] = field(default_factory=list)

    def best_action(self) -> Optional[Tuple[str, TextBox]]:
        """Return highest-priority action according to user rules:
        1. Shoot for goal
        2. Keep ball
        3. Pass to Player A
        """
        if self.shoot_for_goal is not None:
            return ("Shoot for goal", self.shoot_for_goal)
        if self.keep_ball is not None:
            return ("Keep ball", self.keep_ball)
        if self.pass_player_a is not None:
            return ("Pass to Player A", self.pass_player_a)
        return None


def _normalize_text(text: str) -> str:
    """Lowercase and normalize accented (FR/ES/PT/DE/TR) & OCR-confusable characters."""
    t = (text or "").lower().replace("ß", "ss")
    # Decompose Unicode accents (É -> e, ç -> c, ü -> u, ñ -> n, ã -> a, etc.)
    t = "".join(ch for ch in unicodedata.normalize("NFKD", t) if not unicodedata.combining(ch))
    replacements = {
        "ı": "i",
        "@": "a",
        "0": "o",
        "1": "l",
    }
    for src, dst in replacements.items():
        t = t.replace(src, dst)
    t = re.sub(r"[^a-z\s]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


class FastWindowsOCR:
    """Persistent Windows.Media.Ocr wrapper (~15-60ms per call)."""

    def __init__(self) -> None:
        self._loop = asyncio.new_event_loop()
        self._engine = (
            OcrEngine.try_create_from_language(Language("en-US"))
            or OcrEngine.try_create_from_user_profile_languages()
        )
        if self._engine is None:
            raise RuntimeError(
                "Windows OCR motoru başlatılamadı. Windows dil paketlerinin yüklü olduğundan emin olun."
            )

    @property
    def language_tag(self) -> str:
        return str(self._engine.recognizer_language.language_tag)

    async def _recognize_async(self, bgr: np.ndarray) -> list[TextBox]:
        if bgr is None or bgr.size == 0:
            return []
        bgra = cv2.cvtColor(bgr, cv2.COLOR_BGR2BGRA)
        h, w = bgra.shape[:2]
        writer = DataWriter()
        writer.write_bytes(bgra.tobytes())
        buf = writer.detach_buffer()
        sb = SoftwareBitmap.create_copy_from_buffer(
            buf,
            BitmapPixelFormat.BGRA8,
            w,
            h,
            BitmapAlphaMode.PREMULTIPLIED,
        )
        result = await self._engine.recognize_async(sb)
        boxes: list[TextBox] = []
        for line in result.lines:
            if not line.words:
                continue
            xs = [wd.bounding_rect.x for wd in line.words]
            ys = [wd.bounding_rect.y for wd in line.words]
            x2s = [wd.bounding_rect.x + wd.bounding_rect.width for wd in line.words]
            y2s = [wd.bounding_rect.y + wd.bounding_rect.height for wd in line.words]
            boxes.append(
                TextBox(
                    text=line.text,
                    x1=int(min(xs)),
                    y1=int(min(ys)),
                    x2=int(max(x2s)),
                    y2=int(max(y2s)),
                )
            )
        return boxes

    def recognize(
        self, bgr: np.ndarray, offset_x: int = 0, offset_y: int = 0
    ) -> list[TextBox]:
        boxes = self._loop.run_until_complete(self._recognize_async(bgr))
        if offset_x or offset_y:
            return [
                TextBox(
                    text=b.text,
                    x1=b.x1 + offset_x,
                    y1=b.y1 + offset_y,
                    x2=b.x2 + offset_x,
                    y2=b.y2 + offset_y,
                )
                for b in boxes
            ]
        return boxes

    def close(self) -> None:
        try:
            self._loop.close()
        except Exception:
            pass


def capture_region(left: int, top: int, width: int, height: int) -> np.ndarray:
    """Capture a screen region as a BGR numpy array."""
    with mss.mss() as sct:
        shot = sct.grab({"left": int(left), "top": int(top), "width": int(width), "height": int(height)})
        frame = np.asarray(shot, dtype=np.uint8)
        return cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)


def isolate_outlined_text(bgr: np.ndarray, include_colored_letters: bool = True) -> np.ndarray:
    """
    Isolate Roblox outlined bold UI text (white letters + optional bright blue/orange/red A/B/C/D)
    from the green grass background and render crisp black text on white background for fast OCR.
    """
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    h, s, v = cv2.split(hsv)
    white = (s < 65) & (v > 185)
    if include_colored_letters:
        non_green_bright = ((h < 30) | (h > 92)) & (s > 90) & (v > 155)
        mask = (white | non_green_bright).astype(np.uint8) * 255
    else:
        mask = white.astype(np.uint8) * 255

    clean = np.full_like(bgr, 255)
    clean[mask > 0] = (0, 0, 0)
    return clean


def isolate_red_text(bgr: np.ndarray) -> np.ndarray:
    """Isolate bright red warning text on white background."""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    m1 = cv2.inRange(hsv, (0, 110, 120), (12, 255, 255))
    m2 = cv2.inRange(hsv, (168, 110, 120), (180, 255, 255))
    mask = cv2.bitwise_or(m1, m2)
    clean = np.full_like(bgr, 255)
    clean[mask > 0] = (0, 0, 0)
    return clean


def _find_close_x_button(
    bgr: np.ndarray,
    opposing_box: Optional[TextBox],
    rewards_box: Optional[TextBox],
    start_box: Optional[TextBox],
    origin_x: int,
    origin_y: int,
) -> Optional[Tuple[int, int]]:
    """Locate the red square X button at the top-right corner of the Tournament menu."""
    h, w = bgr.shape[:2]
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    m1 = cv2.inRange(hsv, (0, 135, 145), (10, 255, 255))
    m2 = cv2.inRange(hsv, (170, 135, 145), (180, 255, 255))
    red_mask = cv2.bitwise_or(m1, m2)

    contours, _ = cv2.findContours(red_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    candidates: List[Tuple[int, int, int, int, float]] = []

    min_side = max(16, int(min(w, h) * 0.025))
    max_side = max(75, int(min(w, h) * 0.14))

    for c in contours:
        bx, by, bw, bh = cv2.boundingRect(c)
        if not (min_side <= bw <= max_side and min_side <= bh <= max_side):
            continue
        aspect = bw / float(bh)
        if not (0.72 <= aspect <= 1.38):
            continue
        area_ratio = cv2.contourArea(c) / float(bw * bh)
        if area_ratio < 0.45:
            continue

        cx_local = bx + bw // 2
        cy_local = by + bh // 2

        # Must be in upper half of the frame
        if cy_local > int(h * 0.45):
            continue

        # Geometric anchor scoring using OCR landmarks when available
        score = 0.0
        if opposing_box is not None:
            opp_x2 = opposing_box.x2 - origin_x
            opp_y2 = opposing_box.y2 - origin_y
            # X button is to the right of "Opposing Team" and near/above its top edge
            if cx_local < opp_x2 - 10:
                continue
            if cy_local > opp_y2 + 30:
                continue
            score += 50.0 - abs(cy_local - (opposing_box.y1 - origin_y)) * 0.3

        if rewards_box is not None:
            rew_x1 = rewards_box.x1 - origin_x
            # X button sits directly to the left of "Rewards"
            if cx_local > rew_x1 + 15:
                continue
            score += 50.0 - abs(cx_local - rew_x1) * 0.15

        if start_box is not None:
            st_x2 = start_box.x2 - origin_x
            if cx_local < st_x2:
                continue

        # Prefer higher (smaller y) and closer to square
        score += (1.0 - abs(1.0 - aspect)) * 20.0 - cy_local * 0.05
        candidates.append((cx_local, cy_local, bw, bh, score))

    if not candidates:
        return None
    candidates.sort(key=lambda item: item[4], reverse=True)
    best_cx, best_cy, _, _, _ = candidates[0]
    return (best_cx + origin_x, best_cy + origin_y)


def _find_tournament_action_buttons_by_color(
    bgr: np.ndarray,
    origin_x: int = 0,
    origin_y: int = 0,
) -> Tuple[Optional[TextBox], Optional[TextBox]]:
    """
    Language-independent fallback for the Tournament modal's bottom button pair:
      - Left:  wide green pill button ('Equip Best' / 'Équiper le mieux' / etc.)
      - Right: wide gold/yellow/olive pill button ('Start' / 'Commencer' / etc.)
    Only returns a pair when BOTH wide pills sit on the same horizontal row in the
    lower-center region of the screen (prevents false positives on green grass!).
    """
    h, w = bgr.shape[:2]
    if w < 320 or h < 240:
        return (None, None)

    y1 = int(h * 0.62)
    y2 = int(h * 0.94)
    x1 = int(w * 0.12)
    x2 = int(w * 0.88)
    roi = bgr[y1:y2, x1:x2]
    if roi.size == 0:
        return (None, None)

    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    min_bw = max(90, int(w * 0.13))
    max_bw = int(w * 0.36)
    min_bh = max(24, int(h * 0.038))
    max_bh = int(h * 0.12)

    def _find_pills(mask: np.ndarray) -> List[Tuple[int, int, int, int]]:
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (7, 5))
        closed = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
        cnts, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        pills: List[Tuple[int, int, int, int]] = []
        for c in cnts:
            bx, by, bw, bh = cv2.boundingRect(c)
            if not (min_bw <= bw <= max_bw and min_bh <= bh <= max_bh):
                continue
            aspect = bw / max(1, bh)
            if aspect < 2.2 or aspect > 7.5:
                continue
            area = cv2.contourArea(c)
            if area / max(1, bw * bh) < 0.55:
                continue
            pills.append((bx, by, bw, bh))
        return pills

    # Green 'Equip Best' pill (dark-to-medium emerald green)
    green_mask = cv2.inRange(hsv, (48, 45, 45), (92, 255, 220))
    # Gold/yellow/olive 'Start' pill (covers both bright active gold and dim disabled olive)
    gold_mask = cv2.inRange(hsv, (12, 75, 65), (38, 255, 255))

    green_pills = _find_pills(green_mask)
    gold_pills = _find_pills(gold_mask)
    if not green_pills or not gold_pills:
        return (None, None)

    best_pair: Optional[Tuple[Tuple[int, int, int, int], Tuple[int, int, int, int]]] = None
    best_score = -1.0
    for gx, gy, gw, gh in green_pills:
        g_cy = gy + gh / 2.0
        for sx, sy, sw, sh in gold_pills:
            s_cy = sy + sh / 2.0
            # Must be on the same horizontal row, similar height, and Start to the right of Equip Best
            if abs(g_cy - s_cy) > max(18, int(min(gh, sh) * 0.45)):
                continue
            if abs(gh - sh) > max(14, int(max(gh, sh) * 0.35)):
                continue
            gap = sx - (gx + gw)
            if gap < 4 or gap > int(w * 0.12):
                continue
            # Pair should be roughly horizontally centered in the screen
            pair_mid = (x1 + gx + x1 + sx + sw) / 2.0
            if abs(pair_mid - w * 0.5) > w * 0.16:
                continue
            score = (gw * gh) + (sw * sh)
            if score > best_score:
                best_score = score
                best_pair = ((gx, gy, gw, gh), (sx, sy, sw, sh))

    if best_pair is None:
        return (None, None)

    (gx, gy, gw, gh), (sx, sy, sw, sh) = best_pair
    eq_box = TextBox(
        text="Equip Best",
        x1=origin_x + x1 + gx,
        y1=origin_y + y1 + gy,
        x2=origin_x + x1 + gx + gw,
        y2=origin_y + y1 + gy + gh,
    )
    st_box = TextBox(
        text="Start",
        x1=origin_x + x1 + sx,
        y1=origin_y + y1 + sy,
        x2=origin_x + x1 + sx + sw,
        y2=origin_y + y1 + sy + sh,
    )
    return (eq_box, st_box)


def inspect_tournament_menu(
    ocr: FastWindowsOCR,
    bgr: np.ndarray,
    origin_x: int = 0,
    origin_y: int = 0,
) -> MenuInspection:
    """Inspect a full Roblox frame to determine Tournament menu state and button coordinates (multi-language)."""
    info = MenuInspection()
    h, w = bgr.shape[:2]
    lines = ocr.recognize(bgr, offset_x=origin_x, offset_y=origin_y)
    info.raw_lines = lines

    your_team: Optional[TextBox] = None
    opposing_team: Optional[TextBox] = None
    rewards_box: Optional[TextBox] = None

    _START_WORDS = (
        "start", "commencer", "demarrer", "lancer", "iniciar", "comenzar",
        "empezar", "starten", "basla", "baslat", "jouer", "jugar", "jogar",
    )

    for box in lines:
        norm = _normalize_text(box.text)
        if not norm:
            continue
        # Multi-language 'Equip Best' (EN/FR/ES/PT/DE/TR)
        if (
            ("equip" in norm and any(k in norm for k in ("best", "mieux", "meilleur", "mejor", "melhor", "eq")))
            or ("equiper" in norm and len(norm) <= 22)
            or ("beste" in norm and "ausrust" in norm)
            or ("en iyi" in norm and ("kusan" in norm or "takim" in norm or "ekip" in norm))
            or ("mejor" in norm and "equipo" in norm)
            or ("melhor" in norm and ("equipe" in norm or "time" in norm))
        ):
            if info.equip_best is None or box.cy > info.equip_best.cy:
                info.equip_best = box
        # Multi-language 'Start' (EN/FR/ES/PT/DE/TR) in lower half of the modal
        elif any(norm == sw or (sw in norm and len(norm) <= len(sw) + 3) for sw in _START_WORDS):
            if box.cy - origin_y >= int(h * 0.55):
                if info.start_btn is None or box.cy > info.start_btn.cy:
                    info.start_btn = box
        elif any(k in norm for k in ("your team", "votre equipe", "ton equipe", "tu equipo", "sua equipe", "seu time", "dein team", "takimin")):
            your_team = box
        elif any(k in norm for k in ("opposing", "equipe adverse", "adversaire", "equipo rival", "equipo contrario", "equipe adversaria", "gegner", "rakip")):
            opposing_team = box
        elif any(k in norm for k in ("reward", "recompense", "recompensa", "belohnung", "odul")):
            rewards_box = box

    # Language-independent color+geometry fallback for Equip Best (green) & Start (gold) button pair
    if info.equip_best is None or info.start_btn is None:
        col_eq, col_st = _find_tournament_action_buttons_by_color(bgr, origin_x=origin_x, origin_y=origin_y)
        if info.equip_best is None and col_eq is not None:
            info.equip_best = col_eq
        if info.start_btn is None and col_st is not None:
            info.start_btn = col_st

    info.menu_open = bool(
        (info.equip_best is not None and info.start_btn is not None)
        or (your_team is not None and opposing_team is not None)
    )
    if not info.menu_open:
        return info

    # 1) Check Start button color (enabled = bright gold/yellow V>=168, S>=130; disabled = dim olive/brown V~115)
    #    Keep sample patch strictly INSIDE the button (handles both short 'Start' and long 'Commencer'/'Iniciar'!)
    if info.start_btn is not None:
        lx = info.start_btn.cx - origin_x
        ly = info.start_btn.cy - origin_y
        pad_x = min(65, max(28, int(info.start_btn.width * 0.45)))
        pad_y = min(16, max(8, int(info.start_btn.height * 0.55)))
        patch = bgr[
            max(0, ly - pad_y) : min(h, ly + pad_y),
            max(0, lx - pad_x) : min(w, lx + pad_x),
        ]
        if patch.size > 0:
            phsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)
            # Measure ONLY the yellow/gold/olive button background pixels (immune to long text like 'Commencer'!)
            gold_mask = (
                (phsv[:, :, 0] >= 12)
                & (phsv[:, :, 0] <= 42)
                & (phsv[:, :, 1] >= 80)
                & (phsv[:, :, 2] >= 55)
            )
            gold_px = phsv[gold_mask]
            if gold_px.size >= 30:
                mean_h = float(np.median(gold_px[:, 0]))
                p75_s = float(np.percentile(gold_px[:, 1], 75))
                p75_v = float(np.percentile(gold_px[:, 2], 75))
                info.start_hsv = (mean_h, p75_s, p75_v)
                info.start_enabled = (12.0 <= mean_h <= 38.0) and (p75_s >= 135.0) and (p75_v >= 165.0)

    # 2) Check red warning text below the menu buttons
    warn_top = int(h * 0.72)
    if info.start_btn is not None:
        warn_top = min(h - 20, max(0, (info.start_btn.y2 - origin_y) + 8))
    elif info.equip_best is not None:
        warn_top = min(h - 20, max(0, (info.equip_best.y2 - origin_y) + 8))

    warn_strip = bgr[warn_top:h, :]
    if warn_strip.size > 0:
        clean_red = isolate_red_text(warn_strip)
        red_lines = ocr.recognize(clean_red, offset_x=origin_x, offset_y=origin_y + warn_top)
        joined_red = " ".join(b.text for b in red_lines).strip()
        norm_red = _normalize_text(joined_red)
        warning_keywords = ("weak", "lose", "likely", "your team", "much", "opposing", "taam", "likdy")
        if any(kw in norm_red for kw in warning_keywords):
            info.has_weak_warning = True
            info.warning_text = joined_red
        else:
            # Backup check: count red pixels spanning a wide horizontal band below the panel
            hsv_strip = cv2.cvtColor(warn_strip, cv2.COLOR_BGR2HSV)
            rm1 = cv2.inRange(hsv_strip, (0, 120, 130), (10, 255, 255))
            rm2 = cv2.inRange(hsv_strip, (170, 120, 130), (180, 255, 255))
            rmask = cv2.bitwise_or(rm1, rm2)
            col_hits = np.count_nonzero(rmask.sum(axis=0) > 0)
            if col_hits > int(w * 0.28) and int(np.count_nonzero(rmask)) > 900:
                info.has_weak_warning = True
                info.warning_text = joined_red or "(Kırmızı uyarı yazısı algılandı)"

    # 3) Locate red X close button
    info.close_x = _find_close_x_button(
        bgr,
        opposing_box=opposing_team,
        rewards_box=rewards_box,
        start_box=info.start_btn,
        origin_x=origin_x,
        origin_y=origin_y,
    )

    return info


def _has_blue_letter_a(bgr: np.ndarray, line_box: TextBox, origin_x: int, origin_y: int) -> bool:
    """
    Check if there is a bright blue 'A' badge at the right end of a 'Pass to Player ...' line.
    (Player A is bright blue, Player B is orange, etc.)
    """
    h, w = bgr.shape[:2]
    lx1 = max(0, (line_box.x2 - origin_x) - int(line_box.height * 1.4))
    lx2 = min(w, (line_box.x2 - origin_x) + int(line_box.height * 1.8))
    ly1 = max(0, (line_box.y1 - origin_y) - 6)
    ly2 = min(h, (line_box.y2 - origin_y) + 6)
    if lx2 <= lx1 or ly2 <= ly1:
        return False
    patch = bgr[ly1:ly2, lx1:lx2]
    hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)
    # Bright Roblox sky-blue A: H in [92..120], S >= 110, V >= 140
    blue_mask = cv2.inRange(hsv, (92, 110, 140), (120, 255, 255))
    blue_px = int(np.count_nonzero(blue_mask))
    return blue_px >= max(25, int(line_box.height * 1.2))


def classify_match_lines(
    lines: List[TextBox],
    bgr: np.ndarray,
    origin_x: int,
    origin_y: int,
) -> MatchScan:
    """Classify OCR lines into Shoot for goal, Keep ball, Pass to Player A, Forfeit, or Match Over."""
    scan = MatchScan(raw_lines=lines)
    for box in lines:
        norm = _normalize_text(box.text)
        if not norm:
            continue

        # End of match signals (multi-language: EN/FR/ES/PT/DE/TR)
        if any(
            kw in norm
            for kw in (
                "match over", "match ouer", "match ever",
                "fin du match", "match termine", "fin del partido", "partido terminado",
                "fim de jogo", "fim da partida", "spielende", "mac bitti",
                "you win", "vous avez gagne", "victoire", "ganaste", "victoria",
                "voce venceu", "vitoria", "gewonnen", "kazandin",
                "you lose", "vous avez perdu", "defaite", "perdiste", "derrota",
                "voce perdeu", "verloren", "kaybettin",
                "goal lead", "final score", "final sure", "score final",
                "marcador final", "placar final",
                "completed", "termine", "completado", "concluido", "abgeschlossen", "tamamlandi",
            )
        ):
            scan.match_ended = True
            scan.end_reason = box.text
            if any(w in norm for w in ("you win", "goal lead", "gagne", "victoire", "ganaste", "victoria", "venceu", "vitoria", "gewonnen", "kazandin")):
                scan.won = True
            continue

        if any(f in norm for f in ("forfeit", "abandonner", "forfait", "rendirse", "desistir", "aufgeben", "pes et")):
            scan.forfeit_visible = True
            continue

        # Priority 1: Shoot for goal (EN/FR/ES/PT/DE/TR)
        if (
            ("shoot" in norm and ("goal" in norm or "for" in norm))
            or ("oot" in norm and "for" in norm)
            or ("for goal" in norm)
            or ("shoot for" in norm)
            or ("tirer" in norm and any(k in norm for k in ("but", "goal", "cadre", "marqu")))
            or ("tir au but" in norm)
            or ("pour le but" in norm)
            or ("disparar" in norm and any(k in norm for k in ("gol", "arco", "porteria")))
            or ("tirar a gol" in norm)
            or ("tiro a gol" in norm)
            or ("chutar" in norm and any(k in norm for k in ("gol", "goal")))
            or ("para o gol" in norm)
            or ("schiessen" in norm or "aufs tor" in norm or "torschuss" in norm)
            or ("sut cek" in norm or "gol icin" in norm or "kaleye sut" in norm)
        ):
            scan.shoot_for_goal = box
            continue

        # Priority 2: Keep ball (EN/FR/ES/PT/DE/TR)
        if (
            ("keep" in norm and "ball" in norm)
            or ("eep" in norm and "ball" in norm)
            or ("eap" in norm and "ball" in norm)
            or (any(v in norm for v in ("garder", "conserver")) and any(b in norm for b in ("ball", "balle", "ballon")))
            or (any(v in norm for v in ("mantener", "conservar")) and any(b in norm for b in ("balon", "pelota", "bola")))
            or (any(v in norm for v in ("manter", "segurar", "guardar")) and "bola" in norm)
            or ("ball" in norm and any(v in norm for v in ("halten", "behalten")))
            or ("topu tut" in norm or "topu koru" in norm or "topu sakla" in norm)
            or ("ball" in norm and "pass" not in norm and "player" not in norm and "joueur" not in norm and len(norm) <= 14)
        ):
            scan.keep_ball = box
            continue

        # Priority 3: Pass to Player A (EN/FR/ES/PT/DE/TR + blue 'A' visual badge)
        if any(k in norm for k in ("pass", "passe", "pasar", "passar", "pas ", "player", "plaver", "joueur", "jugador", "jogador", "spieler", "oyuncu")):
            tokens = norm.split()
            ends_with_a = len(tokens) >= 2 and tokens[-1] == "a"
            ends_with_other = len(tokens) >= 2 and tokens[-1] in ("b", "c", "d", "e")
            if ends_with_a or (not ends_with_other and _has_blue_letter_a(bgr, box, origin_x, origin_y)):
                scan.pass_player_a = box
            else:
                scan.other_passes.append(box)

    return scan


def scan_match_region(
    ocr: FastWindowsOCR,
    bgr: np.ndarray,
    origin_x: int = 0,
    origin_y: int = 0,
) -> MatchScan:
    """Fast scan for match options on a cropped match region (~20-40ms).
    Merges colored-isolated and pure-white-isolated OCR passes so 'Shoot for goal' / 'Keep ball'
    are never masked by a player aura even if 'Pass to Player A' was already detected.
    """
    isolated = isolate_outlined_text(bgr, include_colored_letters=True)
    lines = ocr.recognize(isolated, offset_x=origin_x, offset_y=origin_y)
    scan = classify_match_lines(lines, bgr, origin_x, origin_y)

    # Always run pure-white pass when Shoot for goal wasn't found yet (helps when a player aura overlaps Shoot/Keep)
    if scan.shoot_for_goal is None:
        white_only = isolate_outlined_text(bgr, include_colored_letters=False)
        lines2 = ocr.recognize(white_only, offset_x=origin_x, offset_y=origin_y)
        scan2 = classify_match_lines(lines2, bgr, origin_x, origin_y)
        if scan2.shoot_for_goal is not None:
            scan.shoot_for_goal = scan2.shoot_for_goal
        if scan.keep_ball is None and scan2.keep_ball is not None:
            scan.keep_ball = scan2.keep_ball
        if scan.pass_player_a is None and scan2.pass_player_a is not None:
            scan.pass_player_a = scan2.pass_player_a
        if scan2.forfeit_visible:
            scan.forfeit_visible = True
        if scan2.match_ended:
            scan.match_ended = True
            scan.end_reason = scan2.end_reason
            scan.won = scan2.won

    return scan


def scan_match_status_full(
    ocr: FastWindowsOCR,
    bgr: np.ndarray,
    origin_x: int = 0,
    origin_y: int = 0,
) -> Dict[str, object]:
    """
    Lightweight status check on the upper-center & bottom-center of the screen
    to check whether 'Forfeit Tournament' is still visible or 'You win! / match over / Completed!' appeared.
    """
    h, w = bgr.shape[:2]
    # Check top half for 'You win!', 'match over!', 'Final Score:', 'Completed!'
    # Raw OCR handles outlined white text over bright blue/white sky cleanly; isolated white handles grass
    top_x1 = int(w * 0.08)
    top_x2 = int(w * 0.92)
    top_crop = bgr[0 : int(h * 0.45), top_x1:top_x2]
    top_lines = ocr.recognize(top_crop, offset_x=origin_x + top_x1, offset_y=origin_y)
    top_scan_check = classify_match_lines(top_lines, bgr, origin_x, origin_y)
    if not top_scan_check.match_ended:
        top_iso = isolate_outlined_text(top_crop, include_colored_letters=False)
        top_lines.extend(ocr.recognize(top_iso, offset_x=origin_x + top_x1, offset_y=origin_y))

    # Check bottom-center for 'Forfeit Tournament'
    bot_y1 = int(h * 0.72)
    bot_x1 = int(w * 0.25)
    bot_x2 = int(w * 0.75)
    bot_crop = bgr[bot_y1:h, bot_x1:bot_x2]
    bot_lines = ocr.recognize(bot_crop, offset_x=origin_x + bot_x1, offset_y=origin_y + bot_y1)
    if not any("forfeit" in _normalize_text(b.text) for b in bot_lines):
        bot_iso = isolate_outlined_text(bot_crop, include_colored_letters=False)
        bot_lines.extend(ocr.recognize(bot_iso, offset_x=origin_x + bot_x1, offset_y=origin_y + bot_y1))

    combined = top_lines + bot_lines
    scan = classify_match_lines(combined, bgr, origin_x, origin_y)
    score = read_match_score(ocr, bgr) if scan.match_ended else None
    return {
        "forfeit_visible": scan.forfeit_visible,
        "match_ended": scan.match_ended,
        "won": scan.won,
        "end_reason": scan.end_reason,
        "score": score,
    }


def _ocr_single_score_patch(patch: np.ndarray, ocr: FastWindowsOCR) -> Optional[int]:
    """Read a clean binary digit mask (0-99) using numeric anchor context for Windows OCR."""
    if patch is None or patch.size == 0 or int(np.count_nonzero(patch)) < 15:
        return None
    trans = str.maketrans(
        {
            "O": "0",
            "o": "0",
            "ö": "0",
            "Ö": "0",
            "Q": "0",
            "D": "0",
            "I": "1",
            "l": "1",
            "|": "1",
            "i": "1",
            "İ": "1",
            "S": "5",
            "s": "5",
            "B": "8",
            "Z": "2",
            "z": "2",
        }
    )
    variants = [patch, cv2.erode(patch, np.ones((3, 3), np.uint8), iterations=1)]
    for var in variants:
        if int(np.count_nonzero(var)) < 15:
            continue
        for th in (36, 28, 44):
            pw = max(10, int(var.shape[1] * th / float(max(1, var.shape[0]))))
            rs = cv2.resize(var, (pw, th), interpolation=cv2.INTER_CUBIC)
            canvas = np.full((110, pw + 320, 3), 255, dtype=np.uint8)
            cv2.putText(canvas, "999", (18, 70), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 0), 3, cv2.LINE_AA)
            x = 145
            y = (110 - th) // 2
            canvas[y : y + th, x : x + pw][rs > 95] = (0, 0, 0)
            cv2.putText(canvas, "999", (x + pw + 45, 70), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 0), 3, cv2.LINE_AA)
            txt = " ".join(b.text for b in ocr.recognize(canvas))
            norm = txt.translate(trans)
            m = re.search(r"999\s+([0-9]{1,2})\s+999", norm)
            if m:
                return int(m.group(1))
    return None


def read_match_score(ocr: FastWindowsOCR, bgr: np.ndarray) -> Optional[Tuple[int, int]]:
    """
    Read the color-coded match score (emerald green OUR score - crimson red OPPONENT score)
    from either the end-of-match 'Final Score: 10 - 0' banner or the live top scoreboard '0 - 0'.
    """
    if bgr is None or bgr.size == 0:
        return None
    h, w = bgr.shape[:2]
    top = bgr[0 : int(h * 0.40), int(w * 0.22) : int(w * 0.94)]
    if top.size == 0:
        return None
    hsv = cv2.cvtColor(top, cv2.COLOR_BGR2HSV)

    # 1) Locate bright RED opponent score digit(s) on the top banner
    rmask = cv2.bitwise_or(
        cv2.inRange(hsv, (0, 140, 155), (11, 255, 255)),
        cv2.inRange(hsv, (169, 140, 155), (180, 255, 255)),
    )
    n_r, r_lbls, r_stats, _ = cv2.connectedComponentsWithStats(rmask, connectivity=8)
    red_boxes = []
    for lbl in range(1, n_r):
        bx, by, bw, bh, area = [int(v) for v in r_stats[lbl]]
        if 12 <= bh <= int(h * 0.20) and 6 <= bw <= int(bh * 1.35) and area >= 40:
            red_boxes.append((bx, by, bw, bh, lbl))
    if not red_boxes:
        return None

    red_boxes.sort(key=lambda b: b[2] * b[3], reverse=True)
    anchor = red_boxes[0]
    anchor_cy = anchor[1] + anchor[3] / 2.0
    anchor_h = float(anchor[3])

    row_red = [
        b
        for b in red_boxes
        if abs((b[1] + b[3] / 2.0) - anchor_cy) <= anchor_h * 0.35
        and abs(b[0] - anchor[0]) <= anchor_h * 1.8
    ]
    r_clean = np.zeros_like(rmask)
    for b in row_red:
        r_clean[r_lbls == b[4]] = 255

    rx1 = min(b[0] for b in row_red)
    ry1 = max(0, min(b[1] for b in row_red) - 6)
    ry2 = min(top.shape[0], max(b[1] + b[3] for b in row_red) + 6)
    rel_anchor_cy = anchor_cy - ry1

    # 2) Locate emerald GREEN our-score digit(s) aligned on the exact same row left of red
    # Score green has H in [59..86], cleanly separated from grass (H 50..56)
    gx1 = max(0, rx1 - int(anchor_h * 2.8))
    gx2 = max(gx1 + 5, rx1 - int(anchor_h * 0.32))
    gmask = cv2.inRange(hsv[ry1:ry2, gx1:gx2], (59, 130, 150), (86, 255, 255))
    n_g, g_lbls, g_stats, _ = cv2.connectedComponentsWithStats(gmask, connectivity=8)
    g_clean = np.zeros_like(gmask)
    kept_g = []
    for lbl in range(1, n_g):
        bx, by, bw, bh, area = [int(v) for v in g_stats[lbl]]
        cy = by + bh / 2.0
        if (
            bh >= anchor_h * 0.72
            and bh <= anchor_h * 1.30
            and 5 <= bw <= int(anchor_h * 1.25)
            and abs(cy - rel_anchor_cy) <= anchor_h * 0.32
            and area >= 35
        ):
            kept_g.append((bx, by, bw, bh, lbl))

    if not kept_g:
        return None

    # Keep only digits contiguous to the rightmost green digit (closest to the '-' dash)
    kept_g.sort(key=lambda b: b[0], reverse=True)
    rightmost_left = kept_g[0][0]
    for b in kept_g:
        if rightmost_left - (b[0] + b[2]) <= anchor_h * 1.1:
            g_clean[g_lbls == b[4]] = 255

    def _crop_mask(m: np.ndarray) -> Optional[np.ndarray]:
        ys, xs = np.where(m > 0)
        if len(xs) < 20:
            return None
        return m[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]

    gp = _crop_mask(g_clean)
    rp = _crop_mask(r_clean)
    if gp is None or rp is None:
        return None

    our_s = _ocr_single_score_patch(gp, ocr)
    opp_s = _ocr_single_score_patch(rp, ocr)
    if our_s is not None and opp_s is not None:
        return (our_s, opp_s)
    return None


@dataclass
class DisconnectInfo:
    disconnected: bool = False
    message: str = ""
    reconnect_btn: Optional[TextBox] = None


def detect_disconnect_popup(
    ocr: FastWindowsOCR,
    bgr: np.ndarray,
    origin_x: int = 0,
    origin_y: int = 0,
) -> DisconnectInfo:
    """
    Check the center of the Roblox window for the standard Roblox disconnect/kick modal
    (e.g. 'Disconnected', 'Error Code: 277/278/274', 'Reconnect', 'Leave').
    """
    info = DisconnectInfo()
    h, w = bgr.shape[:2]
    cx1, cy1 = int(w * 0.24), int(h * 0.24)
    cx2, cy2 = int(w * 0.76), int(h * 0.76)
    crop = bgr[cy1:cy2, cx1:cx2]
    lines = ocr.recognize(crop, offset_x=origin_x + cx1, offset_y=origin_y + cy1)
    if not lines:
        return info

    joined = " | ".join(b.text for b in lines)
    norm_all = _normalize_text(joined)

    is_disc = any(
        kw in norm_all
        for kw in (
            "disconnected",
            "connection lost",
            "lost connection",
            "error code",
            "you were kicked",
            "same account",
            "idle for",
            "please check your internet",
            "server has shut down",
        )
    )
    if not is_disc:
        return info

    info.disconnected = True
    info.message = joined[:220]
    for b in lines:
        bn = _normalize_text(b.text)
        if "reconnect" in bn:
            info.reconnect_btn = b
            break
    return info


@dataclass
class DetectedReward:
    name: str
    aura: str = ""
    quantity: int = 1
    raw_ocr: str = ""
    card_bgr: Optional[np.ndarray] = None


def _strip_floor_and_noise(text: str) -> str:
    """Remove Roblox 'Floor XX' HUD leaks and quantity tags before parsing reward names."""
    s = re.sub(r"\bfl[o0a]{1,2}r\s*[0-9a-zA-Z$]{1,4}\b", " ", text, flags=re.IGNORECASE)
    s = re.sub(r"\b[fş]?[o0]r\s*\d{1,4}\b", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"(?<![A-Za-z])[xX×]\s*\d{1,2}\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _parse_reward_quantity(qty_texts: List[str], fallback_texts: Optional[List[str]] = None) -> int:
    """Read 'x1'/'x2' quantity safely from the bottom-right corner without mistaking 'PX9Elite' for x9."""
    for src in (qty_texts, fallback_texts or []):
        joined = " ".join(src)
        for m in re.finditer(r"(?<![A-Za-z0-9])[xX×]\s*(\d{1,2})\b", joined):
            try:
                val = int(m.group(1))
                if 1 <= val <= 25:
                    return val
            except ValueError:
                pass
    return 1


def crop_inner_reward_card(bgr: np.ndarray) -> np.ndarray:
    """If a captured reward thumbnail accidentally merged a green 'Floor XX' circle underneath, isolate the square card."""
    if bgr is None or bgr.size == 0:
        return bgr
    h, w = bgr.shape[:2]
    if h <= w * 1.15:
        return bgr
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    is_grass = (hsv[:, :, 0] >= 35) & (hsv[:, :, 0] <= 86) & (hsv[:, :, 1] >= 70) & (hsv[:, :, 2] >= 80)
    top_h = int(h * 0.65)
    dark = ((~is_grass[:top_h, :]) & (hsv[:top_h, :, 2] < 160)).astype(np.uint8) * 255
    dark = cv2.morphologyEx(dark, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    cnts, _ = cv2.findContours(dark, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    best: Optional[Tuple[int, int, int, int]] = None
    best_sc = -1.0
    for c in cnts:
        bx, by, bw, bh = cv2.boundingRect(c)
        if bw >= 50 and bh >= 50 and 0.78 <= (bw / float(bh)) <= 1.28:
            fill = cv2.contourArea(c) / float(bw * bh)
            sc = bw * bh * fill
            if sc > best_sc:
                best_sc = sc
                best = (bx, by, bw, bh)
    if best is not None:
        bx, by, bw, bh = best
        return bgr[max(0, by - 2) : min(h, by + bh + 2), max(0, bx - 2) : min(w, bx + bw + 2)]
    return bgr


def _match_canonical_reward_name(raw_passes: List[str]) -> str:
    """Map noisy/multi-pass OCR output to a single clean canonical Blue Lock Farm reward name (returns '' if Floor-only noise)."""
    cleaned_passes = [_strip_floor_and_noise(p) for p in raw_passes if p and p.strip()]
    blob = " ".join(cleaned_passes)
    norm = _normalize_text(blob)
    compact = norm.replace(" ", "")

    if any(k in compact for k in ("spray", "paint", "spra", "palnt")):
        return "Spray Paint"
    if any(k in compact for k in ("sideb", "slde", "s1deb")) or re.search(r"\bside\s*b\b", norm):
        return "Side B"
    if any(k in compact for k in ("victory", "vietory", "parade", "prade", "victori")):
        return "Victory Parade"
    if any(k in compact for k in ("japan", "jepan", "jpan")) or any(
        k in compact for k in ("u20", "uz20", "u220")
    ) or "u 20" in norm:
        if "nigeria" in compact:
            return "Nigeria U-20"
        if "france" in compact:
            return "France U-20"
        return "Japan U-20"
    if any(
        k in compact
        for k in (
            "mansh",
            "mahsh",
            "marhi",
            "mah6",
            "mansn",
            "ansn",
            "mhine",
            "nshine",
            "nshime",
            "manhi",
            "manf",
            "ityelite",
            "ityelit",
            "gityelit",
            "ityklite",
        )
    ):
        return "Manshine City Elite"
    if any(k in compact for k in ("pxg", "pxc", "pxo", "px9", "pxq")) or ("px" in compact and "elit" in compact):
        return "PXG Elite"
    if any(
        k in compact for k in ("uber", "ubver", "ube3", "uben", "tber", "tbe3", "ub3", "u4el")
    ) or bool(re.search(r"\bub\w*el", compact)):
        return "Ubers Elite"
    if any(
        k in compact
        for k in (
            "bastard",
            "munchen",
            "muncnen",
            "mughen",
            "muhthen",
            "basm",
            "uncnen",
            "maaers",
            "masrers",
            "magers",
        )
    ):
        return "Bas Munchen Masters"
    if "barcha" in compact:
        return "FC Barcha"
    if "worldfive" in compact or ("world" in norm and "five" in norm):
        return "World Five"
    if "master" in compact and "striker" in compact:
        return "Master Strikers"
    if "nigeria" in compact:
        return "Nigeria U-20"
    if "france" in compact:
        return "France U-20"
    if "first" in norm and "select" in norm:
        return "First Selection"
    if "second" in norm and "select" in norm:
        return "Second Selection"
    if "third" in norm and "select" in norm:
        return "Third Selection"
    if "b11" in compact and "ace" in compact:
        return "B11 Aces"
    if "b11" in compact:
        return "B11"
    if "teamz" in compact:
        return "Team Z"
    if "zstriker" in compact:
        return "Z Strikers"
    if "elit" in compact and any(k in compact for k in ("ube", "4el", "3el", "tbe")):
        return "Ubers Elite"
    if "elit" in compact and any(k in compact for k in ("man", "mah", "mar", "city", "gity", "ity", "tty")):
        return "Manshine City Elite"

    # Reject Floor-only / numeric-only noise
    if not norm or re.fullmatch(r"[\d\s]+", norm):
        return ""

    # Future-proof fallback: pick the SINGLE cleanest pass (never concatenate 3 passes!)
    best = ""
    best_sc = -1.0
    for p in cleaned_passes:
        c = re.sub(r"\b(predator|shadow|flow\s*state|flow|state)\b", "", p, flags=re.IGNORECASE)
        c = re.sub(r"[^A-Za-z0-9\s\-+']", " ", c)
        c = re.sub(r"\s+", " ", c).strip()
        if len(c) < 3:
            continue
        alpha = sum(ch.isalpha() for ch in c)
        sc = alpha - (len(c) - alpha) * 1.5
        if sc > best_sc:
            best_sc = sc
            best = c
    return best


def classify_reward_aura(
    ocr: FastWindowsOCR,
    card: np.ndarray,
    extra_ocr_text: str = "",
) -> str:
    """
    Accurate 3-variant classifier (Shadow / Predator / Flow State) immune to blue/red/purple locker art.
    Uses isolated color-specific text masks (black fill for Shadow/Predator, bright aqua-cyan fill for Flow State)
    + OCR + strict outline-adjacent stroke pixel scoring inside the exact variant band (y: 17%..41%).
    """
    norm_extra = _normalize_text(extra_ocr_text)
    comp_extra = norm_extra.replace(" ", "")
    if any(k in comp_extra for k in ("shadow", "shadov", "dhado", "shado", "hadov")):
        return "Shadow"
    if any(k in comp_extra for k in ("predator", "predat", "prrator", "przator")):
        return "Predator"
    if ("flow" in norm_extra) or any(
        k in comp_extra for k in ("flowstate", "flowistate", "flwstat", "fisstafe", "flowst")
    ):
        return "Flow State"

    if card is None or card.size == 0:
        return ""

    ch, cw = card.shape[:2]
    band = card[int(ch * 0.17) : int(ch * 0.41), int(cw * 0.04) : int(cw * 0.96)]
    if band.size == 0:
        return ""

    up = cv2.resize(band, None, fx=4.0, fy=4.0, interpolation=cv2.INTER_CUBIC)
    hsv = cv2.cvtColor(up, cv2.COLOR_BGR2HSV)
    h_ch, s_ch, v_ch = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]

    # Shadow & Predator both use solid black letter interiors; Flow State uses bright aqua-cyan letter interiors
    black_fill = (v_ch < 62).astype(np.uint8) * 255
    # Strict violet-purple for Shadow (H 125..150 excludes Japan U-20 pink H 154..168!)
    purple_halo = ((h_ch >= 125) & (h_ch <= 150) & (s_ch >= 65) & (v_ch >= 70)).astype(np.uint8) * 255
    red_halo = (((h_ch <= 10) | (h_ch >= 170)) & (s_ch >= 120) & (v_ch >= 95)).astype(np.uint8) * 255
    cyan_fill = ((h_ch >= 80) & (h_ch <= 104) & (s_ch >= 85) & (v_ch >= 165)).astype(np.uint8) * 255

    # Layer 1: OCR on isolated BLACK text fill (reads 'Shadow' / 'Predator' even over blue Manshine or red PXG!)
    inv_blk = cv2.copyMakeBorder(
        cv2.cvtColor(255 - black_fill, cv2.COLOR_GRAY2BGR),
        28, 28, 28, 28, cv2.BORDER_CONSTANT, value=(255, 255, 255),
    )
    blk_txt = " ".join(b.text for b in ocr.recognize(inv_blk))
    blk_comp = _normalize_text(blk_txt).replace(" ", "")
    if any(k in blk_comp for k in ("shadow", "shadov", "shado", "dhado", "hado", "sbad", "shao", "sha0")):
        return "Shadow"
    if any(k in blk_comp for k in ("predat", "redat", "prdat", "predo", "prcd", "rator", "edat")):
        return "Predator"

    # Layer 2: OCR on isolated BRIGHT CYAN text fill (reads 'Flow State' even over red PXG!)
    inv_cya = cv2.copyMakeBorder(
        cv2.cvtColor(255 - cyan_fill, cv2.COLOR_GRAY2BGR),
        28, 28, 28, 28, cv2.BORDER_CONSTANT, value=(255, 255, 255),
    )
    cya_txt = " ".join(b.text for b in ocr.recognize(inv_cya))
    cya_comp = _normalize_text(cya_txt).replace(" ", "")
    if any(k in cya_comp for k in ("flow", "flov", "flw", "state", "stat", "stte", "stafe")):
        return "Flow State"

    # Layer 3: Outline-adjacent stroke pixel scoring (ignores flat locker bodies!)
    k5 = np.ones((7, 7), np.uint8)
    k3 = np.ones((5, 5), np.uint8)
    blk_dil = cv2.dilate(black_fill, k5, iterations=1)
    edges = cv2.Canny(v_ch, 70, 180)
    edge_dil = cv2.dilate(edges, k3, iterations=1)

    pur_on_blk = int(np.count_nonzero((purple_halo > 0) & (blk_dil > 0)))
    red_on_blk = int(np.count_nonzero((red_halo > 0) & (blk_dil > 0)))
    cya_on_edge = int(np.count_nonzero((cyan_fill > 0) & (edge_dil > 0)))
    cya_total = int(np.count_nonzero(cyan_fill))
    cya_edge_ratio = (cya_on_edge / float(cya_total)) if cya_total > 0 else 0.0
    cya_score = cya_on_edge if (cya_total >= 400 and cya_edge_ratio >= 0.42) else 0

    if cya_score >= 1600 and pur_on_blk < 900:
        return "Flow State"
    if pur_on_blk >= 1100 and pur_on_blk >= red_on_blk * 0.45:
        return "Shadow"
    if red_on_blk >= 1300 and pur_on_blk < 700:
        return "Predator"
    if cya_score >= 1000:
        return "Flow State"
    if pur_on_blk >= 650:
        return "Shadow"
    if red_on_blk >= 650:
        return "Predator"
    return ""


def _clean_reward_name(raw_lines: List[str]) -> Tuple[str, str, int]:
    """Parse OCR lines from a reward card into (name, aura_from_text, quantity)."""
    joined = " ".join(raw_lines).strip()
    qty = _parse_reward_quantity(raw_lines)
    norm = _normalize_text(joined)
    comp = norm.replace(" ", "")

    aura_text = ""
    if any(k in comp for k in ("shadow", "shadov", "dhado", "shado", "hadov")):
        aura_text = "Shadow"
    elif any(k in comp for k in ("predator", "predat", "prrator", "przator")):
        aura_text = "Predator"
    elif ("flow" in norm) or any(k in comp for k in ("flowstate", "flowistate", "flwstat", "fisstafe", "flowst")):
        aura_text = "Flow State"

    name = _match_canonical_reward_name(raw_lines)
    return name, aura_text, qty


def detect_match_reward(
    ocr: FastWindowsOCR,
    bgr: np.ndarray,
) -> Optional[DetectedReward]:
    """
    Detect the popped-up reward card at the bottom-center of the screen after a tournament win.
    Strictly isolates the square reward card (ignoring 'Floor XX' circular buttons below it),
    canonicalizes locker/spray names, and classifies Shadow / Predator / Flow State accurately
    even on blue (Manshine/Victory) or red (PXG/Bas Munchen) lockers.
    """
    if bgr is None or bgr.size == 0:
        return None
    h, w = bgr.shape[:2]
    crop = bgr[int(h * 0.62) : h, int(w * 0.28) : int(w * 0.72)]
    if crop.size == 0:
        return None

    ch, cw = crop.shape[:2]
    chsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    # Exclude Roblox green grass & green circular 'Floor XX' HUD button
    is_grass = (chsv[:, :, 0] >= 35) & (chsv[:, :, 0] <= 86) & (chsv[:, :, 1] >= 70) & (chsv[:, :, 2] >= 80)
    dark_card = ((~is_grass) & (chsv[:, :, 2] < 165)).astype(np.uint8) * 255
    # Use a gentle 3x3 close + 3x3 open (NEVER 7x7!) so the card never fuses with the 'Floor XX' circle below it
    closed = cv2.morphologyEx(dark_card, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    closed = cv2.morphologyEx(closed, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))

    cnts, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    min_side = max(55, int(min(w, h) * 0.10))
    max_side = max(175, int(min(w, h) * 0.30))

    best_rect: Optional[Tuple[int, int, int, int]] = None
    best_score = -1.0
    for c in cnts:
        bx, by, bw, bh = cv2.boundingRect(c)
        if not (min_side <= bw <= max_side and min_side <= bh <= max_side):
            continue
        aspect = bw / float(bh)
        if not (0.80 <= aspect <= 1.26):
            continue
        area_ratio = cv2.contourArea(c) / float(bw * bh)
        if area_ratio < 0.60:
            continue
        # Reject green circular 'Floor XX' button (its interior is green/bright, not dark card frame)
        inner_hsv = chsv[by + int(bh * 0.2) : by + int(bh * 0.8), bx + int(bw * 0.2) : bx + int(bw * 0.8)]
        if inner_hsv.size > 0:
            green_frac = float(
                np.count_nonzero(
                    (inner_hsv[:, :, 0] >= 35) & (inner_hsv[:, :, 0] <= 86) & (inner_hsv[:, :, 1] >= 65)
                )
            ) / float(inner_hsv.shape[0] * inner_hsv.shape[1])
            if green_frac > 0.32:
                continue
        center_dist = abs((bx + bw / 2.0) - (cw / 2.0)) / float(cw)
        score = area_ratio * 100.0 - abs(1.0 - aspect) * 45.0 - center_dist * 60.0
        if score > best_score:
            best_score = score
            best_rect = (bx, by, bw, bh)

    if best_rect is None:
        return None

    bx, by, bw, bh = best_rect
    pad = 4
    card = crop[
        max(0, by - pad) : min(ch, by + bh + pad),
        max(0, bx - pad) : min(cw, bx + bw + pad),
    ]
    if card.size == 0:
        return None
    card = crop_inner_reward_card(card)

    card_up = cv2.resize(card, None, fx=3.0, fy=3.0, interpolation=cv2.INTER_CUBIC)
    card_2x = cv2.resize(card, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
    card_2x_pad = cv2.copyMakeBorder(card_2x, 30, 30, 30, 30, cv2.BORDER_CONSTANT, value=(20, 20, 25))
    card_3x_pad = cv2.copyMakeBorder(card_up, 30, 30, 30, 30, cv2.BORDER_CONSTANT, value=(20, 20, 25))
    raw_texts: List[str] = [b.text for b in ocr.recognize(card_2x_pad)]
    raw_texts.extend(b.text for b in ocr.recognize(card_3x_pad))

    # Crisp white-text mask on top 32% title band (defeats bright/busy card art behind locker titles)
    uh, uw = card_up.shape[:2]
    top_band = card_2x[0 : int(card_2x.shape[0] * 0.32), :]
    if top_band.size > 0:
        thsv = cv2.cvtColor(top_band, cv2.COLOR_BGR2HSV)
        wmask = ((thsv[:, :, 1] < 65) & (thsv[:, :, 2] > 180)).astype(np.uint8) * 255
        inv_top = cv2.copyMakeBorder(
            cv2.cvtColor(255 - wmask, cv2.COLOR_GRAY2BGR),
            32, 32, 32, 32, cv2.BORDER_CONSTANT, value=(255, 255, 255),
        )
        raw_texts.extend(b.text for b in ocr.recognize(inv_top))

    # Read bottom-right corner specifically for 'x1'/'x2' quantity
    qty_crop = card_up[int(uh * 0.70) : uh, int(uw * 0.55) : uw]
    qty_pad = cv2.copyMakeBorder(qty_crop, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=(20, 20, 25))
    qty_texts: List[str] = [b.text for b in ocr.recognize(qty_pad)]

    name = _match_canonical_reward_name(raw_texts)
    qty = _parse_reward_quantity(qty_texts, raw_texts)

    # Reject false-positive captures (e.g. 'Floor 175' button with no reward title)
    if not name:
        return None

    aura = classify_reward_aura(ocr, card, extra_ocr_text=" ".join(raw_texts))

    return DetectedReward(
        name=name,
        aura=aura,
        quantity=qty,
        raw_ocr=" | ".join(raw_texts),
        card_bgr=card.copy(),
    )


def detect_weak_team_continue_popup(
    ocr: FastWindowsOCR,
    bgr: np.ndarray,
    origin_x: int = 0,
    origin_y: int = 0,
) -> Optional[TextBox]:
    """
    Detect the 'Your team is much weaker, and will almost certainly lose.' confirmation modal
    ([Cancel] / [Continue]) and return the screen-space TextBox of the green 'Continue' button.
    Strictly anchors button detection directly below the warning headline so background UI/grass
    can NEVER be misclicked.
    """
    if bgr is None or bgr.size == 0:
        return None
    h, w = bgr.shape[:2]
    if w >= 600 and h >= 400:
        x1, y1 = int(w * 0.16), int(h * 0.18)
        x2, y2 = int(w * 0.84), int(h * 0.82)
        crop = bgr[y1:y2, x1:x2]
    else:
        x1, y1 = 0, 0
        crop = bgr

    boxes = ocr.recognize(crop, offset_x=origin_x + x1, offset_y=origin_y + y1)
    if not boxes:
        return None

    warn_boxes: List[TextBox] = []
    cancel_box: Optional[TextBox] = None
    continue_box: Optional[TextBox] = None

    for b in boxes:
        bn = _normalize_text(b.text)
        # Specifically match the modal headline (NOT the bottom red banner 'than the opposing team! You will likely lose!')
        if any(
            kw in bn
            for kw in (
                "much weaker", "certainly lose", "almost certainly", "team is much", "will almost",
                "plus faible", "certainement perdre", "beaucoup plus faible",
                "mas debil", "seguramente perder", "mais fraco", "quase certamente",
                "viel schwacher", "sicher verlieren", "cok daha zayif",
            )
        ) and "opposing team" not in bn and "likely lose" not in bn:
            warn_boxes.append(b)
        if any(k in bn for k in ("continue", "continu", "weiter", "fortfahren", "devam")):
            continue_box = b
        elif any(k in bn for k in ("cancel", "annuler", "cancelar", "abbrechen", "iptal")):
            cancel_box = b

    if not warn_boxes and not (cancel_box is not None and continue_box is not None):
        return None

    # If OCR directly found 'Continue' inside the expected vertical zone (below warning or paired with Cancel), use it!
    if continue_box is not None:
        if not warn_boxes:
            return continue_box
        wy2_max = max(wb.y2 for wb in warn_boxes)
        if continue_box.cy >= wy2_max:
            return continue_box

    # Anchor strictly to the modal warning headline bounding box!
    if warn_boxes:
        wx1 = min(wb.x1 for wb in warn_boxes) - origin_x
        wx2 = max(wb.x2 for wb in warn_boxes) - origin_x
        wy1 = min(wb.y1 for wb in warn_boxes) - origin_y
        wy2 = max(wb.y2 for wb in warn_boxes) - origin_y
        w_span = max(80, wx2 - wx1)
        w_h = max(18, wy2 - wy1)
        w_cx = (wx1 + wx2) // 2

        # Button band directly below the warning headline (covers both Cancel and Continue)
        bx1 = max(0, wx1 - int(w_span * 0.08))
        bx2 = min(w, wx2 + int(w_span * 0.08))
        by1 = max(0, wy2 + max(3, int(w_h * 0.12)))
        by2 = min(h, wy2 + max(38, int(w_h * 2.10)))

        # Layer 1: 2x upscaled OCR strictly inside the modal button band
        btn_band = bgr[by1:by2, bx1:bx2]
        if btn_band.size > 0:
            up = cv2.resize(btn_band, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
            up_boxes = ocr.recognize(up)
            for ub in up_boxes:
                if "continu" in _normalize_text(ub.text):
                    return TextBox(
                        text="Continue",
                        x1=origin_x + bx1 + int(ub.x1 / 2.0),
                        y1=origin_y + by1 + int(ub.y1 / 2.0),
                        x2=origin_x + bx1 + int(ub.x2 / 2.0),
                        y2=origin_y + by1 + int(ub.y2 / 2.0),
                    )

            # Layer 2: Bright mint-green 'Continue' button contour strictly inside the RIGHT HALF of the button band
            right_x_start = max(0, w_cx - bx1 - int(w_span * 0.03))
            right_band = btn_band[:, right_x_start:]
            if right_band.size > 0:
                rhsv = cv2.cvtColor(right_band, cv2.COLOR_BGR2HSV)
                gmask = cv2.inRange(rhsv, (56, 85, 135), (96, 255, 255))
                cnts, _ = cv2.findContours(gmask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                best_rect: Optional[Tuple[int, int, int, int]] = None
                best_area = 0
                min_bw = max(34, int(w_span * 0.22))
                min_bh = max(14, int(w_h * 0.34))
                for c in cnts:
                    cx0, cy0, cw0, ch0 = cv2.boundingRect(c)
                    area = cw0 * ch0
                    if cw0 >= min_bw and ch0 >= min_bh and cw0 > ch0 * 1.4 and area > best_area:
                        best_area = area
                        best_rect = (cx0, cy0, cw0, ch0)
                if best_rect is not None:
                    cx0, cy0, cw0, ch0 = best_rect
                    gx1 = bx1 + right_x_start + cx0
                    gy1 = by1 + cy0
                    return TextBox(
                        text="Continue",
                        x1=origin_x + gx1,
                        y1=origin_y + gy1,
                        x2=origin_x + gx1 + cw0,
                        y2=origin_y + gy1 + ch0,
                    )

        # Layer 3: Guaranteed geometric center of the right-hand 'Continue' button directly below the warning text
        est_cx = wx1 + int(w_span * 0.72)
        est_cy = wy2 + int(max(18, w_h * 0.72))
        half_w = max(24, int(w_span * 0.20))
        half_h = max(10, int(w_h * 0.32))
        return TextBox(
            text="Continue",
            x1=origin_x + est_cx - half_w,
            y1=origin_y + est_cy - half_h,
            x2=origin_x + est_cx + half_w,
            y2=origin_y + est_cy + half_h,
        )

    return None


def find_tournament_prompt_box(
    ocr: FastWindowsOCR,
    bgr: np.ndarray,
    origin_x: int = 0,
    origin_y: int = 0,
) -> Optional[TextBox]:
    """Return the screen-space TextBox of the '[E] Tournament' ProximityPrompt pill if visible."""
    if bgr is None or bgr.size == 0:
        return None
    h, w = bgr.shape[:2]
    # On tightly cropped test images scan full image; on full game window scan central 65%
    if w >= 500 and h >= 350:
        x1, y1 = int(w * 0.16), int(h * 0.18)
        x2, y2 = int(w * 0.84), int(h * 0.84)
        crop = bgr[y1:y2, x1:x2]
    else:
        x1, y1 = 0, 0
        crop = bgr
    lines = ocr.recognize(crop, offset_x=origin_x + x1, offset_y=origin_y + y1)
    for b in lines:
        norm = _normalize_text(b.text)
        if any(t in norm for t in ("tournament", "tournoi", "torneo", "torneio", "turnier", "turnuva")) and "forfeit" not in norm:
            return b
    return None


def detect_tournament_prompt(ocr: FastWindowsOCR, bgr: np.ndarray) -> bool:
    """Detect whether the Roblox '[E] Tournament' ProximityPrompt pill is currently visible on screen."""
    return find_tournament_prompt_box(ocr, bgr) is not None


# ── Playtime Rewards (2-Hour Cycle — Claim All 12 One-by-One When Predator Ready!) ──


@dataclass
class PlaytimeRewardTile:
    index: int                    # 1..12 (12 = Variant Token Predator, bottom-right)
    row: int                      # 0..2
    col: int                      # 0..3
    cx: int                       # screen-space click X
    cy: int                       # screen-space click Y
    rect: Tuple[int, int, int, int]  # (x1, y1, x2, y2) local to bgr
    status_text: str = ""
    is_ready: bool = False
    is_claimed: bool = False
    remaining_sec: Optional[int] = None


@dataclass
class PlaytimeRewardsInspection:
    panel_open: bool = False
    tiles: List[PlaytimeRewardTile] = field(default_factory=list)
    predator_ready: bool = False
    predator_remaining_sec: Optional[int] = None
    predator_status_text: str = ""
    next_remaining_sec: Optional[int] = None
    close_x: Optional[Tuple[int, int]] = None
    ready_count: int = 0
    claimed_count: int = 0


def _parse_playtime_countdown(text: str) -> Optional[int]:
    """Parse Playtime Rewards countdown strings (tolerant of OCR quirks like 'Ih 57rn 53s' or '125' -> '12s')."""
    if not text:
        return None
    s = text.strip().lower()
    if "ready" in s or "readv" in s or "reacly" in s:
        return None
    # Fix common WinRT OCR confusions on Roblox cartoon font
    s = re.sub(r"\b[il\|]h\b", "1h", s)
    s = re.sub(r"([il\|])h", "1h", s)
    s = s.replace("rn", "m")
    s = re.sub(r"(?<=\d)o(?=\d|[hms])", "0", s)
    s = re.sub(r"(?<=\d)5\b", "s", s)  # '125' at end -> '12s' (when preceded by m/h or standalone 2-digit+5)
    # Only fix trailing 3-digit 'XX5' if h or m is also present (e.g. '2m 125' -> '2m 12s')
    orig_low = text.strip().lower().replace("rn", "m")
    orig_low = re.sub(r"([ilı\|])h", "1h", orig_low)
    orig_low = re.sub(r"\b[ilı\|]m\b", "1m", orig_low)
    orig_low = re.sub(r"\b[ilı\|]5m\b", "15m", orig_low)
    orig_low = re.sub(r"\b[ilı\|]sm\b", "15m", orig_low)
    orig_low = re.sub(r"\bom\b", "0m", orig_low)
    orig_low = re.sub(r"\bos\b", "0s", orig_low)
    m_hms = re.search(r"(\d+)\s*h\s*(\d+)\s*m\s*(\d+)\s*[s5]", orig_low)
    if m_hms:
        return int(m_hms.group(1)) * 3600 + int(m_hms.group(2)) * 60 + int(m_hms.group(3))
    m_hm = re.search(r"(\d+)\s*h\s*(\d+)\s*m", orig_low)
    if m_hm:
        return int(m_hm.group(1)) * 3600 + int(m_hm.group(2)) * 60
    m_ms = re.search(r"(\d+)\s*m\s*(\d{1,2})\s*[s5]", orig_low)
    if m_ms:
        return int(m_ms.group(1)) * 60 + int(m_ms.group(2))
    m_m = re.search(r"(\d+)\s*m\b", orig_low)
    if m_m:
        return int(m_m.group(1)) * 60
    m_s = re.search(r"\b(\d{1,2})\s*s\b", orig_low)
    if m_s:
        return int(m_s.group(1))
    return None


def _is_ready_text(text: str) -> bool:
    if not text:
        return False
    if _parse_playtime_countdown(text) is not None:
        return False
    norm = _normalize_text(text)
    if "claim" in norm:
        return False
    if any(
        k in norm
        for k in (
            "ready", "readv", "reacly", "read!", "reody", "reaoy", "rcady", "reedy", "beady", "keady", "eady",
            "pret", "prete", "listo", "pronto", "bereit", "hazir",
        )
    ):
        return True
    for tok in re.findall(r"[a-z0-9]{4,6}", text.strip().lower()):
        if len(tok) == 5 and sum(a != b for a, b in zip(tok, "ready")) <= 1:
            return True
    return False


def _tile_has_ready_white_border(hsv: np.ndarray, rect: Tuple[int, int, int, int]) -> bool:
    """
    Visual backup detector for 'Ready!' tiles in Playtime Rewards!
    Every 'Ready!' tile is wrapped on all 4 sides by a crisp silver-white outer selection frame
    (S < 45, V > 140 -> min(4 sides) >= 0.052), whereas Claimed & Countdown tiles have min(4 sides) == 0.000!
    """
    h, w = hsv.shape[:2]
    x1, y1, x2, y2 = rect
    tw, th = x2 - x1, y2 - y1
    if tw < 24 or th < 24:
        return False
    px = max(6, int(tw * 0.12))
    py = max(6, int(th * 0.12))
    ex1, ey1 = max(0, x1 - px), max(0, y1 - py)
    ex2, ey2 = min(w, x2 + px), min(h, y2 + py)
    roi = hsv[ey1:ey2, ex1:ex2]
    rh, rw = roi.shape[:2]
    if rh < 20 or rw < 20:
        return False
    tx = max(4, int(rw * 0.18))
    ty = max(4, int(rh * 0.18))
    wb = (roi[:, :, 1] < 45) & (roi[:, :, 2] > 140)
    sides = (
        float(np.count_nonzero(wb[:ty, :])) / max(1, ty * rw),
        float(np.count_nonzero(wb[-ty:, :])) / max(1, ty * rw),
        float(np.count_nonzero(wb[:, :tx])) / max(1, rh * tx),
        float(np.count_nonzero(wb[:, -tx:])) / max(1, rh * tx),
    )
    if min(sides) < 0.028:
        return False
    inner = hsv[max(0, y1) : min(h, y2), max(0, x1) : min(w, x2)]
    if inner.size > 0 and float(np.percentile(inner[:, :, 2], 90)) < 135.0:
        return False
    return True


@dataclass
class SidebarRewardsInfo:
    found: bool = False
    click_pos: Optional[Tuple[int, int]] = None
    has_alert_badge: bool = False
    badge_red_px: int = 0


def inspect_sidebar_rewards_button(
    ocr: FastWindowsOCR,
    bgr: np.ndarray,
    origin_x: int = 0,
    origin_y: int = 0,
) -> SidebarRewardsInfo:
    """
    Locate the left-sidebar 'Rewards' gift-box button AND check its top-left corner for the
    crimson-red circular '!' notification badge indicating at least one reward is 'Ready!'.
    """
    res = SidebarRewardsInfo()
    if bgr is None or bgr.size == 0:
        return res
    h, w = bgr.shape[:2]
    # On full game window scan left 28% sidebar; on cropped test images scan full image
    if w >= 600 and h >= 400:
        sx2 = int(w * 0.28)
        sy1 = int(h * 0.12)
        sy2 = int(h * 0.85)
        crop = bgr[sy1:sy2, 0:sx2]
        ox, oy = origin_x, origin_y + sy1
    else:
        crop = bgr
        ox, oy = origin_x, origin_y

    boxes = ocr.recognize(crop, offset_x=ox, offset_y=oy)
    # Fallback: high-contrast white-text mask if a bright red '!' badge shifts WinRT OCR binarization
    has_rew_hit = any(any(k in _normalize_text(b.text) for k in ("reward", "raward", "rewar")) for b in boxes)
    if not has_rew_hit:
        chsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
        wmask = ((chsv[:, :, 1] < 65) & (chsv[:, :, 2] > 195)).astype(np.uint8) * 255
        inv = cv2.cvtColor(255 - wmask, cv2.COLOR_GRAY2BGR)
        boxes = list(boxes) + list(ocr.recognize(inv, offset_x=ox, offset_y=oy))
    if not boxes:
        return res

    inv_box: Optional[TextBox] = None
    shop_box: Optional[TextBox] = None
    rew_box: Optional[TextBox] = None
    rew_merged = False

    for b in boxes:
        bn = _normalize_text(b.text)
        if "inventor" in bn:
            inv_box = b
        elif "shop" in bn:
            shop_box = b
        if any(k in bn for k in ("reward", "raward", "rewar")):
            rew_box = b
            rew_merged = any(k in bn for k in ("upgrad", "upgra"))

    click_x: Optional[int] = None
    click_y: Optional[int] = None
    btn_side = 100
    label_y1 = 0

    if rew_box is not None:
        bh = max(12, rew_box.y2 - rew_box.y1)
        bw_full = max(40, rew_box.x2 - rew_box.x1)
        label_y1 = rew_box.y1
        click_y = max(oy + 10, rew_box.y1 - int(bh * 1.15))
        if rew_merged:
            btn_side = max(72, int(bw_full * 0.56))
            if inv_box is not None:
                click_x = inv_box.cx
            else:
                click_x = rew_box.x1 + int(bw_full * 0.22)
        else:
            btn_side = max(72, int(bw_full * 1.45))
            click_x = rew_box.cx
    elif inv_box is not None and shop_box is not None:
        dy = max(40, inv_box.cy - shop_box.cy)
        btn_side = max(72, int(dy * 0.85))
        click_x = inv_box.cx
        click_y = inv_box.cy + int(dy * 0.72)
        label_y1 = click_y + int(btn_side * 0.22)

    if click_x is None or click_y is None:
        return res

    res.found = True
    res.click_pos = (int(click_x), int(click_y))

    # Inspect the top-left corner of the Rewards button for the crimson-red circular '!' badge
    lx = int(click_x - origin_x)
    ly1 = int(label_y1 - origin_y)
    rx1 = max(0, lx - int(btn_side * 0.72))
    rx2 = min(w, lx - int(btn_side * 0.02))
    ry1 = max(0, ly1 - int(btn_side * 1.10))
    ry2 = min(h, ly1 - int(btn_side * 0.24))

    if rx2 - rx1 >= 14 and ry2 - ry1 >= 14:
        badge_roi = bgr[ry1:ry2, rx1:rx2]
        hsv = cv2.cvtColor(badge_roi, cv2.COLOR_BGR2HSV)
        m1 = cv2.inRange(hsv, (0, 125, 125), (12, 255, 255))
        m2 = cv2.inRange(hsv, (166, 125, 125), (180, 255, 255))
        rmask = cv2.bitwise_or(m1, m2)
        rmask_clean = cv2.morphologyEx(rmask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
        total_red = int(np.count_nonzero(rmask))
        res.badge_red_px = total_red

        if total_red >= 55:
            cnts, _ = cv2.findContours(rmask_clean, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            for c in cnts:
                bx, by, bw, bh = cv2.boundingRect(c)
                if bw < 10 or bh < 10:
                    continue
                aspect = bw / float(bh)
                if not (0.55 <= aspect <= 1.75):
                    continue
                area = cv2.contourArea(c)
                if area < 55:
                    continue
                fill = area / float(bw * bh)
                if fill >= 0.35:
                    res.has_alert_badge = True
                    break

    return res


def find_sidebar_rewards_button(
    ocr: FastWindowsOCR,
    bgr: np.ndarray,
    origin_x: int = 0,
    origin_y: int = 0,
) -> Optional[Tuple[int, int]]:
    """Return screen-space click center of the left-sidebar 'Rewards' gift-box button."""
    return inspect_sidebar_rewards_button(ocr, bgr, origin_x=origin_x, origin_y=origin_y).click_pos


def _find_playtime_close_x(
    bgr: np.ndarray,
    rewards_hdr: Optional[TextBox],
    grid_top_y: int,
    origin_x: int,
    origin_y: int,
) -> Optional[Tuple[int, int]]:
    """Find the red square 'X' close button in the top-right corner of the Playtime Rewards modal."""
    h, w = bgr.shape[:2]
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    m1 = cv2.inRange(hsv, (0, 130, 145), (10, 255, 255))
    m2 = cv2.inRange(hsv, (168, 130, 145), (180, 255, 255))
    rmask = cv2.bitwise_or(m1, m2)
    cnts, _ = cv2.findContours(rmask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    min_s = max(16, int(min(w, h) * 0.025))
    max_s = max(85, int(min(w, h) * 0.14))
    best: Optional[Tuple[int, int, float]] = None
    hdr_x2 = (rewards_hdr.x2 - origin_x) if rewards_hdr else int(w * 0.35)
    for c in cnts:
        bx, by, bw, bh = cv2.boundingRect(c)
        if not (min_s <= bw <= max_s and min_s <= bh <= max_s):
            continue
        aspect = bw / float(bh)
        if not (0.72 <= aspect <= 1.38):
            continue
        if cv2.contourArea(c) / float(bw * bh) < 0.45:
            continue
        cx_l = bx + bw // 2
        cy_l = by + bh // 2
        if cy_l > grid_top_y + 20 or cx_l < hdr_x2:
            continue
        score = (1.0 - abs(1.0 - aspect)) * 30.0 + cx_l * 0.08 - cy_l * 0.12
        if best is None or score > best[2]:
            best = (cx_l + origin_x, cy_l + origin_y, score)
    return (best[0], best[1]) if best else None


def inspect_playtime_rewards_panel(
    ocr: FastWindowsOCR,
    bgr: np.ndarray,
    origin_x: int = 0,
    origin_y: int = 0,
) -> PlaytimeRewardsInspection:
    """
    Inspect the 2-hour Playtime Rewards modal (4 cols x 3 rows = 12 tiles).
    Strictly isolates the 12 reward tiles ABOVE 'Leaving resets progress!' / 'Claim All (299 Robux)'
    and checks whether Tile #12 (Row 3, Col 4 — Variant Token Predator) says 'Ready!'.
    """
    info = PlaytimeRewardsInspection()
    if bgr is None or bgr.size == 0:
        return info
    h, w = bgr.shape[:2]
    boxes = ocr.recognize(bgr, offset_x=origin_x, offset_y=origin_y)
    if not boxes:
        return info

    all_norm = _normalize_text(" ".join(b.text for b in boxes))
    # Never confuse with Tournament Team/Start menu
    if "your team" in all_norm or "opposing team" in all_norm or "equip best" in all_norm:
        return info

    rewards_hdr: Optional[TextBox] = None
    leaving_box: Optional[TextBox] = None
    claim_all_box: Optional[TextBox] = None
    playtime_hits = 0

    for b in boxes:
        bn = _normalize_text(b.text)
        if bn in ("rewards", "reward") or (bn.startswith("reward") and len(bn) <= 9):
            if rewards_hdr is None or b.y1 < rewards_hdr.y1:
                rewards_hdr = b
        if "leaving" in bn or "resets progress" in bn:
            leaving_box = b
        if "claim" in bn and "claimed" not in bn and ("all" in bn or "ail" in bn):
            claim_all_box = b
        if any(
            kw in bn
            for kw in ("grade token", "luck potion", "cash potion", "trait token", "variant token", "manshine", "pxg")
        ):
            playtime_hits += 1

    if leaving_box is None and not (rewards_hdr is not None and playtime_hits >= 2):
        return info

    info.panel_open = True

    # Determine strict vertical AND horizontal boundaries of the 4x3 reward tile grid
    # (prevents left HUD sidebar 'Inventory/Rewards/Upgrades' or right-side leaderboard from skewing columns!)
    hdr_y2 = (rewards_hdr.y2 - origin_y) if rewards_hdr else int(h * 0.13)
    footer_y1_cands = [b.y1 - origin_y for b in (leaving_box, claim_all_box) if b is not None]
    footer_y1 = min(footer_y1_cands) if footer_y1_cands else int(h * 0.88)

    # Locate top-right red X early so we can also use it as the exact right boundary of the Rewards modal!
    close_x_pt = _find_playtime_close_x(bgr, rewards_hdr, hdr_y2 + 95, origin_x, origin_y)

    # Compute modal horizontal bounds [modal_x1 .. modal_x2] in local bgr coordinates
    modal_x1 = 0
    modal_x2 = w
    if leaving_box is not None and close_x_pt is not None:
        lx1 = leaving_box.x1 - origin_x
        rx_x = close_x_pt[0] - origin_x
        span = max(200, rx_x - lx1)
        modal_x1 = max(0, lx1 - int(span * 0.09))
        modal_x2 = min(w, rx_x + int(span * 0.05))
    elif leaving_box is not None and claim_all_box is not None:
        lx1 = leaving_box.x1 - origin_x
        cx2 = claim_all_box.x2 - origin_x
        span = max(200, cx2 - lx1)
        modal_x1 = max(0, lx1 - int(span * 0.09))
        modal_x2 = min(w, cx2 + int(span * 0.24))
    elif leaving_box is not None:
        lx1 = leaving_box.x1 - origin_x
        lw = max(140, leaving_box.x2 - leaving_box.x1)
        modal_x1 = max(0, lx1 - int(lw * 0.15))
        modal_x2 = min(w, lx1 + int(lw * 2.05))
    elif close_x_pt is not None and rewards_hdr is not None:
        rx_x = close_x_pt[0] - origin_x
        hx1 = rewards_hdr.x1 - origin_x
        span = max(200, rx_x - hx1)
        modal_x1 = max(0, hx1 - int(span * 0.28))
        modal_x2 = min(w, rx_x + int(span * 0.05))
    elif w >= 1100:
        # Safe centered modal band on wide desktop screens (excludes left 22% sidebar & right 15% leaderboard)
        modal_x1 = int(w * 0.22)
        modal_x2 = int(w * 0.85)

    # Filter OCR boxes strictly inside BOTH the vertical AND horizontal modal interior!
    grid_boxes = [
        b for b in boxes
        if (b.cy - origin_y) > hdr_y2 + 12
        and (b.y2 - origin_y) < footer_y1 - 8
        and modal_x1 <= (b.cx - origin_x) <= modal_x2
    ]

    if len(grid_boxes) >= 4:
        min_cx = min(b.cx - origin_x for b in grid_boxes)
        max_cx = max(b.cx - origin_x for b in grid_boxes)
        min_y1 = min(b.y1 - origin_y for b in grid_boxes)
        max_y2 = max(b.y2 - origin_y for b in grid_boxes)

        col_step = max(40.0, (max_cx - min_cx) / 3.0)
        col_centers = [int(round(min_cx + c * col_step)) for c in range(4)]

        # Tiles span slightly above topmost title and slightly below bottommost status line
        grid_top = max(hdr_y2 + 10, min_y1 - int((max_y2 - min_y1) * 0.06))
        grid_bot = min(footer_y1 - 12, max_y2 + int((max_y2 - min_y1) * 0.05))
        row_h = max(36.0, (grid_bot - grid_top) / 3.0)
        row_centers = [int(round(grid_top + (r + 0.5) * row_h)) for r in range(3)]
    else:
        # Geometric fallback strictly inside modal horizontal bounds
        span_x = max(160, modal_x2 - modal_x1)
        gx1 = modal_x1 + int(span_x * 0.06)
        gx2 = modal_x2 - int(span_x * 0.06)
        grid_top = max(hdr_y2 + 16, int(h * 0.18))
        grid_bot = min(footer_y1 - 16, int(h * 0.85))
        col_step = (gx2 - gx1) / 4.0
        col_centers = [int(round(gx1 + (c + 0.5) * col_step)) for c in range(4)]
        row_h = (grid_bot - grid_top) / 3.0
        row_centers = [int(round(grid_top + (r + 0.5) * row_h)) for r in range(3)]

    half_w = int(col_step * 0.45)
    half_h = int(row_h * 0.46)
    hsv_full = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)

    tiles: List[PlaytimeRewardTile] = []
    idx = 0
    for r in range(3):
        for c in range(4):
            idx += 1
            lcx = col_centers[c]
            lcy = row_centers[r]
            tx1 = max(0, lcx - half_w)
            tx2 = min(w, lcx + half_w)
            ty1 = max(0, lcy - half_h)
            ty2 = min(footer_y1 - 10, lcy + half_h)

            # Gather OCR boxes in the lower half of this tile (where 'Ready!' or '1h 59m 12s' appears)
            lower_y_cut = ty1 + int((ty2 - ty1) * 0.50)
            tile_status_parts = [
                b.text.strip()
                for b in grid_boxes
                if tx1 <= (b.cx - origin_x) <= tx2 and lower_y_cut <= (b.cy - origin_y) <= ty2 + 6
            ]
            status_str = " ".join(tile_status_parts).strip()

            ready = _is_ready_text(status_str)
            claimed = (not ready) and ("claim" in _normalize_text(status_str))
            rem = None if (ready or claimed) else _parse_playtime_countdown(status_str)

            # Layer 2: Crystal-proof 2.5x padded + pure-white-text-mask crop OCR on ANY ambiguous tile!
            # (Fixes Grade Token x2 (#4) & Grade Token x3 (#7) where the glowing pink/blue crystal tip
            # overlaps 'Ready!' at 1x resolution and corrupts full-screen WinRT OCR!)
            if not ready and not claimed and rem is None:
                sub = bgr[max(0, lower_y_cut) : min(h, ty2 + 6), tx1:tx2]
                if sub.size > 0:
                    sub2 = cv2.resize(sub, None, fx=2.5, fy=2.5, interpolation=cv2.INTER_CUBIC)
                    sub_pad = cv2.copyMakeBorder(sub2, 24, 24, 24, 24, cv2.BORDER_CONSTANT, value=(20, 20, 26))
                    sub_boxes = ocr.recognize(sub_pad)
                    sub_txt = " ".join(sb.text.strip() for sb in sub_boxes).strip()
                    if sub_txt:
                        status_str = sub_txt
                        ready = _is_ready_text(status_str)
                        claimed = (not ready) and ("claim" in _normalize_text(status_str))
                        rem = None if (ready or claimed) else _parse_playtime_countdown(status_str)

                    # Pure-white text isolation mask (S<62, V>185) strips colorful crystals/potions completely!
                    if not ready and not claimed and rem is None:
                        shsv = cv2.cvtColor(sub_pad, cv2.COLOR_BGR2HSV)
                        wmask = ((shsv[:, :, 1] < 62) & (shsv[:, :, 2] > 185)).astype(np.uint8) * 255
                        inv = cv2.cvtColor(255 - wmask, cv2.COLOR_GRAY2BGR)
                        w_boxes = ocr.recognize(inv)
                        w_txt = " ".join(wb.text.strip() for wb in w_boxes).strip()
                        if w_txt:
                            w_ready = _is_ready_text(w_txt)
                            w_claimed = (not w_ready) and ("claim" in _normalize_text(w_txt))
                            w_rem = None if (w_ready or w_claimed) else _parse_playtime_countdown(w_txt)
                            if w_ready or w_claimed or w_rem is not None:
                                status_str = w_txt
                                ready, claimed, rem = w_ready, w_claimed, w_rem

            # Layer 3: Unmistakable 4-side white outer selection border visual backup!
            if not ready and not claimed and rem is None:
                if _tile_has_ready_white_border(hsv_full, (tx1, ty1, tx2, ty2)):
                    ready = True
                    status_str = f"Ready! [çerçeve] ({status_str})" if status_str else "Ready! [çerçeve]"

            tiles.append(
                PlaytimeRewardTile(
                    index=idx,
                    row=r,
                    col=c,
                    cx=origin_x + lcx,
                    cy=origin_y + lcy,
                    rect=(tx1, ty1, tx2, ty2),
                    status_text=status_str,
                    is_ready=ready,
                    is_claimed=claimed,
                    remaining_sec=rem,
                )
            )

    info.tiles = tiles
    info.ready_count = sum(1 for t in tiles if t.is_ready)
    info.claimed_count = sum(1 for t in tiles if t.is_claimed)
    upcoming = [t.remaining_sec for t in tiles if t.remaining_sec is not None and t.remaining_sec > 0]
    info.next_remaining_sec = min(upcoming) if upcoming else None
    pred_tile = tiles[-1]  # Tile #12: Row 3, Col 4 (Variant Token Predator)
    info.predator_ready = pred_tile.is_ready
    info.predator_remaining_sec = pred_tile.remaining_sec
    info.predator_status_text = pred_tile.status_text
    info.close_x = close_x_pt or _find_playtime_close_x(bgr, rewards_hdr, grid_top, origin_x, origin_y)
    return info
