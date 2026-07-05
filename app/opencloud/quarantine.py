import json
from pathlib import Path

from sqlalchemy.orm import Session

from app.db.models import ActionHistory, FileRecord
from app.opencloud import client as opencloud_client


def quarantine_file(db: Session, record: FileRecord, performed_by: str = "ai") -> str:
    if record.status != "active":
        raise ValueError(f"le fichier n'est pas actif (status={record.status})")

    original_path = Path(record.path)
    relative_name = f"{record.id}__{original_path.name}"
    remote_path = opencloud_client.upload_file(str(original_path), relative_name)
    original_path.unlink()

    record.status = "quarantined"
    db.add(ActionHistory(
        file_record_id=record.id,
        action_type="quarantine",
        performed_by=performed_by,
        details=json.dumps({"original_path": str(original_path), "remote_path": remote_path}),
    ))
    db.commit()
    return remote_path


def restore_from_quarantine(db: Session, record: FileRecord, performed_by: str = "user") -> Path:
    last_quarantine = (
        db.query(ActionHistory)
        .filter(ActionHistory.file_record_id == record.id, ActionHistory.action_type == "quarantine")
        .order_by(ActionHistory.timestamp.desc())
        .first()
    )
    if not last_quarantine:
        raise ValueError("aucune opération de quarantaine trouvée pour ce fichier")

    info = json.loads(last_quarantine.details)
    original_path = Path(info["original_path"])
    original_path.parent.mkdir(parents=True, exist_ok=True)
    opencloud_client.download_file(info["remote_path"], str(original_path))
    opencloud_client.delete_from_quarantine(info["remote_path"])

    record.status = "active"
    db.add(ActionHistory(
        file_record_id=record.id,
        action_type="restore_from_quarantine",
        performed_by=performed_by,
        details=json.dumps({"restored_to": str(original_path)}),
    ))
    db.commit()
    return original_path
