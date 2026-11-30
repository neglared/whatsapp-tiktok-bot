"""Lecture de la configuration depuis le fichier .env"""
import os

from dotenv import load_dotenv

load_dotenv()

# --- Identifiants Meta (à remplir à l'étape 3) ---
ACCESS_TOKEN = os.getenv("ACCESS_TOKEN", "").strip()
PHONE_NUMBER_ID = os.getenv("PHONE_NUMBER_ID", "").strip()
APP_SECRET = os.getenv("APP_SECRET", "").strip()
APP_ID = os.getenv("APP_ID", "").strip()

# --- Réglages ---
# Mot de passe inventé par nous, à recopier dans Meta lors de la configuration du webhook.
VERIFY_TOKEN = os.getenv("VERIFY_TOKEN", "").strip()
API_VERSION = os.getenv("API_VERSION", "v23.0").strip()
PORT = int(os.getenv("PORT", "8000"))

# Taille maximale d'une vidéo acceptée par WhatsApp (16 Mo officiellement).
MAX_MB = int(os.getenv("MAX_MB", "16"))
# On garde une petite marge de sécurité sous la limite.
MAX_MB_SAFE = max(1, MAX_MB - 1)

# Dossier temporaire de travail.
WORK_DIR = os.getenv("WORK_DIR", "work")

# --- Limites pour rester dans les 1 000 messages gratuits par mois ---
# Nombre maximum de messages envoyes par jour. 0 = aucune limite.
DAILY_LIMIT = int(os.getenv("DAILY_LIMIT", "0"))
# Plafond mensuel : 1 000 = tout le quota gratuit de Meta.
MONTHLY_LIMIT = int(os.getenv("MONTHLY_LIMIT", "1000"))
# Anti-spam : messages acceptes par personne et par heure (invisible en usage normal).
RATE_PER_HOUR = int(os.getenv("RATE_PER_HOUR", "20"))
# Si le traitement depasse ce nombre de secondes, on previent le client.
# 0 = jamais (economise les messages).
SLOW_ACK_SECONDS = int(os.getenv("SLOW_ACK_SECONDS", "25"))
# Fichier ou le compteur est sauvegarde.
QUOTA_FILE = os.getenv("QUOTA_FILE", os.path.join(WORK_DIR, "quota.json"))

# Mode economie : un seul message par demande (la video, sans message d'attente).
SINGLE_MESSAGE = os.getenv("SINGLE_MESSAGE", "1").strip() not in ("0", "false", "no")

# Duree de mise en cache d'une video deja envoyee (evite de la retraiter).
MEDIA_CACHE_MINUTES = int(os.getenv("MEDIA_CACHE_MINUTES", "720"))

# --- Telegram (alternative gratuite, sans carte bancaire) ---
# Jeton fourni par @BotFather. Laisse vide pour desactiver ce mode.
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "").strip()
# Telegram accepte les fichiers jusqu'a 50 Mo.
TELEGRAM_MAX_MB = int(os.getenv("TELEGRAM_MAX_MB", "48"))

# Lien de la chaine WhatsApp (annonces). Envoyé une seule fois à chaque nouveau client.
CHANNEL_URL = os.getenv("CHANNEL_URL", "").strip()

# Numéro du propriétaire : seul lui peut lancer une annonce ou un message d'absence.
OWNER_NUMBER = os.getenv("OWNER_NUMBER", "50949097506").strip().lstrip("+")

# Fichier des clients (parrainage, inscrits aux annonces, absence).
CLIENTS_FILE = os.getenv("CLIENTS_FILE", os.path.join(WORK_DIR, "clients.json"))


def check_config() -> list[str]:
    """Retourne la liste des réglages manquants."""
    missing = []
    if not ACCESS_TOKEN:
        missing.append("ACCESS_TOKEN")
    if not PHONE_NUMBER_ID:
        missing.append("PHONE_NUMBER_ID")
    return missing
