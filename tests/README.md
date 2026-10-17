# Recette des contrats API

`fixtures/api_contracts.json` contient la réponse de référence utilisée par les tests
HTTP backend et les tests React : cartes, tableau des sites et détail.
Les taux sont en pourcentage et les durées de session en secondes.

Depuis `backend`, avec les dépendances de `requirements.txt` installées :

```sh
python -m pytest tests -q
```

Depuis `frontend` :

```sh
npm ci
npm test
npm run build
```

Les tests simulent PostgreSQL et Google côté backend, et `fetch` côté frontend.
Ils vérifient les contrats sur 7, 30 et 90 jours, les statuts, les unités,
les données des graphiques et l'ajout suivi du rafraîchissement, y compris les erreurs.
La recette avec une vraie base et un compte GA4 reste une vérification d'intégration séparée.
