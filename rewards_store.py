"""Persistent Match History & Reward Vault manager (JSON + TXT + CSV + card thumbnails)."""

from __future__ import annotations

import csv
import datetime
import json
import os
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from app_paths import append_line_durable, atomic_write_json, get_data_dir
from daily_store import ALL_DAYS_KEY, DailyArchiveStore, extract_day_key

REWARD_FILTERS = (
    "Tümü",
    "Shadow",
    "Predator",
    "Flow State",
    "Shadow Spray Paint",
    "Predator Spray Paint",
    "Flow State Spray Paint",
)

REWARDS_JSON_PATH = os.path.join(get_data_dir(), "rewards_log.json")
REWARDS_TXT_PATH = os.path.join(get_data_dir(), "rewards_log.txt")
MATCH_JSON_PATH = os.path.join(get_data_dir(), "match_history.json")
MATCH_TXT_PATH = os.path.join(get_data_dir(), "match_and_rewards_log.txt")
MATCH_CSV_PATH = os.path.join(get_data_dir(), "match_history.csv")
REWARDS_IMG_DIR = os.path.join(get_data_dir(), "rewards_captures")


@dataclass
class RewardEntry:
    timestamp: str        # "2026-11-26 23:20:15"
    name: str             # e.g. "Ubers Elite", "PXG Elite", "Victory Parade", "Spray Paint"
    aura: str             # "Shadow", "Predator", "Flow State", ""
    quantity: int = 1
    score_text: str = ""  # e.g. "10 - 0"
    raw_ocr: str = ""
    image_path: str = ""

    @property
    def is_spray_paint(self) -> bool:
        blob = f"{self.name} {self.raw_ocr}".lower()
        return ("spray" in blob) or ("paint" in blob)

    @property
    def filter_category(self) -> str:
        if self.is_spray_paint:
            return f"{self.aura} Spray Paint".strip() if self.aura else "Spray Paint"
        return self.aura

    def matches_filter(self, filter_name: str) -> bool:
        f = (filter_name or "Tümü").strip().lower()
        if f in ("tümü", "tumu", "all", ""):
            return True
        a = (self.aura or "").strip().lower()
        is_sp = self.is_spray_paint
        if f == "shadow":
            return a == "shadow" and not is_sp
        if f == "predator":
            return a == "predator" and not is_sp
        if f == "flow state":
            return a == "flow state" and not is_sp
        if f == "shadow spray paint":
            return a == "shadow" and is_sp
        if f == "predator spray paint":
            return a == "predator" and is_sp
        if f == "flow state spray paint":
            return a == "flow state" and is_sp
        return a == f

    @property
    def display_title(self) -> str:
        if self.aura:
            return f"{self.name} ({self.aura})"
        return self.name


@dataclass
class MatchRecord:
    timestamp: str
    result: str                           # "WIN", "LOSS", "DONE"
    our_score: Optional[int] = None
    opp_score: Optional[int] = None
    duration_sec: int = 0
    end_reason: str = ""
    moves_shoot: int = 0
    moves_keep: int = 0
    moves_pass_a: int = 0
    wheel_perfect: int = 0
    wheel_good: int = 0
    wheel_missed: int = 0
    reward_name: str = ""
    reward_aura: str = ""
    reward_qty: int = 0
    reward_image: str = ""

    @property
    def score_text(self) -> str:
        if self.our_score is not None and self.opp_score is not None:
            return f"{self.our_score} - {self.opp_score}"
        return "—"

    @property
    def duration_text(self) -> str:
        m, s = divmod(max(0, int(self.duration_sec)), 60)
        return f"{m:02d}:{s:02d}"

    @property
    def perfect_pct(self) -> Optional[int]:
        tot = self.wheel_perfect + self.wheel_good + self.wheel_missed
        if tot <= 0:
            return None
        return int(round((self.wheel_perfect / float(tot)) * 100))

    @property
    def reward_display(self) -> str:
        if not self.reward_name:
            return "—"
        if self.reward_aura:
            return f"{self.reward_name} [{self.reward_aura}] x{max(1, self.reward_qty)}"
        return f"{self.reward_name} x{max(1, self.reward_qty)}"


class RewardStore:
    """Unified store for Tournament Matches (scores, outcomes, stats) and Rewards (cards, auras, thumbnails)."""

    def __init__(
        self,
        json_path: str = REWARDS_JSON_PATH,
        txt_path: str = REWARDS_TXT_PATH,
        match_json_path: str = MATCH_JSON_PATH,
        match_txt_path: str = MATCH_TXT_PATH,
        match_csv_path: str = MATCH_CSV_PATH,
        img_dir: str = REWARDS_IMG_DIR,
        daily_store: Optional[DailyArchiveStore] = None,
    ) -> None:
        self.json_path = json_path
        self.txt_path = txt_path
        self.match_json_path = match_json_path
        self.match_txt_path = match_txt_path
        self.match_csv_path = match_csv_path
        self.img_dir = img_dir
        self.daily_store = daily_store
        self.entries: List[RewardEntry] = self._load_rewards()
        self.matches: List[MatchRecord] = self._load_matches()

    def _load_rewards(self) -> List[RewardEntry]:
        if not os.path.exists(self.json_path):
            return []
        try:
            with open(self.json_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            result: List[RewardEntry] = []
            if isinstance(data, list):
                for item in data:
                    result.append(
                        RewardEntry(
                            timestamp=str(item.get("timestamp", "")),
                            name=str(item.get("name", "Turnuva Ödülü")),
                            aura=str(item.get("aura", "")),
                            quantity=max(1, int(item.get("quantity", 1))),
                            score_text=str(item.get("score_text", "")),
                            raw_ocr=str(item.get("raw_ocr", "")),
                            image_path=str(item.get("image_path", "")),
                        )
                    )
            return result
        except Exception:
            return []

    def _load_matches(self) -> List[MatchRecord]:
        if not os.path.exists(self.match_json_path):
            return []
        try:
            with open(self.match_json_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            result: List[MatchRecord] = []
            if isinstance(data, list):
                for item in data:
                    result.append(
                        MatchRecord(
                            timestamp=str(item.get("timestamp", "")),
                            result=str(item.get("result", "DONE")),
                            our_score=item.get("our_score"),
                            opp_score=item.get("opp_score"),
                            duration_sec=int(item.get("duration_sec", 0)),
                            end_reason=str(item.get("end_reason", "")),
                            moves_shoot=int(item.get("moves_shoot", 0)),
                            moves_keep=int(item.get("moves_keep", 0)),
                            moves_pass_a=int(item.get("moves_pass_a", 0)),
                            wheel_perfect=int(item.get("wheel_perfect", 0)),
                            wheel_good=int(item.get("wheel_good", 0)),
                            wheel_missed=int(item.get("wheel_missed", 0)),
                            reward_name=str(item.get("reward_name", "")),
                            reward_aura=str(item.get("reward_aura", "")),
                            reward_qty=int(item.get("reward_qty", 0)),
                            reward_image=str(item.get("reward_image", "")),
                        )
                    )
            return result
        except Exception:
            return []

    def _save_json(self, path: str, items: list) -> None:
        atomic_write_json(path, [asdict(x) for x in items])

    def _save_thumbnail(self, card_bgr: Optional[np.ndarray], now: datetime.datetime) -> str:
        if card_bgr is None or card_bgr.size == 0:
            return ""
        try:
            os.makedirs(self.img_dir, exist_ok=True)
            fname = f"reward_{now.strftime('%Y%m%d_%H%M%S_%f')[:19]}.png"
            img_path = os.path.join(self.img_dir, fname)
            cv2.imwrite(img_path, card_bgr)
            return img_path
        except Exception:
            return ""

    def add(
        self,
        name: str,
        aura: str = "",
        quantity: int = 1,
        score_text: str = "",
        raw_ocr: str = "",
        card_bgr: Optional[np.ndarray] = None,
        timestamp: Optional[str] = None,
        pre_saved_image_path: str = "",
    ) -> RewardEntry:
        now = self.daily_store.now() if self.daily_store is not None else datetime.datetime.now()
        ts_str = timestamp or now.strftime("%Y-%m-%d %H:%M:%S")
        img_path = pre_saved_image_path or self._save_thumbnail(card_bgr, now)

        entry = RewardEntry(
            timestamp=ts_str,
            name=name.strip() or "Turnuva Ödülü",
            aura=aura.strip(),
            quantity=max(1, int(quantity)),
            score_text=score_text.strip(),
            raw_ocr=raw_ocr.strip(),
            image_path=img_path,
        )
        self.entries.append(entry)
        self._save_json(self.json_path, self.entries)

        aura_part = f" [{entry.aura}]" if entry.aura else ""
        score_part = f" | Skor: {entry.score_text}" if entry.score_text else ""
        line = f"[{entry.timestamp}] {entry.name}{aura_part} x{entry.quantity}{score_part}\n"
        append_line_durable(self.txt_path, line)
        if self.daily_store is not None:
            self.daily_store.record_reward_mirror(asdict(entry), line)

        return entry

    def record_match(
        self,
        result: str,
        our_score: Optional[int],
        opp_score: Optional[int],
        duration_sec: int,
        end_reason: str = "",
        moves_shoot: int = 0,
        moves_keep: int = 0,
        moves_pass_a: int = 0,
        wheel_perfect: int = 0,
        wheel_good: int = 0,
        wheel_missed: int = 0,
        reward_name: str = "",
        reward_aura: str = "",
        reward_qty: int = 0,
        reward_raw_ocr: str = "",
        reward_card_bgr: Optional[np.ndarray] = None,
    ) -> Tuple[MatchRecord, Optional[RewardEntry]]:
        now = self.daily_store.now() if self.daily_store is not None else datetime.datetime.now()
        ts_str = now.strftime("%Y-%m-%d %H:%M:%S")

        # Infer result from score if score was read clearly
        if our_score is not None and opp_score is not None:
            if our_score > opp_score:
                result = "WIN"
            elif our_score < opp_score:
                result = "LOSS"

        img_path = self._save_thumbnail(reward_card_bgr, now) if reward_name else ""
        score_str = f"{our_score} - {opp_score}" if (our_score is not None and opp_score is not None) else ""

        reward_entry: Optional[RewardEntry] = None
        if reward_name:
            reward_entry = self.add(
                name=reward_name,
                aura=reward_aura,
                quantity=max(1, reward_qty),
                score_text=score_str,
                raw_ocr=reward_raw_ocr,
                timestamp=ts_str,
                pre_saved_image_path=img_path,
            )

        rec = MatchRecord(
            timestamp=ts_str,
            result=result,
            our_score=our_score,
            opp_score=opp_score,
            duration_sec=max(0, int(duration_sec)),
            end_reason=end_reason.strip(),
            moves_shoot=moves_shoot,
            moves_keep=moves_keep,
            moves_pass_a=moves_pass_a,
            wheel_perfect=wheel_perfect,
            wheel_good=wheel_good,
            wheel_missed=wheel_missed,
            reward_name=reward_entry.name if reward_entry else "",
            reward_aura=reward_entry.aura if reward_entry else "",
            reward_qty=reward_entry.quantity if reward_entry else 0,
            reward_image=img_path,
        )
        self.matches.append(rec)
        self._save_json(self.match_json_path, self.matches)

        # Append rich human-readable line to match_and_rewards_log.txt
        res_tr = "KAZANDI" if rec.result == "WIN" else ("KAYBETTİ" if rec.result == "LOSS" else "TAMAMLANDI")
        tot_w = rec.wheel_perfect + rec.wheel_good + rec.wheel_missed
        perf_part = f"Perfect: {rec.wheel_perfect}/{tot_w} (%{rec.perfect_pct})" if tot_w > 0 else "Perfect: —"
        line = (
            f"[{rec.timestamp}] {res_tr:<10} | Skor: {rec.score_text:<7} | Süre: {rec.duration_text} "
            f"| Ödül: {rec.reward_display:<30} | {perf_part} "
            f"| Hamle(S/K/A): {rec.moves_shoot}/{rec.moves_keep}/{rec.moves_pass_a}\n"
        )
        append_line_durable(self.match_txt_path, line)

        # Append Excel-ready UTF-8 BOM CSV row
        res_tr_csv = "KAZANDI" if rec.result == "WIN" else ("KAYBETTİ" if rec.result == "LOSS" else "TAMAMLANDI")
        csv_row = [
            rec.timestamp,
            res_tr_csv,
            "" if rec.our_score is None else rec.our_score,
            "" if rec.opp_score is None else rec.opp_score,
            rec.score_text,
            rec.duration_text,
            rec.reward_name,
            rec.reward_aura,
            rec.reward_qty if rec.reward_name else "",
            rec.wheel_perfect,
            rec.wheel_good,
            rec.wheel_missed,
            rec.moves_shoot,
            rec.moves_keep,
            rec.moves_pass_a,
        ]
        try:
            need_header = not os.path.exists(self.match_csv_path) or os.path.getsize(self.match_csv_path) == 0
            with open(self.match_csv_path, "a", encoding="utf-8-sig", newline="") as f:
                writer = csv.writer(f, delimiter=";")
                if need_header:
                    writer.writerow(
                        [
                            "Tarih",
                            "Sonuç",
                            "Bizim Gol",
                            "Rakip Gol",
                            "Skor",
                            "Süre",
                            "Ödül Adı",
                            "Varyant",
                            "Adet",
                            "Perfect",
                            "Good",
                            "Poor",
                            "Shoot",
                            "Keep",
                            "Pass A",
                        ]
                    )
                writer.writerow(csv_row)
        except Exception:
            pass

        if self.daily_store is not None:
            self.daily_store.record_match_mirror(asdict(rec), line, csv_row)

        return rec, reward_entry

    def entries_for_day(self, day_key: Optional[str] = None) -> List[RewardEntry]:
        if not day_key or day_key == ALL_DAYS_KEY:
            return list(self.entries)
        return [e for e in self.entries if extract_day_key(e.timestamp) == day_key]

    def matches_for_day(self, day_key: Optional[str] = None) -> List[MatchRecord]:
        if not day_key or day_key == ALL_DAYS_KEY:
            return list(self.matches)
        return [m for m in self.matches if extract_day_key(m.timestamp) == day_key]

    def total_count(self, day_key: Optional[str] = None) -> int:
        return sum(e.quantity for e in self.entries_for_day(day_key))

    def summary_counts(self, day_key: Optional[str] = None) -> List[Tuple[str, str, int]]:
        counter: Dict[Tuple[str, str], int] = Counter()
        for e in self.entries_for_day(day_key):
            counter[(e.name, e.aura)] += e.quantity
        items = [(k[0], k[1], v) for k, v in counter.items()]
        items.sort(key=lambda x: (-x[2], x[0], x[1]))
        return items

    def match_analytics(self, day_key: Optional[str] = None) -> Dict[str, object]:
        items = self.matches_for_day(day_key)
        total = len(items)
        wins = sum(1 for m in items if m.result == "WIN")
        losses = sum(1 for m in items if m.result == "LOSS")
        scored = [m for m in items if m.our_score is not None and m.opp_score is not None]
        goals_for = sum(m.our_score for m in scored if m.our_score is not None)
        goals_against = sum(m.opp_score for m in scored if m.opp_score is not None)
        avg_dur = int(round(sum(m.duration_sec for m in items) / total)) if total else 0
        win_rate = int(round((wins / float(total)) * 100)) if total else 0
        return {
            "total": total,
            "wins": wins,
            "losses": losses,
            "win_rate": win_rate,
            "goals_for": goals_for,
            "goals_against": goals_against,
            "avg_dur_sec": avg_dur,
        }

    def clear_rewards(self, day_key: Optional[str] = None) -> None:
        if day_key and day_key != ALL_DAYS_KEY:
            self.entries = [e for e in self.entries if extract_day_key(e.timestamp) != day_key]
            self._save_json(self.json_path, self.entries)
            if self.daily_store is not None:
                self.daily_store.clear_day_rewards(day_key)
            return
        self.entries.clear()
        self._save_json(self.json_path, self.entries)
        try:
            with open(self.txt_path, "w", encoding="utf-8") as f:
                f.write("")
        except Exception:
            pass
        if self.daily_store is not None:
            self.daily_store.clear_day_rewards(ALL_DAYS_KEY)

    def clear_matches(self, day_key: Optional[str] = None) -> None:
        if day_key and day_key != ALL_DAYS_KEY:
            self.matches = [m for m in self.matches if extract_day_key(m.timestamp) != day_key]
            self._save_json(self.match_json_path, self.matches)
            if self.daily_store is not None:
                self.daily_store.clear_day_matches(day_key)
            return
        self.matches.clear()
        self._save_json(self.match_json_path, self.matches)
        for p in (self.match_txt_path, self.match_csv_path):
            try:
                with open(p, "w", encoding="utf-8") as f:
                    f.write("")
            except Exception:
                pass
        if self.daily_store is not None:
            self.daily_store.clear_day_matches(ALL_DAYS_KEY)
