"""Intégration avec les outils natifs d'Ubuntu.

- Corbeille native (spec freedesktop.org via `gio trash`) : au lieu de notre
  corbeille locale interne, permet d'envoyer un fichier vers LA corbeille
  système (visible dans Nautilus/Fichiers), donc restaurable par l'utilisateur
  avec les outils habituels.
- apt/dpkg : détection des paquets orphelins et du cache apt à nettoyer.
  Toutes les opérations destructrices sont exposées en mode "dry-run" par
  défaut ; l'exécution réelle nécessite une confirmation explicite et les
  droits root (sudo), volontairement non automatisés ici.
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

_ENGLISH_ENV = {**os.environ, "LANG": "C", "LC_ALL": "C"}


class CommandUnavailable(RuntimeError):
    pass


def send_to_native_trash(path: str) -> None:
    if shutil.which("gio"):
        subprocess.run(["gio", "trash", path], check=True, capture_output=True, text=True)
        return
    raise CommandUnavailable("`gio` est introuvable : la corbeille native GNOME n'est pas disponible.")


def apt_cache_size_bytes() -> int:
    cache_dir = Path("/var/cache/apt/archives")
    if not cache_dir.exists():
        return 0
    return sum(f.stat().st_size for f in cache_dir.glob("*.deb") if f.is_file())


def list_autoremovable_packages() -> dict:
    """Simule `apt-get autoremove` (dry-run) et retourne les paquets concernés
    ainsi que l'espace disque estimé libéré, sans rien supprimer."""
    if not shutil.which("apt-get"):
        raise CommandUnavailable("`apt-get` est introuvable (ce module cible Ubuntu/Debian).")

    result = subprocess.run(
        ["apt-get", "-s", "autoremove"],
        capture_output=True, text=True, check=False, env=_ENGLISH_ENV,
    )
    output = result.stdout

    packages: list[str] = []
    in_block = False
    for line in output.splitlines():
        if line.startswith("The following packages will be REMOVED"):
            in_block = True
            continue
        if in_block:
            if line.startswith(" "):
                packages.extend(line.split())
            else:
                in_block = False

    freed_match = re.search(r"After this operation, ([\d.,]+ \w+) disk space will be freed", output)
    freed_estimate = freed_match.group(1) if freed_match else None

    return {"packages": packages, "estimated_space_freed": freed_estimate, "raw_output": output}


def run_autoremove() -> str:
    """Exécute réellement `apt-get autoremove -y`. Nécessite les droits root ;
    à n'appeler qu'après confirmation explicite de l'utilisateur côté API/UI."""
    if not shutil.which("apt-get"):
        raise CommandUnavailable("`apt-get` est introuvable (ce module cible Ubuntu/Debian).")
    result = subprocess.run(
        ["sudo", "-n", "apt-get", "autoremove", "-y"],
        capture_output=True, text=True, check=True,
    )
    return result.stdout


def clean_apt_cache() -> str:
    """Exécute réellement `apt-get clean`. Nécessite les droits root."""
    if not shutil.which("apt-get"):
        raise CommandUnavailable("`apt-get` est introuvable (ce module cible Ubuntu/Debian).")
    result = subprocess.run(
        ["sudo", "-n", "apt-get", "clean"],
        capture_output=True, text=True, check=True,
    )
    return result.stdout
