from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.schemas import (
    AutoremoveConfirm,
    DashboardSummary,
    FileRecordOut,
    ScanRequest,
    ScanRunOut,
    SecurityScanRequest,
    SuspiciousLinkOut,
)
from app.classification.classifier import classify_scan
from app.db.database import get_db
from app.db.models import FileRecord, ScanRun, SuspiciousLink
from app.decision.llm_decision import LLMNotConfigured, decide_and_explain
from app.opencloud import quarantine as opencloud_quarantine
from app.opencloud.client import OpenCloudNotConfigured
from app.os_integration import ubuntu
from app.os_integration.ubuntu import CommandUnavailable
from app.scanner.scanner import scan_directory
from app.security.link_scanner import scan_paths_for_links
from app.trash import local_trash

router = APIRouter(prefix="/api")


def _get_file_or_404(db: Session, file_id: int) -> FileRecord:
    record = db.get(FileRecord, file_id)
    if not record:
        raise HTTPException(status_code=404, detail="Fichier introuvable")
    return record


# ---------- Scan ----------

@router.post("/scan", response_model=ScanRunOut)
def run_scan(payload: ScanRequest, db: Session = Depends(get_db)):
    run = scan_directory(db, payload.root_path)
    classify_scan(db, run.id)
    return run


@router.get("/scans", response_model=list[ScanRunOut])
def list_scans(db: Session = Depends(get_db)):
    return db.query(ScanRun).order_by(ScanRun.started_at.desc()).limit(20).all()


# ---------- Fichiers ----------

@router.get("/files", response_model=list[FileRecordOut])
def list_files(
    scan_run_id: int | None = None,
    classification: str | None = None,
    status: str | None = "active",
    limit: int = 200,
    db: Session = Depends(get_db),
):
    query = db.query(FileRecord)
    if scan_run_id is not None:
        query = query.filter(FileRecord.scan_run_id == scan_run_id)
    if classification is not None:
        query = query.filter(FileRecord.classification == classification)
    if status is not None:
        query = query.filter(FileRecord.status == status)
    return query.order_by(FileRecord.risk_score.desc()).limit(limit).all()


@router.post("/files/{file_id}/trash", response_model=FileRecordOut)
def trash_file(file_id: int, db: Session = Depends(get_db)):
    record = _get_file_or_404(db, file_id)
    try:
        local_trash.trash_file(db, record, performed_by="user")
    except (ValueError, OSError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return record


@router.post("/files/{file_id}/restore", response_model=FileRecordOut)
def restore_file(file_id: int, db: Session = Depends(get_db)):
    record = _get_file_or_404(db, file_id)
    try:
        local_trash.restore_file(db, record)
    except (ValueError, OSError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return record


@router.post("/files/{file_id}/delete-permanent", response_model=FileRecordOut)
def delete_permanent(file_id: int, db: Session = Depends(get_db)):
    record = _get_file_or_404(db, file_id)
    try:
        local_trash.delete_permanently(db, record)
    except (ValueError, OSError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return record


@router.post("/files/{file_id}/quarantine", response_model=FileRecordOut)
def quarantine_file(file_id: int, db: Session = Depends(get_db)):
    record = _get_file_or_404(db, file_id)
    try:
        opencloud_quarantine.quarantine_file(db, record, performed_by="user")
    except OpenCloudNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except (ValueError, OSError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return record


@router.post("/files/{file_id}/restore-quarantine", response_model=FileRecordOut)
def restore_quarantine(file_id: int, db: Session = Depends(get_db)):
    record = _get_file_or_404(db, file_id)
    try:
        opencloud_quarantine.restore_from_quarantine(db, record)
    except OpenCloudNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except (ValueError, OSError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return record


# ---------- Décision IA ----------

@router.post("/scans/{scan_run_id}/explain")
def explain_scan(scan_run_id: int, top_n: int = 50, db: Session = Depends(get_db)):
    try:
        updated = decide_and_explain(db, scan_run_id, top_n=top_n)
    except LLMNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"updated": updated}


# ---------- Sécurité ----------

@router.post("/security/scan")
def run_security_scan(payload: SecurityScanRequest, db: Session = Depends(get_db)):
    flagged = scan_paths_for_links(db, payload.root_path, min_risk_score=payload.min_risk_score)
    return {"flagged": flagged}


@router.get("/security/links", response_model=list[SuspiciousLinkOut])
def list_suspicious_links(status: str | None = "flagged", db: Session = Depends(get_db)):
    query = db.query(SuspiciousLink)
    if status is not None:
        query = query.filter(SuspiciousLink.status == status)
    return query.order_by(SuspiciousLink.risk_score.desc()).all()


@router.post("/security/links/{link_id}/ignore", response_model=SuspiciousLinkOut)
def ignore_link(link_id: int, db: Session = Depends(get_db)):
    link = db.get(SuspiciousLink, link_id)
    if not link:
        raise HTTPException(status_code=404, detail="Lien introuvable")
    link.status = "ignored"
    db.commit()
    return link


# ---------- Système (Ubuntu / apt) ----------

@router.get("/system/apt/autoremove-preview")
def apt_autoremove_preview():
    try:
        return ubuntu.list_autoremovable_packages()
    except CommandUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/system/apt/autoremove")
def apt_autoremove(payload: AutoremoveConfirm):
    if not payload.confirm:
        raise HTTPException(status_code=400, detail="Confirmation requise (confirm=true).")
    try:
        output = ubuntu.run_autoremove()
    except CommandUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"output": output}


@router.get("/system/apt/cache-size")
def apt_cache_size():
    return {"bytes": ubuntu.apt_cache_size_bytes()}


# ---------- Dashboard ----------

@router.get("/dashboard/summary", response_model=DashboardSummary)
def dashboard_summary(db: Session = Depends(get_db)):
    last_scan = db.query(ScanRun).order_by(ScanRun.started_at.desc()).first()
    total_files_tracked = db.query(func.count(FileRecord.id)).filter(FileRecord.status == "active").scalar() or 0

    reclaimable_rows = (
        db.query(FileRecord.classification, func.sum(FileRecord.size_bytes))
        .filter(FileRecord.status == "active", FileRecord.classification != "keep")
        .group_by(FileRecord.classification)
        .all()
    )
    reclaimable_by_classification = {classification: int(total) for classification, total in reclaimable_rows}
    reclaimable_bytes = sum(reclaimable_by_classification.values())

    suspicious_links_count = db.query(func.count(SuspiciousLink.id)).filter(SuspiciousLink.status == "flagged").scalar() or 0

    return DashboardSummary(
        last_scan=last_scan,
        total_files_tracked=total_files_tracked,
        reclaimable_bytes=reclaimable_bytes,
        reclaimable_by_classification=reclaimable_by_classification,
        suspicious_links_count=suspicious_links_count,
        apt_cache_bytes=ubuntu.apt_cache_size_bytes(),
    )
