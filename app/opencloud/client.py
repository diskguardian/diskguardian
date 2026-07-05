"""Client de quarantaine/sauvegarde vers une instance OpenCloud (compatible WebDAV).

Aucune instance n'est connectée par défaut : ce module ne fait rien tant que
OPENCLOUD_ENABLED / OPENCLOUD_URL / OPENCLOUD_USERNAME / OPENCLOUD_PASSWORD ne
sont pas renseignés (dans .env). Il fournit une interface prête à l'emploi
pour la suite : uploader un fichier en quarantaine avant suppression
définitive, le restaurer, ou le purger de la quarantaine distante.
"""

import httpx

from app.config import settings


class OpenCloudNotConfigured(RuntimeError):
    pass


def is_configured() -> bool:
    return bool(
        settings.opencloud_enabled
        and settings.opencloud_url
        and settings.opencloud_username
        and settings.opencloud_password
    )


def _client() -> httpx.Client:
    if not is_configured():
        raise OpenCloudNotConfigured(
            "OpenCloud n'est pas configuré. Renseigne OPENCLOUD_URL, OPENCLOUD_USERNAME, "
            "OPENCLOUD_PASSWORD et mets OPENCLOUD_ENABLED=true dans .env."
        )
    return httpx.Client(
        base_url=settings.opencloud_url.rstrip("/"),
        auth=(settings.opencloud_username, settings.opencloud_password),
        timeout=30.0,
    )


def _remote_path(relative_name: str) -> str:
    return f"{settings.opencloud_quarantine_path.strip('/')}/{relative_name.lstrip('/')}"


def ensure_quarantine_folder() -> None:
    with _client() as client:
        client.request("MKCOL", f"/{settings.opencloud_quarantine_path.strip('/')}")


def upload_file(local_path: str, relative_name: str) -> str:
    ensure_quarantine_folder()
    remote_path = _remote_path(relative_name)
    with _client() as client, open(local_path, "rb") as f:
        response = client.put(f"/{remote_path}", content=f.read())
        response.raise_for_status()
    return remote_path


def download_file(remote_path: str, local_destination: str) -> None:
    with _client() as client:
        response = client.get(f"/{remote_path}")
        response.raise_for_status()
        with open(local_destination, "wb") as f:
            f.write(response.content)


def delete_from_quarantine(remote_path: str) -> None:
    with _client() as client:
        response = client.delete(f"/{remote_path}")
        if response.status_code not in (200, 204, 404):
            response.raise_for_status()
