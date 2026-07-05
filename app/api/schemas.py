import datetime

from pydantic import BaseModel


class ScanRequest(BaseModel):
    root_path: str


class ScanRunOut(BaseModel):
    id: int
    root_path: str
    started_at: datetime.datetime
    finished_at: datetime.datetime | None
    files_scanned: int
    total_size_bytes: int

    class Config:
        from_attributes = True


class FileRecordOut(BaseModel):
    id: int
    path: str
    size_bytes: int
    mtime: datetime.datetime
    atime: datetime.datetime
    extension: str
    classification: str
    reasons: str
    risk_score: float
    llm_explanation: str | None
    llm_recommendation: str | None
    status: str

    class Config:
        from_attributes = True


class SuspiciousLinkOut(BaseModel):
    id: int
    source_path: str
    url: str
    domain: str
    risk_score: float
    reasons: str
    status: str
    detected_at: datetime.datetime

    class Config:
        from_attributes = True


class DashboardSummary(BaseModel):
    last_scan: ScanRunOut | None
    total_files_tracked: int
    reclaimable_bytes: int
    reclaimable_by_classification: dict[str, int]
    suspicious_links_count: int
    apt_cache_bytes: int


class SecurityScanRequest(BaseModel):
    root_path: str
    min_risk_score: float = 0.3


class AutoremoveConfirm(BaseModel):
    confirm: bool = False
