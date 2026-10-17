# Connexion et révocation Google OAuth

## Migration et configuration

Depuis `backend`, exécuter `alembic upgrade head` avant de démarrer cette version.
La migration `9c82e7ab103f` ajoute `google_oauth_states`, `token_expires_at` et
`last_error`. Les tokens existants restent inchangés ; une expiration inconnue
impose un refresh au prochain accès. La clé de chiffrement existante doit être conservée.

Configurer au runtime `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` et
`GOOGLE_OAUTH_REDIRECT_URI`. Cette dernière doit correspondre exactement à l'URL
enregistrée dans Google Cloud. En production, utiliser le callback HTTPS public.
Le consentement demande GA4 en lecture seule et l'identité du compte Google.

## Démarrer puis terminer une connexion

1. L'admin authentifié appelle `GET /api/v1/clients/{client_id}/google/auth-url`
   avec son JWT Bearer. Le serveur renvoie `auth_url` et pose un cookie HttpOnly
   SameSite=Lax, Secure en HTTPS ou production, propre à cette tentative.
2. Le navigateur conserve le cookie et ouvre `auth_url` par navigation principale.
   Pour un appel CORS, le client doit autoriser l'envoi/réception des cookies
   (`credentials: include`). Aucun token JWT ne figure dans l'URL ou le cookie.
3. Google redirige vers le callback du même hôte API. Le serveur compare les
   empreintes du state et de la preuve navigateur à la tentative stockée en base.
   La durée est limitée à `GOOGLE_OAUTH_STATE_TTL_SECONDS` (600 secondes par défaut,
   900 au maximum) et à l'expiration du JWT admin ayant lancé le flux.
4. Une suppression atomique de la tentative, validée avant l'appel Google,
   interdit le rejeu entre workers et après échec. L'admin doit encore être actif
   et administrateur. Un refus de consentement consomme aussi la tentative.
5. Le callback exige une réponse Google valide : identité récupérée, scope GA4
   accordé et `expires_in` positif. Il chiffre les tokens et enregistre leur
   expiration. Un refresh token précédent est conservé si Google l'omet lors
   d'un nouveau consentement pour une connexion encore active. Un token révoqué
   ou invalide n'est pas réutilisé pour réactiver un compte ; une connexion sans
   refresh token valide à conserver est refusée.

Le state brut et la preuve navigateur ne sont pas stockés en clair. La tentative
est liée à la session admin qui l'a créée, sans exiger de Bearer au retour du
navigateur. Les sessions applicatives sont des JWT : sans mécanisme global de
logout serveur, un ancien JWT reste valide jusqu'à son expiration. La preuve OAuth
ne dépasse jamais cette expiration. Supprimer la tentative ne révoque pas le JWT.

Les routes `/api/clients` de compatibilité utilisent les mêmes contrôles. Les
tentatives expirées sont purgées lors de la création de nouvelles tentatives.

## Expiration et échec de refresh

`OAuthCredentials` reçoit systématiquement l'expiration enregistrée, convertie
en UTC pour google-auth. Les tokens anciens sans expiration sont rafraîchis.
Le refresh s'exécute hors de la boucle async, avec délai réseau limité ; son
résultat, sa date et une éventuelle rotation du refresh token sont persistés.

- Échec permanent (par exemple `invalid_grant`) : compte désactivé,
  `last_error=reconnect_required`, réponse HTTP 409 avec ce code.
- Échec temporaire : tokens conservés, `last_error=refresh_unavailable`, réponse
  HTTP 503 ; une demande ultérieure peut réessayer le refresh.
- Identifiants indéchiffrables : compte désactivé et reconnexion nécessaire.

La liste des comptes expose `token_expires_at` et `last_error`, sans token.
Les vues analytiques propagent ces erreurs ; elles ne les convertissent pas en
zéros. Le compte de service global reste réservé aux sites historiques sans
client ni compte Google associé : aucun repli implicite après un échec OAuth.
Le temps réel utilise la même résolution OAuth que les autres vues.

## Supprimer et révoquer une connexion

`DELETE /api/v1/clients/{client_id}/google/accounts/{account_id}` exige un admin
et vérifie que le compte appartient au client demandé.

La connexion est d'abord désactivée localement, avec `last_error=revocation_pending`.
Le backend appelle ensuite `POST https://oauth2.googleapis.com/revoke` avec le
refresh token, ou à défaut l'access token, dans le corps du formulaire. Le token
n'est jamais placé dans l'URL. Après HTTP 200, le compte local est supprimé
et ses liens de sites sont détachés.
La réponse est alors HTTP 204.

Un échec réseau renvoie 503 ; un refus inattendu de Google renvoie 502. Les données
chiffrées restent présentes, mais inactives, afin de réessayer la même suppression.
Un `invalid_token` ne prouve pas que tout le grant a été révoqué : le compte reste
inactif avec une erreur 502, sans suppression silencieuse. Le serveur ne prétend
pas avoir révoqué un accès non confirmé. En cas de clé de
chiffrement perdue, la réponse 409 demande une révocation manuelle depuis le compte
Google et une récupération de la clé avant de réessayer.

**Portée fournisseur :** Google révoque le grant du compte Google pour le projet
OAuth, qui peut couvrir plusieurs scopes et connexions Qalam. Les autres comptes
locaux ayant le même email Google sont donc désactivés avec `provider_revoked` ;
ils doivent être reconnectés si nécessaire. Le compte de service constitue une
autorisation séparée et n'est pas révoqué par cet endpoint. La suppression d'un
client Qalam est refusée en 409 tant qu'il possède des comptes Google : leurs
déconnexions doivent être effectuées explicitement avant cette suppression.

Références : [Google OAuth pour applications web](https://developers.google.com/identity/protocols/oauth2/web-server)
et [google-auth Credentials](https://google-auth.readthedocs.io/en/latest/reference/google.oauth2.credentials.html).

## Vérifications automatisées

`python -m pytest tests/ -q` exécute les routes avec des JWT réels et une base
SQLite temporaire, avec Google simulé. Les tests couvrent faux state, expiration,
navigateur différent, consentement refusé, rejeu concurrent, refresh et révocation.
Ils ne révoquent aucun compte réel et ne remplacent pas une recette Google et
PostgreSQL sur l'environnement de déploiement.
