# Qalam Analytics — Backend

Outil de gestion multi-clients pour l'agence QALAM SOFTWARE. Initialement conçu comme un dashboard interne, le projet a pivoté (V4) pour centraliser les données de trafic (GA4) et d'hébergement (GoDaddy, Hostinger) de multiples clients de l'agence.

Ce document sert de point d'entrée pour tout développeur rejoignant le projet.

---

## 1. Contexte du projet (Pivot V4)

- **Objectif** : Offrir une plateforme centralisée permettant de gérer les clients de l'agence, leurs sites web, et leurs données d'analytics et d'hébergement.
- **Sources de données** : 
  - Google Analytics 4 (OAuth par client).
  - Fournisseurs d'hébergement/noms de domaine (GoDaddy, Hostinger via tokens d'API).
- **Périmètre** : 
  - Création et gestion de comptes Clients.
  - Chaque client peut avoir plusieurs sites et connecter ses propres comptes Google (GA4) et d'hébergement.
  - Vue d'ensemble du trafic, tendances, santé des sites, ainsi que le statut des noms de domaine (renouvellements).
- **Hors scope actuel** : Gestion de rôles/permissions différenciées (uniquement un compte administrateur unique), intégration automatisée Nindohost.

---

## 2. Architecture

Le backend suit une architecture en 4 couches :

```
GA4 Data API  →  Ingestion  →  PostgreSQL (raw)  →  Traitement (agrégation)  →  PostgreSQL (marts)  →  API REST (FastAPI)  →  Dashboard
```

1. **Ingestion** — Récupération planifiée des données GA4 pour chaque site (7 propriétés), normalisation avant écriture en base.
2. **Stockage** — PostgreSQL. Tables brutes (`raw_*`) séparées des tables agrégées (`agg_*` / marts) pour éviter de recalculer à chaque requête.
3. **Traitement** — Agrégations avec Pandas/Polars : trafic par période, tendances, sources d'acquisition, pages populaires.
4. **Exposition** — API REST FastAPI, consommée par le dashboard (couche de visualisation à définir).

---

## 3. Stack technique

| Composant | Technologie |
|---|---|
| Langage / Framework API | Python 3.11+ / FastAPI |
| Base de données | PostgreSQL |
| ORM | SQLAlchemy |
| Migrations | Alembic |
| Traitement des données | Pandas / Polars |
| Tâches planifiées | APScheduler (ou Celery si la charge le justifie) |
| Validation des données | Pydantic |
| Tests | Pytest |

---

## 4. Structure du projet

```
backend/
├── app/
│   ├── main.py                 # Point d'entrée FastAPI
│   ├── core/
│   │   ├── config.py            # Configuration (variables d'environnement)
│   │   └── security.py          # Logique d'authentification (stub actuellement)
│   ├── api/
│   │   └── v1/
│   │       ├── routers/
│   │       │   ├── overview.py  # Endpoints vue d'ensemble
│   │       │   └── sites.py     # Endpoints détail par site
│   │       └── dependencies.py  # Dépendances communes (dont get_current_user)
│   ├── models/                  # Modèles SQLAlchemy (Client, Site, Domain, GoogleAccount...)
│   ├── schemas/                 # Schémas Pydantic (validation entrée/sortie API)
│   ├── services/
│   │   ├── ga4_client.py        # Client d'appel à l'API GA4 (via OAuth)
│   │   └── aggregation.py       # Logique de calcul des indicateurs
│   ├── db/
│   │   ├── session.py           # Connexion PostgreSQL
│   │   ├── base.py
│   │   └── base_class.py        # Déclaration DeclarativeBase
│   └── tasks/
│       └── ingestion.py         # Jobs planifiés de récupération GA4
├── tests/
├── alembic/                     # Migrations de base de données
├── .env.example
├── requirements.txt
└── README.md
```

---

## 5. Installation et démarrage

```bash
# 1. Cloner le dépôt et se placer dans le dossier backend
cd backend

# 2. Créer un environnement virtuel
python -m venv venv
source venv/bin/activate  # Windows : venv\Scripts\activate

# 3. Installer les dépendances
pip install -r requirements.txt

# 4. Copier le fichier d'exemple d'environnement et le compléter
cp .env.example .env

# 5. Appliquer les migrations
alembic upgrade head

# 6. Lancer le serveur de développement
uvicorn app.main:app --reload
```

L'API est ensuite accessible sur `http://localhost:8000`, avec la documentation interactive générée automatiquement sur `http://localhost:8000/docs`.

---

## 6. Variables d'environnement

| Variable | Description |
|---|---|
| `DATABASE_URL` | URL de connexion PostgreSQL |
| `GA4_SERVICE_ACCOUNT_PATH` | Chemin vers le fichier de clé du compte de service Google |
| `GA4_PROPERTY_IDS` | Mapping site → identifiant de propriété GA4 |
| `AUTH_ENABLED` | `true`/`false` — active ou non la vérification d'authentification (voir section 8) |
| `ENVIRONMENT` | `development` / `production` |

**Ne jamais committer le fichier `.env` ni la clé de compte de service GA4.** Ils doivent rester listés dans `.gitignore`.

---

## 7. Modèle de données (aperçu)

Le modèle a été étendu pour le pivot multi-clients (Cahier des charges V4) :
- `clients` — Gère les différents clients de l'agence.
- `sites` — Sites web associés à un client (nom, URL, identifiant GA4).
- `google_accounts` — Connexions OAuth GA4 (par client, avec tokens chiffrés).
- `hosting_accounts` — Connexions aux hébergeurs (GoDaddy, Hostinger) avec tokens API chiffrés.
- `domains` — Noms de domaine liés aux comptes d'hébergement.
- `metrics_snapshots` & `page_metrics` — Historiques et statistiques de trafic récupérés via GA4.

---

## 8. Sécurité

### 8.1 Authentification et Coffre-fort de tokens

Un compte administrateur unique gère la plateforme (l'authentification simple a été validée par Ayoub). 
Le stub `Depends(get_current_user)` déjà en place doit être complété avec une vérification réelle (JWT ou session).

**Coffre-fort d'identifiants (sensible)** :
- La plateforme stocke des accès à des comptes tiers (OAuth Google, tokens GoDaddy/Hostinger).
- **Chiffrement au repos obligatoire** : tous les tokens et identifiants doivent être chiffrés (via le module `app.core.crypto` avec une clé secrète stockée hors du code).
- **Jamais de logs** contenant un token, même en debug.
- **Révocation possible** : chaque connexion (Google ou manuelle) doit pouvoir être désactivée/supprimée depuis l'interface admin.
- **Principe du moindre privilège** : pour Google, exiger uniquement les accès en lecture seule à GA4.

### 8.2 Bonnes pratiques à respecter

- **Secrets** : toutes les clés (base de données, compte de service GA4) doivent passer par des variables d'environnement, jamais en dur dans le code.
- **Validation des entrées** : toute donnée entrante (paramètres de requête, corps de requête) doit être validée via des schémas Pydantic — ne jamais faire confiance à une entrée utilisateur brute.
- **Requêtes SQL** : toujours passer par l'ORM (SQLAlchemy) ou des requêtes paramétrées — jamais de concaténation de chaînes pour construire du SQL.
- **CORS** : restreindre les origines autorisées à celles du dashboard, ne pas laisser `*` en production.
- **HTTPS** : obligatoire dès que la plateforme est déployée au-delà d'un usage local.
- **Principe du moindre privilège** : le compte de service GA4 ne doit avoir accès qu'en lecture aux propriétés nécessaires, rien de plus.
- **Logs** : ne jamais logger de données sensibles (clés, identifiants de session).

---

## 9. Scalabilité

Le projet démarre avec un périmètre restreint (7 sites, pas de gros volume), mais quelques principes évitent de devoir tout refaire si le périmètre grandit :

- **Découpler ingestion et API** : les jobs de récupération GA4 (`tasks/ingestion.py`) doivent tourner indépendamment de l'API — jamais d'appel GA4 synchrone déclenché par une requête utilisateur.
- **Respect des quotas GA4** : l'API GA4 Data API impose des limites de requêtes ; prévoir un système de cache (même simple, en base ou en mémoire) pour éviter de re-solliciter GA4 à chaque appel du dashboard.
- **Async I/O** : privilégier des endpoints et clients HTTP asynchrones (FastAPI + `httpx` en mode async) pour éviter de bloquer le serveur pendant les appels GA4.
- **Indexation base de données** : indexer systématiquement les colonnes utilisées dans les filtres fréquents (`site_id`, `date`).
- **API stateless** : ne stocker aucun état de session côté serveur applicatif, pour permettre de dupliquer l'API sur plusieurs instances si le besoin se présente.
- **Pagination** : toute route retournant une liste (pages populaires, historique) doit être paginée dès sa conception, même si le volume actuel ne le justifie pas encore.
- **Généricité multi-sites** : concevoir chaque fonctionnalité comme si le nombre de sites pouvait passer de 7 à 50 sans changement de code — seule la table `sites` doit varier.

---

## 10. Guidelines de développement

- **Convention de code** : suivre PEP 8, formatage automatique via `black`, imports triés avec `isort`.
- **Typage** : utiliser les type hints Python partout, en particulier pour les schémas Pydantic et les signatures de fonctions.
- **Git** : une branche par fonctionnalité (`feature/nom-fonctionnalite`), commits explicites, pas de commit directement sur `main`.
- **Tests** : toute nouvelle route ou service métier doit être accompagnée d'un test dans `tests/`.
- **Documentation** : toute nouvelle route doit avoir une docstring claire (elle alimente automatiquement `/docs`).

---

## 11. Roadmap indicative (MoSCoW V4)

**Must have :**
- Authentification admin (login simple).
- Modèle `Client` avec CRUD (créer/lister/modifier un client).
- Association de sites existants à un client.
- Connexion GA4 par client via OAuth Google.
- Vue d'ensemble adaptée : filtrable/groupée par client.

**Should have (si le temps le permet) :**
- Section domaines avec connexion de comptes GoDaddy/Hostinger via formulaire sécurisé.
- Liste des noms de domaine par client avec statut et date d'expiration (lecture seule).

**Could have :**
- Actions de gestion sur les domaines (renouvellement, changement de DNS).

**Won't have (pour cette version) :**
- Connexion "en un clic" (OAuth) pour GoDaddy/Hostinger (techniquement non disponible).
- Gestion de rôles/permissions différenciées.
- Intégration Nindohost automatisée (aucune API publique documentée).

---

## 12. Contact

- **Auteur** : BAH Ibrahima
- **Entreprise** : QALAM SOFTWARE
- **Tuteur de stage** : Ayoub MEKOUAR

Pour toute question sur les choix produit ou le périmètre du projet, se référer au cahier des charges (Google Docs) avant de développer une nouvelle fonctionnalité non listée ci-dessus.