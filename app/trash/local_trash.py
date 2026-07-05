import json
import shutil
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import ActionHistory, FileRecord


def _trash_destination(record: FileRecord) -> Path:
    original = Path(record.path)
    return settings.trash_dir / f"{record.id}__{original.name}"


def trash_file(db: Session, record: FileRecord, performed_by: str = "ai") -> Path:
    if record.status != "active":
        raise ValueError(f"le fichier n'est pas actif (status={record.status})")

    original_path = Path(record.path)
    destination = _trash_destination(record)
    shutil.move(str(original_path), str(destination))

    record.status = "trashed"
    db.add(ActionHistory(
        file_record_id=record.id,
        action_type="trash",
        performed_by=performed_by,
        details=json.dumps({"original_path": str(original_path), "trashed_path": str(destination)}),
    ))
    db.commit()
    return destination


def restore_file(db: Session, record: FileRecord, performed_by: str = "user") -> Path:
    last_trash = (
        db.query(ActionHistory)
        .filter(ActionHistory.file_record_id == record.id, ActionHistory.action_type == "trash")
        .order_by(ActionHistory.timestamp.desc())
        .first()
    )
    if not last_trash:
        raise ValueError("aucune opération de mise en corbeille trouvée pour ce fichier")

    info = json.loads(last_trash.details)
    trashed_path = Path(info["trashed_path"])
    original_path = Path(info["original_path"])
    original_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(trashed_path), str(original_path))

    record.status = "active"
    db.add(ActionHistory(
        file_record_id=record.id,
        action_type="restore",
        performed_by=performed_by,
        details=json.dumps({"restored_to": str(original_path)}),
    ))
    db.commit()
    return original_path


def delete_permanently(db: Session, record: FileRecord, performed_by: str = "user") -> None:
    if record.status == "trashed":
        destination = _trash_destination(record)
        destination.unlink(missing_ok=True)
    elif record.status == "active":
        Path(record.path).unlink(missing_ok=True)

    record.status = "deleted"
    db.add(ActionHistory(
        file_record_id=record.id,
        action_type="delete_permanent",
        performed_by=performed_by,
        details="",
    ))
    db.commit()
