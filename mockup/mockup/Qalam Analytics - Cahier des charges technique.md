# Qalam Analytics 

## Cahier des charges technique — V4 (pivot multi-clients) 

**Auteur :** BAH Ibrahima **Entreprise :** QALAM SOFTWARE **Tuteur de stage :** Ayoub MEKOUAR **Date :** 26 juillet 2026 

## 1. Contexte du pivot 

Le 20 juillet 2026, le tuteur de stage a fait évoluer le périmètre du projet. Jusqu'ici, Qalam Analytics était pensé comme un **dashboard interne** centralisant les données GA4 de 7 sites vitrines fixes de QALAM SOFTWARE. 

La nouvelle demande transforme le projet en **outil de gestion multi-clients pour l'agence** : 

- Un compte administrateur (confirmé par Ayoub, cohérent avec l'authentification simple déjà proposée). 

- Une section **Clients** , chaque client ayant ses propres sites, avec connexion de comptes Google (GA4) par client. 

- Une section **Gestion des noms de domaine** , avec connexion de comptes chez plusieurs hébergeurs/registrars : Google, GoDaddy, Hostinger, Nindohost. 

- La brique GA4 déjà convenue reste la base, mais s'applique désormais par client plutôt qu'à une liste fixe de sites. 

Ce document remplace la section technique du cahier des charges V3 sur les points impactés. La section produit (personas, MVP initial) reste valable pour la partie GA4 par site ; elle est étendue ici pour le volet multi-clients et hébergement. 

**État d'avancement à la date de ce document :** une première version du backend (FastAPI) et du frontend (React) existe déjà, alignée sur l'ancien périmètre (liste fixe de 7 sites). Les modèles Site , User , ainsi que les modules core/security.py et core/crypto.py sont déjà en place et serviront de base à l'évolution plutôt que d'être reconstruits. 

## 2. Vérification technique préalable — état réel des intégrations 

Avant de concevoir quoi que ce soit, voici l'état vérifié des APIs des fournisseurs demandés (point critique pour la suite du document) : 

|**Fournisseur**|**Type d'accès disponible**|**Conséquence sur la**<br>**conception**|
|---|---|---|
|**Google (GA4)**|OAuth 2.0 standard,<br>délégation d'accès par<br>compte client|Intégration propre possible :<br>le client autorise l'accès via<br>un écran de consentement<br>Google classique|
|**GoDaddy**|API domaines/DNS<br>accessible, mais<br>authentification par Personal<br>Access Token (PAT) généré<br>manuellement par le<br>propriétaire du compte — pas<br>de flux OAuth tiers|Pas de bouton "connecter en<br>un clic" : chaque client doit<br>générer un token dans son<br>propre compte GoDaddy et le<br>transmettre|
|**Hostinger**|API REST en bêta,<br>également authentifiée par<br>token généré manuellement|Même contrainte que<br>GoDaddy : saisie manuelle<br>du token par client|
|**Nindohost**|Aucune API publique<br>documentée trouvée à ce jour|Intégration automatisée non<br>réalisable en l'état ; à traiter<br>en donnée manuelle ou à<br>exclure|



**Conséquence directe sur l'architecture :** le système ne peut pas proposer une expérience "Connexion en un clic" uniforme pour tous les fournisseurs. Deux mécanismes bien distincts sont nécessaires : 

1. **OAuth délégué** (Google uniquement). 

2. **Coffre-fort de identifiants saisis manuellement** (GoDaddy, Hostinger, et Nindohost si une solution de contournement est trouvée). 

## 3. Modèle de données révisé (conceptuel) 

Client 

├── id, nom, contact, date de création 

- └── 1..N Sites 

├── id, nom, url, client_id 

└── 1 connexion GA4 (property_id, référence au token OAuth Google du client) 

GoogleAccount (par client) 

├── client_id 

├── access_token (chiffré) 

├── refresh_token (chiffré) 

└── scopes autorisés 

HostingAccount (par client) 

├── client_id 

├── provider (godaddy | hostinger | nindohost | google_domains) 

├── api_token (chiffré) 

├── statut (actif / expiré / erreur) 

└── date de dernière vérification 

Domain 

├── nom de domaine 

├── hosting_account_id (fournisseur associé) 

- ├── client_id 

├── date d'expiration 

└── statut (actif / à renouveler / expiré) 

Points de conception importants : 

- Un Client peut avoir plusieurs Sites et plusieurs HostingAccount (un client peut avoir un compte GoDaddy pour certains domaines et un compte Hostinger pour d'autres). 

- Les tables GoogleAccount et HostingAccount sont volontairement séparées : leur mécanisme d'authentification est fondamentalement différent (OAuth vs token statique), inutile de forcer un modèle commun artificiel. 

- Aucune donnée de credential n'est stockée en clair — voir section 4. 

## 4. Sécurité — coffre-fort de identifiants 

C'est le point le plus sensible du pivot : la plateforme va stocker des accès à des comptes tiers appartenant aux clients de l'agence. Une fuite de ces identifiants aurait un impact direct sur les clients, pas seulement sur QALAM SOFTWARE. 

### **Principes obligatoires :** 

- **Chiffrement au repos** de tous les tokens/identifiants (via le module core/crypto.py déjà présent dans le projet, à étendre si besoin — chiffrement symétrique type Fernet/AES avec la clé de chiffrement stockée hors du code, dans une variable d'environnement ou un gestionnaire de secrets). 

- **Jamais de log contenant un token** , même en debug. 

- **Révocation possible** : chaque connexion (Google ou token manuel) doit pouvoir être désactivée/supprimée facilement depuis l'interface admin. 

- **Principe du moindre privilège** : pour Google, ne demander que les scopes GA4 en lecture seule — jamais un accès plus large que nécessaire. 

- **Expiration et rotation** : les tokens GoDaddy/Hostinger saisis manuellement doivent avoir une date de dernière vérification visible, avec alerte si le test de connexion échoue (token expiré/révoqué côté client). 

- **Accès admin uniquement** : tant qu'il n'y a qu'un compte admin, la question de la séparation des droits ne se pose pas encore, mais la table Client et les tables de credentials doivent être conçues pour accueillir une notion de propriétaire/accès restreint plus tard, sans réécriture. 

## 5. Authentification (mise à jour) 

Ayoub a validé le principe d'un compte admin (authentification simple, sans gestion de rôles différenciés — cohérent avec la décision précédente). Le stub 

Depends(get_current_user) déjà en place dans le backend doit être complété avec une vérification réelle (JWT ou session), sans changement nécessaire des routes existantes. 

## 6. Méthode MoSCoW 

Il reste environ 5 semaines de stage. Ce périmètre pivote fortement — il est nécessaire de prioriser fermement plutôt que de tout tenter. 

### **Must have :** 

- Authentification admin (login simple). 

- Modèle Client avec CRUD (créer/lister/modifier un client). 

- Association de sites existants à un client. 

- Connexion GA4 par client via OAuth Google (évolution de l'intégration GA4 déjà en place). 

- Vue d'ensemble adaptée : filtrable/groupée par client. 

### **Should have (si le temps le permet après le Must have) :** 

- Section domaines avec connexion de comptes GoDaddy et Hostinger via saisie manuelle de token (formulaire sécurisé, pas de flux OAuth). 

- Liste des noms de domaine par client avec statut et date d'expiration (lecture seule dans un premier temps). 

### **Could have :** 

- Actions de gestion sur les domaines (renouvellement, changement de DNS) au-delà de la simple lecture. 

- Intégration Nindohost, uniquement si une solution technique est identifiée (API privée, accès partenaire, ou autre) — à vérifier directement auprès de Nindohost avant tout développement. 

### **Won't have (pour cette version) :** 

- Connexion "en un clic" (OAuth) pour GoDaddy/Hostinger — techniquement non disponible chez ces fournisseurs actuellement. 

- Gestion de rôles/permissions différenciées (déjà exclu précédemment, toujours valable). 

- - Intégration Nindohost automatisée, sauf découverte d'un accès API non documenté publiquement. 

## 7. Points à valider avec Ayoub avant de développer 

- **Faisabilité Nindohost** : aucune API publique trouvée à ce jour. Faut-il contacter Nindohost directement pour vérifier l'existence d'un accès développeur non documenté, ou accepter une gestion manuelle (simple champ de saisie, sans synchronisation automatique) ? 

- **Expérience de connexion GoDaddy/Hostinger** : confirmer qu'un formulaire de saisie manuelle de token (au lieu d'un bouton "connecter" façon OAuth) est acceptable pour les clients de l'agence. 

- **Réalisme du planning** : ce périmètre (multi-clients + 3 intégrations d'hébergement) dépasse largement ce qui était prévu pour 2 mois. Le MoSCoW ci-dessus priorise la partie GA4 multi-clients (déjà en bonne partie construite) et relègue la gestion de domaines en "should/could have" — à valider avec Ayoub avant de s'engager sur un planning. 

## 8. Prochaine étape 

Une fois ces points validés avec Ayoub, la section système design (mockups, écrans Client/Domaines) sera construite à partir de ce cahier des charges technique. 



<!-- Start of picture text -->
Frontend (React)<br>Interface admin<br>Backend (FastAPI)<br>Auth, logique métier<br>PostgreSQL Worker planifié<br>Stockage chiffré Ingestion automatique<br>Google GA4 GoDaddy / Hostinger<br>OAuth par client Token API par client<br><!-- End of picture text -->



<!-- Start of picture text -->
Connexion Google (OAuth)<br>Admin connecte Ecran Google Backend stocke<br>Compte Google Autorisation OAuth Tokens chiffrés<br>Connexion GoDaddy / Hostinger (token)<br>Admin saisit Backend teste Stockage<br>Token du client Appel API vérif. Token chiffré<br><!-- End of picture text -->



<!-- Start of picture text -->
CLIENT<br>ADMIN_USER<br>uuid id PK<br>uuid id PK<br>string nom<br>string email<br>string contact<br>string  password_hash<br>timestamp _ created_at<br>connecte nnecte<br>O<br>aN HOSTING_ACCOUNT<br>GOOGLE_ACCOUNT + .<br>uuid id PK<br>uuid id PK<br>uuid client_id FK<br>possede uuid client_id FK<br>string provider<br>string access_token_enc<br>string api_token_enc<br>string refresh_token_enc<br>FO string  statut<br>autorise gere<br>O O<br>(N (N<br>SITE Ls O DOMAIN<br>uuid id PK uuid id PK<br>uuid client_id FK uuid hosting_account_id = FK<br>string = nom string | nom_domaine<br>string url date expiration<br>string  ga4_property_id string statut<br><!-- End of picture text -->

