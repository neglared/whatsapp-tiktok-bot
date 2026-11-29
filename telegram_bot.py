"""Bot Telegram : reçoit un lien TikTok et renvoie la vidéo.

Pourquoi Telegram plutôt que WhatsApp ?
  - 100 % gratuit, pour toujours, sans carte bancaire.
  - Pas de plafond de 1 000 messages/mois.
  - Pas de vérification d'entreprise, pas de numéro dédié.
  - Fichiers jusqu'à ~50 Mo par vidéo.

Le téléchargement est le même que pour WhatsApp : on réutilise downloader.py.

Lancement : python telegram_bot.py
Créer le jeton : ouvrir Telegram -> @BotFather -> /newbot (gratuit, 2 minutes)
"""
from __future__ import annotations

import logging
import os
import shutil
import tempfile
import threading
import time

import requests

import config
from downloader import download_tiktok, extract_tiktok_url, prepare_for_whatsapp

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("telegram")

API = f"https://api.telegram.org/bot{config.TELEGRAM_TOKEN}"

HELP_TEXT = (
    "👋 Envoie-moi un lien TikTok et je te renvoie la vidéo.\n\n"
    "Exemple :\nhttps://www.tiktok.com/@compte/video/1234567890"
)

# Trois téléchargements en parallèle au maximum.
_slots = threading.Semaphore(3)

# Un seul traitement à la fois par conversation, pour ne pas mélanger les réponses.
_chat_locks: dict[int, threading.Lock] = {}
_chat_locks_guard = threading.Lock()


def _chat_lock(chat_id: int) -> threading.Lock:
    with _chat_locks_guard:
        return _chat_locks.setdefault(chat_id, threading.Lock())


# --------------------------------------------------------------------------
#  Envoi vers l'API Telegram
# --------------------------------------------------------------------------
def send_text(chat_id: int, body: str) -> None:
    try:
        requests.post(
            f"{API}/sendMessage",
            data={"chat_id": chat_id, "text": body},
            timeout=30,
        )
    except Exception:
        log.exception("Envoi du texte impossible")


def send_video(chat_id: int, path: str) -> bool:
    with open(path, "rb") as handle:
        response = requests.post(
            f"{API}/sendVideo",
            data={"chat_id": chat_id, "supports_streaming": "true"},
            files={"video": (os.path.basename(path), handle, "video/mp4")},
            timeout=600,
        )
    if response.status_code == 200 and response.json().get("ok"):
        return True
    log.warning("sendVideo refusé : %s", response.text[:300])
    return False


def send_document(chat_id: int, path: str) -> bool:
    with open(path, "rb") as handle:
        response = requests.post(
            f"{API}/sendDocument",
            data={"chat_id": chat_id},
            files={"document": (os.path.basename(path), handle, "video/mp4")},
            timeout=600,
        )
    if response.status_code == 200 and response.json().get("ok"):
        return True
    log.warning("sendDocument refusé : %s", response.text[:300])
    return False


# --------------------------------------------------------------------------
#  Traitement d'une demande
# --------------------------------------------------------------------------
def _error_text(exc: Exception) -> str:
    message = str(exc).lower()
    if "comfortable for some audiences" in message or "log in for access" in message:
        return (
            "🔒 Cette vidéo est classée « sensible » par TikTok.\n"
            "Elle nécessite d'être connecté à un compte : impossible à télécharger."
        )
    if "cross_border" in message or "10231" in message:
        return "Cette vidéo n'est pas accessible depuis notre serveur (restriction de pays)."
    if "private" in message or "login" in message or "not available" in message:
        return "Cette vidéo est privée, supprimée ou interdite dans cette région."
    if "aucun lien vidéo" in message:
        return "Cette publication n'est pas une vidéo (diaporama de photos)."
    if "unsupported url" in message:
        return "Ce lien n'est pas reconnu comme un lien TikTok valide."
    if "timed out" in message or "timeout" in message or "transport" in message:
        return "TikTok n'a pas répondu à temps. Renvoie le lien : ça marche presque toujours au 2e essai."
    if "404" in message or "not found" in message:
        return "Cette vidéo n'existe plus."
    return "Je n'ai pas réussi à télécharger cette vidéo. Réessaie dans un instant."


def process(chat_id: int, url: str) -> None:
    if not _slots.acquire(timeout=180):
        send_text(chat_id, "⏳ Trop de demandes en même temps. Réessaie dans un instant.")
        return

    workdir = tempfile.mkdtemp(
        prefix="tg_",
        dir=os.path.abspath(config.WORK_DIR) if os.path.isdir(config.WORK_DIR) else None,
    )
    try:
        log.info("Téléchargement : %s", url)
        path = download_tiktok(url, workdir)
        path = prepare_for_whatsapp(path, config.TELEGRAM_MAX_MB - 2, workdir)

        size_mb = os.path.getsize(path) / (1024 * 1024)
        log.info("Taille finale : %.1f Mo", size_mb)
        if size_mb > config.TELEGRAM_MAX_MB:
            send_text(
                chat_id,
                "⚠️ Cette vidéo dépasse la limite de Telegram (50 Mo), même compressée.",
            )
            return

        if not send_video(chat_id, path):
            send_document(chat_id, path)
    except Exception as exc:  # noqa: BLE001
        log.exception("Échec du traitement")
        send_text(chat_id, f"❌ {_error_text(exc)}")
    finally:
        _slots.release()
        shutil.rmtree(workdir, ignore_errors=True)


def handle_update(update: dict) -> None:
    message = update.get("message")
    if not message:
        return

    chat_id = message.get("chat", {}).get("id")
    if not chat_id:
        return

    text = message.get("text") or message.get("caption") or ""
    url = extract_tiktok_url(text)
    if not url:
        send_text(chat_id, HELP_TEXT)
        return

    def job() -> None:
        lock = _chat_lock(chat_id)
        with lock:
            process(chat_id, url)

    send_text(chat_id, "⏳ Je prépare ta vidéo…")
    threading.Thread(target=job, daemon=True).start()


# --------------------------------------------------------------------------
#  Boucle principale (long polling, aucune adresse publique nécessaire)
# --------------------------------------------------------------------------
def poll() -> None:
    offset = None
    log.info("Bot Telegram démarré (Ctrl+C pour arrêter)")
    while True:
        params: dict = {"timeout": 50, "allowed_updates": '["message"]'}
        if offset is not None:
            params["offset"] = offset
        try:
            response = requests.get(f"{API}/getUpdates", params=params, timeout=70)
            data = response.json()
        except requests.RequestException:
            time.sleep(5)
            continue
        except ValueError:
            time.sleep(5)
            continue

        if not data.get("ok"):
            log.error("Telegram : %s", data.get("description"))
            time.sleep(10)
            continue

        for update in data.get("result", []):
            offset = update.get("update_id", 0) + 1
            try:
                handle_update(update)
            except Exception:
                log.exception("Erreur pendant le traitement d'une mise à jour")


def _start_health_server() -> None:
    """Ouvre un petit port HTTP : Render (gratuit) exige qu'un service écoute.

    Le bot lui-même fonctionne en mode « sondage » (aucune adresse publique
    nécessaire), mais un service web Render doit répondre sur $PORT.
    """
    port = int(os.getenv("PORT", "0") or 0)
    if not port:
        return

    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            body = b"telegram bot ok"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):  # silence les logs HTTP
            pass

    try:
        server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    except OSError as exc:
        log.warning("Port %s indisponible (%s) : mode sondage seul", port, exc)
        return

    threading.Thread(target=server.serve_forever, daemon=True).start()
    log.info("Port %s ouvert pour le maintien en vie", port)


def main() -> None:
    os.makedirs(config.WORK_DIR, exist_ok=True)
    _start_health_server()

    if not config.TELEGRAM_TOKEN:
        print("\n⚠️  TELEGRAM_TOKEN manquant dans .env")
        print("   1. Ouvre Telegram et cherche @BotFather")
        print("   2. Envoie /newbot, choisis un nom")
        print("   3. Copie le jeton (123456:ABC...) dans .env : TELEGRAM_TOKEN=...\n")
        return

    poll()


if __name__ == "__main__":
    main()
