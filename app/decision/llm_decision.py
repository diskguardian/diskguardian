import json
from functools import lru_cache

from anthropic import Anthropic
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import FileRecord

SYSTEM_PROMPT = (
    "Tu es le module de décision d'un logiciel de gestion de disque appelé DiskGuardian. "
    "On te donne une liste de fichiers déjà pré-classés par des heuristiques (taille, âge, "
    "doublons, fichiers temporaires). Pour chaque fichier, confirme ou ajuste la recommandation "
    "et rédige une explication courte et compréhensible pour un utilisateur non technique, en "
    "français. Recommandations possibles : \"delete\" (suppression directe vers la corbeille "
    "locale, réversible), \"quarantine\" (déplacer vers OpenCloud en sauvegarde avant suppression "
    "définitive éventuelle), \"keep\" (ne rien faire). Sois prudent : en cas de doute, préfère "
    "\"quarantine\" ou \"keep\" plutôt que \"delete\". "
    "Réponds UNIQUEMENT avec un tableau JSON, sans texte autour, de la forme : "
    '[{"path": "...", "recommendation": "delete|quarantine|keep", "explanation": "..."}]'
)


class LLMNotConfigured(RuntimeError):
    pass


@lru_cache
def _get_client() -> Anthropic:
    if not settings.anthropic_api_key:
        raise LLMNotConfigured(
            "ANTHROPIC_API_KEY n'est pas configurée. Ajoute-la dans .env pour activer le module de décision IA."
        )
    return Anthropic(api_key=settings.anthropic_api_key)


def _build_prompt(records: list[FileRecord]) -> str:
    items = [
        {
            "path": r.path,
            "classification": r.classification,
            "reasons": r.reasons,
            "size_mb": round(r.size_bytes / (1024 * 1024), 2),
            "risk_score": r.risk_score,
        }
        for r in records
    ]
    return "Fichiers à évaluer :\n" + json.dumps(items, ensure_ascii=False, indent=2)


def decide_and_explain(db: Session, scan_run_id: int, top_n: int = 50) -> int:
    if not settings.llm_enabled:
        return 0

    records = (
        db.query(FileRecord)
        .filter(FileRecord.scan_run_id == scan_run_id, FileRecord.status == "active", FileRecord.classification != "keep")
        .order_by(FileRecord.risk_score.desc())
        .limit(top_n)
        .all()
    )
    if not records:
        return 0

    client = _get_client()
    response = client.messages.create(
        model=settings.anthropic_model,
        max_tokens=4096,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": _build_prompt(records)}],
    )

    raw_text = "".join(block.text for block in response.content if block.type == "text")
    decisions = _parse_json_array(raw_text)

    by_path = {r.path: r for r in records}
    updated = 0
    for entry in decisions:
        record = by_path.get(entry.get("path"))
        if not record:
            continue
        record.llm_recommendation = entry.get("recommendation", "keep")
        record.llm_explanation = entry.get("explanation", "")
        updated += 1

    db.commit()
    return updated


def _parse_json_array(raw_text: str) -> list[dict]:
    raw_text = raw_text.strip()
    try:
        return json.loads(raw_text)
    except json.JSONDecodeError:
        start, end = raw_text.find("["), raw_text.rfind("]")
        if start != -1 and end != -1:
            try:
                return json.loads(raw_text[start:end + 1])
            except json.JSONDecodeError:
                return []
        return []
