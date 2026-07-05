"""Point d'extension pour un futur modèle ML de classification.

Aujourd'hui la classification repose uniquement sur des heuristiques
(app/classification/heuristics.py). Cette fonction est déjà appelée dans le
pipeline (voir classifier.py) pour qu'un modèle entraîné puisse être branché
plus tard sans modifier l'orchestration : il suffira de lui faire retourner
un tuple (classification, confidence) au lieu de None.
"""

from app.db.models import FileRecord


def classify_with_ml(record: FileRecord) -> tuple[str, float] | None:
    return None
