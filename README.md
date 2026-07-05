# DiskGuardian

IA locale de gestion de disque : elle scanne le disque, repère les fichiers
inutiles (temporaires, doublons, obsolètes, volumineux), détecte les liens
suspects présents dans les fichiers, explique ses recommandations via un LLM
(Claude) et permet d'agir — suppression réversible, quarantaine sur
OpenCloud, ou nettoyage natif Ubuntu (apt/dpkg, corbeille système).

## Architecture

```
Dashboard web (HTML/JS)  →  API FastAPI (orchestrateur)
                                  ├── scanner        (tailles/dates)
                                  ├── classification (heuristiques + point d'entrée ML)
                                  ├── security       (liens suspects)
                                  ├── decision       (explications + LLM Claude)
                                  ├── db             (métadonnées + historique, SQLite)
                                  ├── trash          (corbeille locale réversible)
                                  ├── opencloud      (quarantaine/sauvegarde WebDAV)
                                  └── os_integration (corbeille native Ubuntu, apt/dpkg)
```

## Installation

```bash
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # puis renseigner ANTHROPIC_API_KEY et, si besoin, OpenCloud
```

## Lancer le serveur

```bash
source venv/bin/activate
uvicorn app.main:app --reload
```

Dashboard disponible sur http://127.0.0.1:8000

## Notes

- La base SQLite et la corbeille locale sont créées dans `data/` (ignoré par git).
- Le module OpenCloud reste inactif tant que `OPENCLOUD_ENABLED=false` (par défaut) :
  aucune connexion n'est tentée.
- Les actions apt (`autoremove`, `clean`) nécessitent des droits sudo et ne sont
  jamais exécutées automatiquement sans confirmation explicite côté API.
