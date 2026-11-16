# Prompt — Préparer AirMes pour la mise en ligne (backend AWS + front React Hostinger)

<role_et_contexte>
Tu travailles sur **AirMes**, une messagerie réalisée pour un projet de Réseaux à l'UTC. Le dépôt contient :

- `backend/` : un serveur Python 3.12 sans framework. Il fournit une API HTTP (`http_server.py`, port 8000), un serveur WebSocket (`realtime.py`, port 8001, bibliothèque `websockets==17.2`) et une base SQLite. Les images sont stockées dans `backend/media/`. La suite de tests `tests/` compte 86 tests et passe aujourd'hui.
- `test_frontend/` : un client HTML/JS simple, déjà branché sur toute l'API. **C'est l'implémentation de référence de chaque appel HTTP et WebSocket.**
- La branche `web` contient `messanger-frontend/`, un front React 19 + Vite. C'est une **maquette** : le login est simulé (`src/api/auth.js` renvoie un faux token) et les conversations sont écrites en dur (`initialChats` dans `src/pages/MessengerPage.jsx`).
- Documentation de référence : `docs/api.md`, `docs/websocket.md`, `docs/deployment.md`, `docs/architecture.md`.

Déploiement visé, pour 2 mois et 6 à 7 utilisateurs, avec un budget AWS de 100 $ à ne pas dépasser :

```
Navigateur ──HTTPS──> Hostinger : https://<DOMAINE>      (fichiers statiques du build React)
Navigateur ──HTTPS/WSS──> EC2 AWS : https://api.<DOMAINE>
                                   Caddy :443  ──/ws*──> 127.0.0.1:8001 (WebSocket)
                                               ──reste─> 127.0.0.1:8000 (API HTTP)
```

Le backend continue d'écouter sur `127.0.0.1`. Caddy, installé plus tard sur le serveur, gère le TLS et transmet `X-Forwarded-For`. L'installation du serveur, de Caddy et du DNS **ne fait pas partie de cette tâche** : ta mission s'arrête à ce qui se change dans le code source.
</role_et_contexte>

<objectif>
Rendre le code prêt pour une communication réelle et distante entre utilisateurs :

1. **Backend prêt pour la production** : origines autorisées configurables, contrôle de l'origine des WebSocket, cache des images, limitation des tentatives de login.
2. **Front React branché sur le vrai backend**, à la place de la maquette, avec maîtrise du trafic sortant des images. C'est le principal poste de coût AWS identifié par l'audit.

Le domaine réel n'est pas connu. Utilise partout le paramètre `<DOMAINE>` à travers des variables d'environnement, et ne code jamais un nom de domaine en dur.
</objectif>

<regles_de_travail>
- **Lis avant de modifier.** Avant de toucher un fichier, lis-le, ainsi que les tests et la documentation qui s'y rapportent. Pour le front, lis `test_frontend/script.js` en entier : il contient les formats exacts des requêtes et des événements, et la logique de déduplication des messages.
- **Changements minimaux et dans le style existant.** Le backend utilise uniquement la bibliothèque standard, plus `websockets`, avec des fonctions courtes, des docstrings et des annotations de type. N'ajoute aucune dépendance Python. Côté front, utilise les dépendances déjà déclarées (`react`, `react-router-dom`, `axios`, `zustand`) sans en ajouter d'autres, et garde le CSS et le rendu visuel actuels.
- **Pas de fonctionnalité inventée.** Si la maquette propose une action que l'API n'offre pas, retire-la proprement de l'interface plutôt que de créer un nouvel endpoint (voir `<phase_3>`).
- **Langue** : le code, les commentaires, les messages de commit et la documentation du dépôt restent en anglais, comme l'existant. Ton rapport final est en français.
- **Git** : travaille uniquement sur la branche `deploy`. Fais un commit à la fin de chaque phase, avec un message clair (`feat:`, `fix:`, `docs:`, `chore:`). Ne pousse rien (`git push` interdit) et ne modifie ni `main`, ni `backend`, ni `web`.
- **Quand t'arrêter pour demander** : un conflit de fusion autre que ceux décrits ci-dessous, un test existant qui échoue sans lien évident avec tes changements, ou un besoin de nouvel endpoint. Dans ces cas, arrête-toi et explique la situation au lieu de contourner le problème.
</regles_de_travail>

<phase_0_branche>
1. Vérifie que l'arbre de travail est propre (`git status`), puis lance `git fetch`.
2. Crée `deploy` à partir de `backend` (`git switch -c deploy backend`), puis fusionne `origin/web` (`git merge origin/web`).
3. Conflit attendu sur `README.md` : garde la version de `backend` à la racine, et déplace le contenu du README de `web` (section « Web Client ») dans `messanger-frontend/README.md`, en remplacement du texte générique du gabarit Vite. Conserve la règle `.gitignore` de `backend` et ajoute `node_modules/` et `messanger-frontend/dist/` s'ils manquent.
4. La branche `web` contient à la racine un `package.json` et un `package-lock.json` qui ne déclarent que `react-router-dom`. Il s'agit probablement d'un ajout accidentel. **Ne les supprime pas** et signale-les dans le rapport final.
5. Lance `python -m unittest discover -s tests` : les 86 tests doivent passer avant de continuer.
</phase_0_branche>

<phase_1_backend>
Pour chaque point, ajoute ou adapte des tests dans `tests/`, dans le style de `tests/test_cors.py` et `tests/test_realtime.py`.

**1.1 Origines autorisées configurables** (`backend/config.py`, `backend/http_server.py`)
- Lis la variable d'environnement `AIRMES_ALLOWED_ORIGINS` : une liste d'origines séparées par des virgules, chacune nettoyée des espaces, les entrées vides ignorées.
- Si la variable est absente ou vide, utilise les deux origines de développement actuelles (`http://127.0.0.1:8080`, `http://localhost:8080`).
- Refuse explicitement `*` en levant une erreur claire au démarrage. Le projet veut une liste fermée, comme le dit `docs/deployment.md`.
- Renomme la constante en `ALLOWED_ORIGINS` et mets à jour tous ses usages. Expose une fonction de lecture qui puisse être testée sans relancer Python, par exemple `load_allowed_origins(environ)`.

**1.2 Contrôle de l'origine des WebSocket** (`backend/realtime.py`)
- Aujourd'hui, `serve()` accepte n'importe quelle page web comme origine. Passe-lui `origins=` construit à partir de `ALLOWED_ORIGINS`, en ajoutant `None` pour que les clients sans en-tête `Origin` (les tests, les outils en ligne de commande) restent acceptés.
- Vérifie que les tests de `tests/test_realtime.py` passent toujours. Ajoute un test qui montre qu'une origine inconnue est refusée lors de la négociation de connexion.

**1.3 Cache des images** (`backend/http_server.py`, `handle_get_image_request`)
- Les images sont immuables : le nom de fichier est un UUID et le contenu n'est jamais modifié. Sur une réponse 200 de `GET /api/messages/{id}/image` uniquement, ajoute `Cache-Control: private, max-age=31536000, immutable`.
- `private` est indispensable, car la réponse dépend du token de l'utilisateur. N'ajoute pas cet en-tête aux réponses d'erreur.

**1.4 Limitation des tentatives de login** (`handle_login_request`)
- Chaque vérification PBKDF2 (600 000 itérations) coûte environ 0,5 s de CPU sur une t4g.micro. Un robot qui essaie des mots de passe à la chaîne viderait les crédits CPU de l'instance.
- Implémente une limite simple, en mémoire et protégée par un verrou (le serveur est multi-thread) : **au plus 5 échecs par IP sur une fenêtre glissante de 60 s**. Au-delà, renvoie `429 Too Many Requests` avec `{"success": false, "error": "Too many login attempts. Try again later."}` et un en-tête `Retry-After`, **sans** appeler `verify_password`.
- Un login réussi efface les échecs de cette IP. Purge les entrées expirées pour que la structure ne grossisse pas sans limite.
- IP du client : derrière Caddy, `client_address` vaut toujours `127.0.0.1`. Si l'adresse du pair est une adresse de boucle locale **et** que `X-Forwarded-For` est présent, prends **la dernière** valeur de cet en-tête : c'est celle qu'ajoute Caddy, alors que le client peut falsifier les premières. Sinon, utilise `client_address[0]`.
- Rends la limite et la fenêtre réglables par des constantes de `config.py`. Les tests doivent pouvoir réinitialiser l'état entre deux cas.

**1.5 Documentation**
Mets à jour `docs/api.md` (429 sur login, `Cache-Control` sur les images, CORS configurable), `docs/websocket.md` (contrôle d'origine) et `docs/deployment.md` (variable `AIRMES_ALLOWED_ORIGINS`, exemple de valeur `https://<DOMAINE>,https://www.<DOMAINE>`).

Critère de fin : tous les tests passent, y compris les nouveaux. Fais un commit.
</phase_1_backend>

<phase_2_front_config>
Dans `messanger-frontend/` :

1. Centralise les URL dans `src/api/config.js`, lues depuis `import.meta.env.VITE_API_URL` et `import.meta.env.VITE_WS_URL`.
2. Crée `.env.development` (`VITE_API_URL=http://127.0.0.1:8000`, `VITE_WS_URL=ws://127.0.0.1:8001`) et `.env.production.example` (`VITE_API_URL=https://api.<DOMAINE>`, `VITE_WS_URL=wss://api.<DOMAINE>/ws`). Explique dans le README de copier ce dernier en `.env.production` avant `npm run build`.
3. Dans `vite.config.js`, fixe `server: { port: 8080, strictPort: true }` pour que le serveur de développement corresponde aux origines CORS de développement, sans changer le backend.
4. Ajoute `public/.htaccess` avec une règle Apache qui renvoie toute route inexistante vers `index.html`. Hostinger utilise Apache ou LiteSpeed, et sans cette règle, recharger `/messenger` donne une erreur 404. Vite copie ce fichier dans `dist/`.
</phase_2_front_config>

<phase_3_front_branchement>
Remplace la maquette par le vrai backend. Prends `test_frontend/script.js` comme modèle de comportement.

**Couche API** (`src/api/`)
- `http.js` : une instance `axios` avec `baseURL` et un intercepteur qui ajoute `Authorization: Bearer <token>`. Sur une réponse 401 hors login, vide la session et renvoie vers `/login`.
- `auth.js` : `login` (`POST /api/login`) et `logout` (`POST /api/logout`). Supprime le faux login.
- `conversations.js`, `messages.js`, `users.js` : uniquement les endpoints utilisés ci-dessous.
- `realtime.js` : ouverture du WebSocket, envoi de `{"type":"authenticate","token":...}` comme **premier** message (le token ne doit jamais apparaître dans l'URL), distribution des événements, fermeture propre.

**État** : un store `zustand` pour la session (token, utilisateur courant), les conversations, les messages de la conversation active, les utilisateurs en ligne et les utilisateurs en train d'écrire. **Le token reste uniquement en mémoire** : ni `localStorage`, ni cookie, comme dans `test_frontend`. Après un rechargement de la page, l'utilisateur se reconnecte : ce comportement est voulu.

**Fonctionnalités à brancher** (le périmètre minimal de la mise en ligne)

| Écran ou action de la maquette | Comportement réel |
| --- | --- |
| Formulaire de login | `POST /api/login`. Affiche l'erreur renvoyée par l'API dans la page, pas avec `alert()`. |
| Mode « Sign up » | **À retirer** : il n'existe pas d'inscription publique, les comptes sont créés avec `admin_cli`. Remplace-le par une phrase courte indiquant que les comptes sont fournis par l'administrateur. |
| Liste de la barre latérale | `GET /api/conversations` : General, conversations directes (nom = nom affiché de l'autre participant) et groupes (`name`). Garde la recherche locale. Pastille de présence pour les conversations directes. Marque « non lu » sur un `message_created` qui arrive dans une conversation non active. |
| « Add chat » (nom d'utilisateur) | `POST /api/conversations/direct` avec `{"username": ...}`. Gère les réponses 200/201 (conversation réutilisée ou créée) et les erreurs 400/404 avec un message dans la page. |
| Ouverture d'une conversation | `GET /api/conversations/{id}/messages`. `mine` = `message.sender?.id === currentUser.id`. Gère `sender === null` (utilisateur supprimé). |
| Envoi de texte | `POST /api/conversations/{id}/messages` avec `{"content": ...}`. Applique la réponse tout de suite. |
| Envoi d'image | `POST /api/conversations/{id}/images`, corps binaire brut (ni multipart, ni base64), `Content-Type` = type MIME réel, `X-Filename` facultatif. Si la bulle contient un texte **et** une image, envoie deux messages : d'abord l'image, puis le texte. |
| Événements WebSocket | `presence_snapshot`, `presence`, `typing_start`/`typing_stop`, `message_created`, `message_updated`, `message_deleted`, `reaction_updated` (ce dernier ne fait que mettre à jour les données), `error`. **Déduplique par `message.id`** : la réponse HTTP et l'événement WebSocket du même message ne doivent pas créer deux bulles. |
| « En train d'écrire » | Envoie `typing_start` à la frappe et `typing_stop` après 1,5 s sans frappe, à l'envoi du message ou au changement de conversation. Affiche les noms des personnes qui écrivent dans la conversation active. |
| Logout | `POST /api/logout`, fermeture du WebSocket, remise à zéro du store, libération des URL objet des images, retour à `/login`. |
| « Delete chat » / « Block chat » | **À retirer** : aucun endpoint ne correspond. Pour un groupe, tu peux remplacer « Delete chat » par « Leave group » (`POST /api/groups/{id}/leave`), sinon supprime le menu. |
| « MY NICKNAME » / « MY NAME » | `currentUser.display_name`. Les avatars affichent l'initiale du nom affiché de l'expéditeur. |

Gère aussi la déconnexion du WebSocket : affiche un indicateur discret, puis reconnecte automatiquement avec un délai croissant (1 s, 2 s, 4 s, au plus 30 s). Après chaque reconnexion, recharge les messages de la conversation active pour récupérer ceux qui ont été manqués.

**Hors périmètre** (ne pas implémenter, à lister dans le rapport) : gestion des groupes (création, membres, renommage, propriété), réactions, modification, suppression et réponses aux messages, pagination de l'historique.
</phase_3_front_branchement>

<phase_4_front_images>
C'est l'optimisation de coût la plus importante. Dans `test_frontend`, chaque nouveau message ou chaque réaction redessine la conversation et **re-télécharge toutes ses images** : le trafic sortant d'AWS est facturé au-delà de 100 Go/mois.

1. **Cache des images par `message.id`** : un `Map` au niveau du module ou du store, `id → objectURL`. Chaque image se télécharge (`GET` avec `Authorization`, puis `blob()`, puis `URL.createObjectURL`) **une seule fois par session**. Un nouveau rendu React ne relance jamais la requête. Deux composants qui demandent la même image en même temps partagent la même requête. Libère une URL (`URL.revokeObjectURL`) seulement quand le message est supprimé ou à la déconnexion, pas à chaque rendu.
2. **Chargement différé** : télécharge une image seulement quand sa bulle approche de l'écran (`IntersectionObserver`).
3. **Redimensionnement avant envoi** : dans le navigateur, avec un `canvas` (`createImageBitmap` + `canvas.toBlob`), réduis toute image dont le plus grand côté dépasse 1600 px, et encode-la en `image/webp` qualité 0,8. Si le navigateur ne sait pas produire du WebP (le blob obtenu n'est pas de type `image/webp`), utilise `image/jpeg` qualité 0,85. N'agrandis jamais une petite image. Si le résultat dépasse encore 5 Mio, affiche une erreur au lieu d'envoyer. Accepte uniquement `image/jpeg`, `image/png` et `image/webp` en entrée. Mets à jour `X-Filename` avec la bonne extension.
</phase_4_front_images>

<verification>
Fais toutes ces vérifications avant de conclure. Si l'une échoue, corrige-la ; si tu ne peux pas, signale-la telle quelle.

1. `python -m unittest discover -s tests` : tout passe.
2. Dans `messanger-frontend/` : `npm ci`, `npm run lint` sans erreur, `npm run build` réussi, et `dist/.htaccess` présent.
3. Test de bout en bout en local :
   - backend avec une base temporaire : sauvegarde `backend/airmes.db` s'il existe, ou crée deux utilisateurs de test que tu supprimes à la fin avec `admin_cli` ;
   - front avec `npm run dev` sur le port 8080 ;
   - vérifie avec l'outil de navigation dont tu disposes, ou à défaut avec un script : login de deux comptes dans deux contextes séparés, message direct reçu en temps réel, image envoyée puis affichée chez l'autre, indicateur de frappe, logout.
4. Vérifie que l'ouverture d'une conversation avec des images, suivie de l'arrivée de plusieurs nouveaux messages, ne déclenche **aucune** nouvelle requête `GET /api/messages/{id}/image` pour les images déjà affichées. Observe-le dans les requêtes réseau ou dans les journaux du serveur.
5. `curl` : un `Origin` non autorisé ne reçoit aucun en-tête CORS, et un 6e échec de login en moins de 60 s renvoie 429.
</verification>

<rapport_final>
Termine par un rapport en français, court et structuré :

- **Fait** : une ligne par point des phases 1 à 4, avec les fichiers principaux modifiés.
- **Vérifications** : le résultat réel de chaque étape de `<verification>`. Ne déclare réussi que ce que tu as effectivement exécuté et vu réussir.
- **À faire par l'équipe hors du code** : copier `.env.production.example` en `.env.production` avec le vrai domaine, définir `AIRMES_ALLOWED_ORIGINS` sur le serveur, installer Caddy, systemd et le DNS (voir l'audit).
- **Points d'attention** : le `package.json` à la racine, tout écart par rapport à ce prompt et sa raison, et les fonctionnalités hors périmètre.
- La liste des commits créés sur `deploy`.
</rapport_final>
