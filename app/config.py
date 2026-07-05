from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "DiskGuardian"

    # Répertoires par défaut à scanner (modifiable via l'UI ou l'API)
    default_scan_roots: str = str(Path.home())

    # Base de données locale (métadonnées + historique)
    database_url: str = f"sqlite:///{DATA_DIR / 'diskguardian.db'}"

    # Corbeille locale réversible
    trash_dir: Path = DATA_DIR / "trash"

    # Seuils de classification heuristique
    large_file_mb: float = 500.0
    old_file_days: int = 180
    stale_download_days: int = 30

    # Sécurité (liens suspects)
    suspicious_tlds: str = "zip,mov,xyz,top,click,gq,tk,cf,ml,ga"
    blocklist_path: Path = BASE_DIR / "app" / "security" / "domain_blocklist.txt"

    # Décision IA (Claude API)
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-sonnet-5"
    llm_enabled: bool = True

    # OpenCloud (quarantaine / sauvegarde) — WebDAV, non connecté par défaut
    opencloud_url: str | None = None
    opencloud_username: str | None = None
    opencloud_password: str | None = None
    opencloud_quarantine_path: str = "/DiskGuardian-Quarantine"
    opencloud_enabled: bool = False


settings = Settings()

DATA_DIR.mkdir(parents=True, exist_ok=True)
settings.trash_dir.mkdir(parents=True, exist_ok=True)
