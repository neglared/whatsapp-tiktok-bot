"""Mémoire des clients : parrainage, annonces, absence, canal.

Le fichier est local. Sur l'offre gratuite de Render il est perdu à chaque
redéploiement. Les compteurs repartent alors de zéro.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time

_lock = threading.Lock()
_WINDOW = 24 * 3600


def normalize_phone(raw: str) -> str | None:
    """Garde uniquement les chiffres. Un numéro haïtien à 8 chiffres reçoit 509."""
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 8:
        digits = "509" + digits
    if not 10 <= len(digits) <= 15:
        return None
    return digits


class Clients:
    def __init__(self, path: str) -> None:
        self.path = path
        self._data: dict = {"clients": {}, "absence": ""}
        self._load()

    def _load(self) -> None:
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                self._data.update(data)
                if not isinstance(self._data.get("clients"), dict):
                    self._data["clients"] = {}
        except FileNotFoundError:
            pass
        except Exception:
            self._data = {"clients": {}, "absence": ""}

    def _save(self) -> None:
        folder = os.path.dirname(os.path.abspath(self.path))
        if folder:
            os.makedirs(folder, exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(self._data, handle, ensure_ascii=False)
        os.replace(tmp, self.path)

    def _rec(self, sender: str) -> dict:
        clients = self._data["clients"]
        rec = clients.get(sender)
        if not isinstance(rec, dict):
            rec = {}
            clients[sender] = rec
        return rec

    def touch(self, sender: str) -> bool:
        """Note le passage. Retourne vrai si c'est la première fois."""
        with _lock:
            rec = self._rec(sender)
            new = "first_seen" not in rec
            now = time.time()
            rec.setdefault("first_seen", now)
            rec["last_seen"] = now
            self._save()
            return new

    def stats(self) -> dict:
        """Combien de numéros uniques ont écrit, et combien sont nouveaux."""
        now = time.time()
        with _lock:
            seen = [
                float(rec.get("first_seen") or 0)
                for rec in self._data["clients"].values()
                if isinstance(rec, dict) and rec.get("first_seen")
            ]
            active = [
                float(rec.get("last_seen") or 0)
                for rec in self._data["clients"].values()
                if isinstance(rec, dict) and rec.get("last_seen")
            ]
            subscribed = sum(
                1
                for rec in self._data["clients"].values()
                if isinstance(rec, dict) and rec.get("infos")
            )
            total = len(seen)
            new_24h = sum(1 for ts in seen if now - ts < 24 * 3600)
            new_7d = sum(1 for ts in seen if now - ts < 7 * 24 * 3600)
            new_30d = sum(1 for ts in seen if now - ts < 30 * 24 * 3600)
            active_24h = sum(1 for ts in active if now - ts < 24 * 3600)
            return {
                "total": total,
                "new_24h": new_24h,
                "new_7d": new_7d,
                "new_30d": new_30d,
                "active_24h": active_24h,
                "subscribed": subscribed,
            }

    def channel_pending(self, sender: str) -> bool:
        with _lock:
            return not self._rec(sender).get("channel_sent")

    def mark_channel(self, sender: str) -> None:
        with _lock:
            self._rec(sender)["channel_sent"] = True
            self._save()

    def absence(self) -> str:
        with _lock:
            return str(self._data.get("absence") or "")

    def set_absence(self, text: str) -> None:
        with _lock:
            self._data["absence"] = text.strip()
            self._save()

    def should_send_absence(self, sender: str) -> bool:
        """Vrai une seule fois par texte d'absence, pour ne pas griller le quota."""
        with _lock:
            text = str(self._data.get("absence") or "")
            if not text:
                return False
            return self._rec(sender).get("absence_sent") != text

    def mark_absence(self, sender: str) -> None:
        with _lock:
            text = str(self._data.get("absence") or "")
            self._rec(sender)["absence_sent"] = text
            self._save()

    def opt_in(self, sender: str) -> bool:
        """Retourne vrai si la personne n'était pas déjà inscrite."""
        with _lock:
            rec = self._rec(sender)
            already = bool(rec.get("infos"))
            rec["infos"] = True
            rec["last_seen"] = time.time()
            self._save()
            return not already

    def opt_out(self, sender: str) -> None:
        with _lock:
            self._rec(sender)["infos"] = False
            self._save()

    def subscribers(self, recent_only: bool = False) -> list[str]:
        with _lock:
            cutoff = time.time() - _WINDOW
            found = []
            for number, rec in self._data["clients"].items():
                if not isinstance(rec, dict) or not rec.get("infos"):
                    continue
                if recent_only and float(rec.get("last_seen") or 0) < cutoff:
                    continue
                found.append(number)
            return found

    def set_referrer(self, sender: str, referrer: str) -> str:
        """ok, self, already ou bad."""
        referrer = normalize_phone(referrer) or ""
        if not referrer:
            return "bad"
        if referrer == sender:
            return "self"
        with _lock:
            rec = self._rec(sender)
            if rec.get("referred_by"):
                return "already"
            rec["referred_by"] = referrer
            ref = self._rec(referrer)
            ref["referrals"] = int(ref.get("referrals") or 0) + 1
            self._save()
            return "ok"

    def referral_count(self, sender: str) -> int:
        with _lock:
            rec = self._data["clients"].get(sender) or {}
            return int(rec.get("referrals") or 0)

    def ranking(self, limit: int = 15) -> list[tuple[str, int]]:
        with _lock:
            rows = []
            for number, rec in self._data["clients"].items():
                if not isinstance(rec, dict):
                    continue
                count = int(rec.get("referrals") or 0)
                if count:
                    rows.append((number, count))
            rows.sort(key=lambda item: (-item[1], item[0]))
            return rows[:limit]
