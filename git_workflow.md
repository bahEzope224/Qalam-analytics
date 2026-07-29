# Git Workflow — Équipe Qalam Analytics

Ce document définit le flux de travail Git (Git Workflow) pour l'équipe de 3 développeurs travaillant sur le projet Qalam Analytics. L'objectif est d'éviter les conflits, d'assurer une bonne qualité de code via des relectures, et de garder un historique propre.

Vu la taille de l'équipe (3 personnes), le **Feature Branch Workflow** (ou GitHub Flow) est le plus adapté : il est léger, rapide, et protège la branche principale.

---

## 1. La règle d'or

> [!CAUTION]
> **Ne jamais commiter directement sur la branche `main` !**
> La branche `main` doit toujours être stable et déployable. Tout nouveau code doit passer par une branche séparée et une Pull Request (PR).

---

## 2. Conventions de nommage des branches

Chaque fois que vous commencez une nouvelle tâche, créez une nouvelle branche à partir de `main` avec un préfixe précis.

| Type | Préfixe | Exemple de nom de branche | Utilisation |
|---|---|---|---|
| **Fonctionnalité** | `feature/` ou `feat/` | `feat/auth-admin` | Ajout d'une nouvelle fonctionnalité (ex: système de login) |
| **Correction** | `bugfix/` ou `fix/` | `fix/google-oauth-crash` | Correction d'un bug non critique |
| **Urgence** | `hotfix/` | `hotfix/db-connection` | Correction d'un bug critique en production |
| **Tâche technique** | `chore/` | `chore/update-readme` | Mise à jour de config, docs, dépendances, nettoyage |

**Commande pour créer une branche :**
```bash
# S'assurer d'être à jour sur main
git checkout main
git pull origin main

# Créer et basculer sur la nouvelle branche
git checkout -b feat/nom-de-la-tache
```

---

## 3. Conventions des messages de Commit

Nous utiliserons la convention **Conventional Commits** pour que l'historique soit lisible par tous.
Un commit doit ressembler à ceci : `type(scope optionnel): description courte`

- `feat:` : Nouvelle fonctionnalité
- `fix:` : Correction d'un bug
- `docs:` : Mise à jour de la documentation
- `style:` : Formatage du code (espaces, PEP8) sans impact sur la logique
- `refactor:` : Réécriture de code sans changer son comportement
- `test:` : Ajout ou modification de tests

**Exemples :**
- `feat(auth): ajout du endpoint de login admin`
- `fix(db): correction du type de la colonne ga4_property_id`
- `docs: mise à jour du readme avec le nouveau CDC`

---

## 4. Le Cycle de vie d'une tâche (Le Workflow)

Voici les étapes exactes qu'un développeur doit suivre de A à Z pour une tâche.

### Étape 1 : Synchronisation et création de la branche
```bash
git checkout main
git pull origin main
git checkout -b feat/ma-nouvelle-fonctionnalite
```

### Étape 2 : Développement et Commits réguliers
Faites des commits petits et logiques. N'attendez pas d'avoir écrit 1000 lignes pour commiter.
```bash
git add .
git commit -m "feat(module): description claire du changement"
```

### Étape 3 : Garder sa branche à jour
Si un collègue a fusionné du code sur `main` pendant que vous travailliez, vous devez récupérer ses changements pour éviter des conflits massifs à la fin :
```bash
# Sur votre branche feature
git fetch origin
git merge origin/main
# (Résoudre les conflits s'il y en a, puis commiter)
```

### Étape 4 : Pousser la branche et ouvrir une Pull Request
Une fois la fonctionnalité terminée (et testée en local !) :
```bash
git push origin feat/ma-nouvelle-fonctionnalite
```
Allez sur GitHub/GitLab et **ouvrez une Pull Request (PR)** vers `main`.

---

## 5. Processus de Pull Request (Code Review)

> [!IMPORTANT]
> Aucune PR ne doit être fusionnée sans l'approbation d'au moins **un autre membre de l'équipe**.

1. **Description de la PR** : Expliquez brièvement ce qui a été fait, et mentionnez le ticket ou la tâche correspondante (ex: "Résout le ticket #12").
2. **Relecture (Review)** : Un des 2 autres développeurs lit le code, pose des questions, ou demande des ajustements.
3. **Ajustements** : Si des modifications sont demandées, le développeur initial fait les changements sur sa machine, et fait un simple `git push`. La PR se mettra à jour automatiquement.
4. **Merge** : Une fois validée (Approve), la PR est fusionnée (Merge) dans `main`. L'option **Squash and Merge** est recommandée pour garder un historique `main` très propre (1 PR = 1 commit sur main).

---

## 6. Gestion des Conflits

Les conflits arrivent quand deux personnes modifient le même fichier au même endroit.
- **Règle d'or** : Ne forcez jamais le push (`git push -f`) sur `main`.
- Communiquez : Si vous avez un conflit difficile sur un fichier métier lourd, appelez le collègue qui a écrit l'autre partie du code pour résoudre le conflit ensemble (souvent via VSCode Live Share ou un appel rapide).
