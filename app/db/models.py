import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def utcnow() -> datetime.datetime:
    return datetime.datetime.utcnow()


class ScanRun(Base):
    __tablename__ = "scan_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    root_path: Mapped[str] = mapped_column(String, nullable=False)
    started_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=utcnow)
    finished_at: Mapped[datetime.datetime | None] = mapped_column(DateTime, nullable=True)
    files_scanned: Mapped[int] = mapped_column(Integer, default=0)
    total_size_bytes: Mapped[int] = mapped_column(Integer, default=0)

    files: Mapped[list["FileRecord"]] = relationship(back_populates="scan_run")


class FileRecord(Base):
    __tablename__ = "file_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scan_run_id: Mapped[int] = mapped_column(ForeignKey("scan_runs.id"))
    path: Mapped[str] = mapped_column(String, unique=True, index=True)
    size_bytes: Mapped[int] = mapped_column(Integer)
    mtime: Mapped[datetime.datetime] = mapped_column(DateTime)
    atime: Mapped[datetime.datetime] = mapped_column(DateTime)
    extension: Mapped[str] = mapped_column(String, default="")
    content_hash: Mapped[str | None] = mapped_column(String, nullable=True, index=True)

    classification: Mapped[str] = mapped_column(String, default="keep")
    reasons: Mapped[str] = mapped_column(Text, default="")
    risk_score: Mapped[float] = mapped_column(Float, default=0.0)

    llm_explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    llm_recommendation: Mapped[str | None] = mapped_column(String, nullable=True)

    status: Mapped[str] = mapped_column(String, default="active")
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    scan_run: Mapped["ScanRun"] = relationship(back_populates="files")
    actions: Mapped[list["ActionHistory"]] = relationship(back_populates="file_record")


class SuspiciousLink(Base):
    __tablename__ = "suspicious_links"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_path: Mapped[str] = mapped_column(String)
    url: Mapped[str] = mapped_column(String)
    domain: Mapped[str] = mapped_column(String, index=True)
    risk_score: Mapped[float] = mapped_column(Float, default=0.0)
    reasons: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String, default="flagged")
    detected_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=utcnow)


class ActionHistory(Base):
    __tablename__ = "action_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    file_record_id: Mapped[int | None] = mapped_column(ForeignKey("file_records.id"), nullable=True)
    action_type: Mapped[str] = mapped_column(String)
    performed_by: Mapped[str] = mapped_column(String, default="ai")
    details: Mapped[str] = mapped_column(Text, default="")
    timestamp: Mapped[datetime.datetime] = mapped_column(DateTime, default=utcnow)

    file_record: Mapped["FileRecord | None"] = relationship(back_populates="actions")
