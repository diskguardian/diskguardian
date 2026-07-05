from collections import defaultdict

from sqlalchemy.orm import Session

from app.classification.heuristics import evaluate
from app.classification.ml_hook import classify_with_ml
from app.db.models import FileRecord


def classify_scan(db: Session, scan_run_id: int) -> int:
    records = db.query(FileRecord).filter(
        FileRecord.scan_run_id == scan_run_id,
        FileRecord.status == "active",
    ).all()

    for record in records:
        ml_result = classify_with_ml(record)
        if ml_result is not None:
            classification, confidence = ml_result
            record.classification = classification
            record.risk_score = confidence
            record.reasons = "modèle ML"
        else:
            classification, reasons, score = evaluate(record)
            record.classification = classification
            record.risk_score = score
            record.reasons = "; ".join(reasons)

    _flag_duplicates(db, records)
    db.commit()
    return len(records)


def _flag_duplicates(db: Session, records: list[FileRecord]) -> None:
    groups: dict[tuple[str, int], list[FileRecord]] = defaultdict(list)
    for record in records:
        if record.content_hash:
            groups[(record.content_hash, record.size_bytes)].append(record)

    for group in groups.values():
        if len(group) < 2:
            continue
        group.sort(key=lambda r: r.mtime, reverse=True)
        for duplicate in group[1:]:
            duplicate.classification = "duplicate"
            duplicate.reasons = f"doublon de {group[0].path}"
            duplicate.risk_score = max(duplicate.risk_score, 0.6)
