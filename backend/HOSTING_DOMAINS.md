# Domaines GoDaddy et Hostinger

Dans la fiche **Clients**, rubrique **Connexions domaines**, saisir un token API propre au client. Pour GoDaddy, créer un Personal Access Token avec la portée `domains.domain:read`. Pour Hostinger, utiliser un token API autorisé à lire le portefeuille de domaines. Le backend chiffre le token avec la clé `SECRET_KEY` avant stockage ; il ne le renvoie jamais. Conserver `SECRET_KEY` stable et privée, faute de quoi les tokens enregistrés ne pourront plus être déchiffrés.

La création, le remplacement du token et le bouton **Vérifier et synchroniser** interrogent le fournisseur. L'écran **Domaines** liste les domaines, l'expiration, le statut et la dernière synchronisation sans proposer d'édition. La fiche client affiche le statut de chaque connexion et sa dernière vérification. En cas d'échec, les domaines précédemment synchronisés sont conservés et un statut `error` ou `revoked` est enregistré. Une tâche Celery Beat resynchronise les connexions chaque jour à 03h00, avec une transaction indépendante par compte.

Routes API : `GET /api/v1/domains?client_id=...` (lecture), puis `GET/POST /api/v1/clients/{id}/hosting-accounts`, `PATCH/DELETE /api/v1/clients/{id}/hosting-accounts/{account_id}` et `POST /api/v1/clients/{id}/hosting-accounts/{account_id}/sync`. Les mutations sont réservées aux administrateurs. Supprimer une connexion retire localement le token et les domaines liés ; cela ne révoque pas le token chez le fournisseur.

Références : [GoDaddy, authentification et API domaines](https://developer.godaddy.com/en/docs/api-users), [GoDaddy, pagination](https://developer.godaddy.com/en/docs/api-users/pagination), [Hostinger, portefeuille de domaines](https://github.com/hostinger/api-python-sdk/blob/main/docs/DomainsPortfolioApi.md).
