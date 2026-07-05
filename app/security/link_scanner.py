import re
from pathlib import Path
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import SuspiciousLink

URL_RE = re.compile(r"https?://[^\s\"'<>\)\]]+", re.IGNORECASE)
IP_HOST_RE = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")
SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "is.gd", "ow.ly", "cutt.ly"}
SCANNABLE_EXTENSIONS = {".html", ".htm", ".txt", ".url", ".json", ".md", ".csv"}

MAX_FILE_BYTES = 5 * 1024 * 1024  # 5 Mo — on ne lit pas de trop gros fichiers pour chercher des liens


def _load_blocklist() -> set[str]:
    path = Path(settings.blocklist_path)
    if not path.exists():
        return set()
    domains = set()
    for line in path.read_text(errors="ignore").splitlines():
        line = line.strip().lower()
        if line and not line.startswith("#"):
            domains.add(line)
    return domains


def analyze_url(url: str, blocklist: set[str] | None = None) -> tuple[float, list[str], str]:
    blocklist = blocklist if blocklist is not None else _load_blocklist()
    reasons: list[str] = []
    score = 0.0

    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    suspicious_tlds = {t.strip().lower() for t in settings.suspicious_tlds.split(",") if t.strip()}
    tld = host.rsplit(".", 1)[-1] if "." in host else ""

    if host in blocklist:
        reasons.append("domaine présent dans la liste noire locale")
        score += 0.9
    if IP_HOST_RE.match(host):
        reasons.append("adresse IP brute utilisée comme hôte")
        score += 0.4
    if host.startswith("xn--") or ".xn--" in host:
        reasons.append("domaine punycode (risque d'homographe)")
        score += 0.4
    if tld in suspicious_tlds:
        reasons.append(f"extension de domaine à risque (.{tld})")
        score += 0.3
    if host in SHORTENERS:
        reasons.append("raccourcisseur d'URL (destination masquée)")
        score += 0.2
    if parsed.scheme != "https":
        reasons.append("connexion non chiffrée (http)")
        score += 0.1
    if host.count("-") >= 3 or host.count(".") >= 4:
        reasons.append("nom de domaine anormalement complexe")
        score += 0.2

    score = min(score, 1.0)
    return score, reasons, host


def scan_paths_for_links(db: Session, root_path: str, min_risk_score: float = 0.3) -> int:
    root = Path(root_path).expanduser().resolve()
    blocklist = _load_blocklist()
    flagged = 0

    for file_path in root.rglob("*"):
        if not file_path.is_file() or file_path.suffix.lower() not in SCANNABLE_EXTENSIONS:
            continue
        try:
            if file_path.stat().st_size > MAX_FILE_BYTES:
                continue
            text = file_path.read_text(errors="ignore")
        except OSError:
            continue

        for url in set(URL_RE.findall(text)):
            score, reasons, host = analyze_url(url, blocklist)
            if score >= min_risk_score:
                exists = db.query(SuspiciousLink).filter(
                    SuspiciousLink.source_path == str(file_path),
                    SuspiciousLink.url == url,
                ).one_or_none()
                if not exists:
                    db.add(SuspiciousLink(
                        source_path=str(file_path),
                        url=url,
                        domain=host,
                        risk_score=score,
                        reasons="; ".join(reasons),
                    ))
                    flagged += 1

    db.commit()
    return flagged
