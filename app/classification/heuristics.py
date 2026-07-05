import datetime

from app.config import settings
from app.db.models import FileRecord

TEMP_EXTENSIONS = {
    ".tmp", ".temp", ".bak", ".old", ".log", ".cache",
    ".dmp", ".crdownload", ".part", ".swp", "~",
}
TEMP_PATH_SEGMENTS = {"cache", "tmp", "temp", ".thumbnails", ".local/share/Trash"}
DOWNLOAD_PATH_SEGMENTS = {"downloads", "téléchargements"}


def _now() -> datetime.datetime:
    return datetime.datetime.utcnow()


def evaluate(record: FileRecord) -> tuple[str, list[str], float]:
    """Retourne (classification, raisons, risk_score) où risk_score reflète
    la confiance que ce fichier n'est pas nécessaire (0 = à garder, 1 = à supprimer)."""

    reasons: list[str] = []
    score = 0.0
    path_lower = record.path.lower()
    age_days = (_now() - record.mtime).days
    unused_days = (_now() - record.atime).days
    size_mb = record.size_bytes / (1024 * 1024)

    is_temp = record.extension in TEMP_EXTENSIONS or any(seg in path_lower for seg in TEMP_PATH_SEGMENTS)
    is_download_stale = any(seg in path_lower for seg in DOWNLOAD_PATH_SEGMENTS) and unused_days >= settings.stale_download_days
    is_large = size_mb >= settings.large_file_mb
    is_old = age_days >= settings.old_file_days and unused_days >= settings.old_file_days

    if is_temp:
        reasons.append(f"fichier temporaire/cache ({record.extension or 'motif de chemin'})")
        score += 0.5
    if is_download_stale:
        reasons.append(f"téléchargement non ouvert depuis {unused_days} jours")
        score += 0.3
    if is_large:
        reasons.append(f"fichier volumineux ({size_mb:.0f} Mo)")
        score += 0.2
    if is_old:
        reasons.append(f"non modifié/ouvert depuis {age_days} jours")
        score += 0.2

    score = min(score, 1.0)

    if is_temp:
        classification = "temp"
    elif is_download_stale:
        classification = "stale_download"
    elif is_large and is_old:
        classification = "large_old"
    elif is_large:
        classification = "large"
    elif is_old:
        classification = "old"
    else:
        classification = "keep"
        reasons = reasons or ["aucun critère de nettoyage déclenché"]

    return classification, reasons, score
