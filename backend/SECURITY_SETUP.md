# Authentification admin et secrets

L'API exige désormais l'authentification. `AUTH_ENABLED=true` est la valeur par
défaut ; `false` est refusé au démarrage, y compris en développement. Il n'existe
plus de création automatique d'admin ni de contournement anonyme.

## Configuration

Copier `.env.example` en `.env` et renseigner une `SECRET_KEY` privée aléatoire
d'au moins 32 caractères, ainsi que la connexion PostgreSQL. Les valeurs
d'exemple `changeme` sont refusées. Pour une nouvelle installation :

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

Pour une installation existante, **conserver la clé privée actuelle** si elle
respecte les critères : la même clé dérive le chiffrement des identifiants GA4.
Un changement de clé exige une migration des données chiffrées ; ne pas remplacer
la clé simplement pour activer l'authentification. Le `.env` local n'est pas
modifié automatiquement par cette mise à jour.

En production, les paramètres suivants sont contrôlés avant le démarrage :

- `ENV=production` (valeurs admises : development, testing, staging, production).
- `AUTH_ENABLED=true` et clé privée obligatoire, sans valeur de secours.
- `ALGORITHM` limité à HS256, HS384 ou HS512.
- `ACCESS_TOKEN_EXPIRE_MINUTES` et `REFRESH_TOKEN_EXPIRE_DAYS` strictement positifs
  (60 minutes et 7 jours par défaut).
- `ALLOWED_HOSTS` non vide avec des hôtes explicites sans wildcard, protocole ou port.
- `ALLOWED_ORIGINS` composé d'origines HTTPS explicites, sans chemin ni wildcard.
  Une liste vide est possible si aucun accès CORS n'est nécessaire.

Exemple de paramètres non secrets à adapter :

```dotenv
ENV=production
AUTH_ENABLED=true
ALLOWED_HOSTS=["api.votre-domaine.ma"]
ALLOWED_ORIGINS=["https://app.votre-domaine.ma"]
ACCESS_TOKEN_EXPIRE_MINUTES=60
REFRESH_TOKEN_EXPIRE_DAYS=7
```

La clé doit être injectée séparément au runtime. Une configuration refusée arrête
le chargement de l'application ; elle n'est pas remplacée par une valeur de secours.
Le HTTPS public doit être assuré par le serveur ou le proxy de déploiement.

## Initialiser le compte admin

Depuis `backend`, appliquer les migrations puis lancer `python create_admin.py`.
Le script demande l'email et un mot de passe confirmé, saisi sans écho, d'au moins
12 caractères et au plus 72 octets UTF-8. Il peut recevoir `ADMIN_EMAIL`,
`ADMIN_PASSWORD` et `ADMIN_FULLNAME` au runtime pour un usage automatisé. Ces
valeurs ne doivent pas être écrites dans le code, l'image ou les logs.
Le script met à jour le mot de passe d'un compte existant : ne le relancer que
pour créer ou réinitialiser volontairement ce compte.

## Utiliser les routes

- `POST /api/v1/auth/login` avec email et password renvoie les tokens.
- Envoyer `Authorization: Bearer <access_token>` aux routes métier.
- `GET /api/v1/auth/me` retourne le profil, sans mot de passe.
- `POST /api/v1/auth/refresh` reçoit le refresh token en Bearer.
- Un token absent, invalide ou expiré reçoit 401 avec `WWW-Authenticate: Bearer`.
- Un utilisateur désactivé ou sans les droits admin requis reçoit 403.

Login et refresh restent accessibles pour établir une session. Les endpoints de
santé et le callback OAuth Google restent publics pour leur fonctionnement.
Le callback vérifie un state aléatoire à usage unique et une preuve navigateur
émise depuis la session admin (voir `OAUTH_GOOGLE.md`).
Le frontend protège toutes les routes métier par `/login`. Il conserve le couple
de tokens dans `sessionStorage` (limité à l'onglet), ajoute automatiquement le
Bearer, tente un seul refresh après un 401 et détruit la session si ce refresh
échoue. Le bouton `Se déconnecter` supprime immédiatement les tokens locaux.

## Images Docker

Le contexte backend autorise uniquement code, migrations, script admin et
dépendances ; les fichiers d'environnement, credentials, JSON, clés privées,
environnements virtuels et caches en sont exclus. Le Dockerfile copie des chemins
explicites. Le contexte frontend exclut également les fichiers d'environnement et
les clés ; ne jamais utiliser une variable `VITE_*` pour un secret.

Injecter les secrets uniquement au lancement (`env_file` Compose, `--env-file`
ou gestionnaire de secrets). Si le compte de service global est utilisé, monter
son fichier JSON en lecture seule et configurer `GA4_CREDENTIALS_PATH` au runtime.
Les logs applicatifs d'erreurs externes gardent le type d'erreur, sans son corps ;
les paramètres SQL sont masqués et le script admin n'affiche jamais le mot de passe.
Le conteneur désactive les logs d'accès Uvicorn pour éviter de journaliser le code
OAuth dans les URL. En lancement local, utiliser aussi `uvicorn app.main:app
--reload --no-access-log` ; configurer le proxy HTTP de la même manière pour
les paramètres sensibles des URL.

Pour Compose, définir `POSTGRES_PASSWORD` dans le fichier `.env` situé à la
racine du projet avant `docker compose up --build`. Aucune valeur de secours
n'est fournie. `VITE_API_BASE_URL` est une URL publique intégrée au bundle ;
aucun mot de passe, token ou identifiant fournisseur ne doit utiliser `VITE_*`.

## Vérification

Depuis `backend` : `python -m pytest tests/ -q`.
Les tests d'authentification exécutent les routes HTTP, bcrypt et les JWT réels,
avec une session DB simulée, sans toucher aux comptes ou services existants.
Valider ensuite sur une base de recette et inspecter l'image construite avant
livraison. Les images construites antérieurement ne sont pas nettoyées par ce code.
