import datetime
import hashlib
import os
from pathlib import Path

from sqlalchemy.orm import Session

from app.db.models import FileRecord, ScanRun

DEFAULT_EXCLUDED_DIRS = {
    ".git", "venv", ".venv", "node_modules", "__pycache__",
    "site-packages", ".cache", "snap",
}

HASH_SAMPLE_BYTES = 1024 * 1024  # 1 Mo — suffisant pour repérer des doublons sans tout relire


def _partial_hash(path: Path, size: int) -> str | None:
    try:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            h.update(f.read(HASH_SAMPLE_BYTES))
        h.update(str(size).encode())
        return h.hexdigest()
    except OSError:
        return None


def scan_directory(
    db: Session,
    root_path: str,
    exclude_dirs: set[str] | None = None,
) -> ScanRun:
    root = Path(root_path).expanduser().resolve()
    excluded = DEFAULT_EXCLUDED_DIRS | (exclude_dirs or set())

    run = ScanRun(root_path=str(root))
    db.add(run)
    db.flush()

    files_scanned = 0
    total_size = 0

    for dirpath, dirnames, filenames in os.walk(root, topdown=True, onerror=lambda e: None):
        dirnames[:] = [d for d in dirnames if d not in excluded and not d.startswith(".")]

        for filename in filenames:
            file_path = Path(dirpath) / filename
            try:
                st = file_path.stat(follow_symlinks=False)
            except OSError:
                continue
            if not file_path.is_file():
                continue

            size = st.st_size
            mtime = datetime.datetime.utcfromtimestamp(st.st_mtime)
            atime = datetime.datetime.utcfromtimestamp(st.st_atime)
            content_hash = _partial_hash(file_path, size) if size > 0 else None

            existing = db.query(FileRecord).filter(FileRecord.path == str(file_path)).one_or_none()
            if existing:
                existing.scan_run_id = run.id
                existing.size_bytes = size
                existing.mtime = mtime
                existing.atime = atime
                existing.extension = file_path.suffix.lower()
                existing.content_hash = content_hash
                existing.status = "active"
            else:
                db.add(FileRecord(
                    scan_run_id=run.id,
                    path=str(file_path),
                    size_bytes=size,
                    mtime=mtime,
                    atime=atime,
                    extension=file_path.suffix.lower(),
                    content_hash=content_hash,
                ))

            files_scanned += 1
            total_size += size

    run.finished_at = datetime.datetime.utcnow()
    run.files_scanned = files_scanned
    run.total_size_bytes = total_size
    db.commit()
    db.refresh(run)
    return run
