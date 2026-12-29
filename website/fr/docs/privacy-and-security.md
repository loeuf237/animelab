---
title: Vie privée, Sécurité & Transparence réseau
description: Inventaire exhaustif de ce qui peut quitter votre appareil dans AnimeLab v2.0.0, isolation des extensions, approbation cryptographique Android, durcissement serveur et vérification SHA-256 / Ed25519.
---

# Vie privée, Sécurité & Transparence réseau

AnimeLab est conçu pour fonctionner **d'abord hors-ligne** sur votre propre appareil ou serveur auto-hébergé sous licence **GPL-3.0-only**. Il ne contient aucun SDK analytique, aucune régie publicitaire, aucune télémétrie et n'impose aucun compte cloud.

## Ce qui peut quitter votre appareil, et quand

Parce qu'un gestionnaire de bibliothèque à extensions effectue des requêtes réseau lorsque vous le lui demandez, voici la **liste complète** des connexions sortantes qu'AnimeLab peut initier :

| Connexion sortante | Quand cela se produit | Obligatoire ? |
| --- | --- | --- |
| **API GitHub Releases** (`api.github.com`) | Vérification optionnelle des mises à jour au démarrage ou dans **Paramètres → Général**. Aucun binaire n'est téléchargé sans votre accord. | Optionnel |
| **Archives GitHub Releases** (`github.com`) | Uniquement si vous lancez une mise à jour ou cliquez sur l'installation du runtime JVM Desktop optionnel (`desktop-extension-runtime`). | Action explicite |
| **Dépôts et extensions choisis** | Lorsque vous importez un dépôt Aniyomi/Anikku (`index.min.json`), un marketplace/manifeste Seanime, ou que vous parcourez/téléchargez des épisodes. | Choisi par vous |
| **Catalogue de démo libre** (`getanimelab.pages.dev/demo/` & `download.blender.org`) | Uniquement si vous cliquez sur **Charger la démo libre** pour tester les films Creative Commons de la Blender Foundation. | Optionnel |
| **Liste de proxies HTTPS publics** | Strictement manuelle et marquée **expérimentale** dans **Paramètres → Proxy & Réseau**. Jamais chargée automatiquement au démarrage. | Manuel uniquement |

Tout le reste — votre **bibliothèque SQLite**, historique de lecture, favoris, règles Auto-DL, file de téléchargement et fichiers **MKV/MP4** — reste strictement local sur votre appareil ou dans votre volume Docker.

## Modèle de sécurité des extensions

L'exécution de code d'extensions tierces représente la principale surface de risque. AnimeLab isole explicitement chaque moteur :

- **Worker APK Anikku Android (`:extension-runtime`)**
  - Les extensions s'exécutent dans un processus worker Android dédié et isolé — jamais dans le processus principal de l'application.
  - Avant toute exécution d'une extension APK, AnimeLab exige une **approbation de confiance explicite** enregistrant le nom du paquet, son certificat de signature et son empreinte SHA-256.
  - Les échanges réseau transitent par `GatewayInterceptor` pour un contrôle strict des sessions.
- **Moteur hybride Desktop / Docker**
  - **Phase Pur Python (par défaut) :** Analyse HTML/Jsoup, REST JSON et GraphQL sans exécuter de bytecode Java arbitraire (**0 Mo de JVM embarqué**).
  - **Worker JVM Desktop optionnel :** Processus enfant isolé lancé uniquement si vous l'installez et l'activez ; entièrement désactivable via `ANIMELAB_DISABLE_DESKTOP_JVM=true`.
- **Sandboxing Seanime JS/TS**
  - **Desktop / Docker :** Exécuté dans un isolat **V8 (`mini-racer`)** (`seanime_runtime.py`) protégé par validation anti-SSRF (`is_safe_url_async`) bloquant tout accès vers `127.0.0.1`, `localhost`, `file://` ou les réseaux privés.
  - **Android :** Exécuté via un pont WebView hors-écran isolé (`SeanimeJsBridge`).
- **WebViews de vérification anti-bot isolées**
  - Les fenêtres de vérification (`VerificationActivity` sur Android, WebKitGTK / Edge WebView2 sur Desktop) tournent avec `setSupportMultipleWindows(false)` et un bouton explicite **Effacer les cookies**. Les cookies capturés restent stockés localement.

## Durcissement du serveur auto-hébergé

Lors d'un déploiement avec Docker ou `run.py` :

- **Protection d'en-tête `Host` :** Écoute sur `127.0.0.1` par défaut et rejette (`HTTP 400`) tout en-tête `Host` absent de `ANIMELAB_ALLOWED_HOSTS`.
- **Isolation par utilisateur (Mode Serveur partagé) :** Avec `compose.shared.yaml`, chaque compte dispose de sa propre bibliothèque, de ses propres cookies sources et de sa propre file, gérés par codes d'invitation et de récupération à usage unique.
- **Confinement des fichiers locaux :** Le streaming local et la découverte de sous-titres appliquent des contrôles stricts de confinement de chemin (`is_safe_path`).

## Vérifier l'intégrité d'une release

Chaque release officielle sur [GitHub Releases](https://github.com/loeuf237/animelab/releases) est compilée dans les workflows publics `.github/workflows/` et inclut :

1. **`SHA256SUMS.txt`** — empreintes SHA-256 de tous les APK Android et archives Desktop.
2. **`SHA256SUMS.txt.sig`** — signature Ed25519 couvrant `SHA256SUMS.txt`.
3. **Certificat de signature Android officiel fixe (SHA-256) :**
   ```txt
   bdfde1d5b941680c8efb28f8692d894294762a9ad02292805457d5a82a3160b5
   ```
   Toutes les éditions Android officielles (`Complète`, `Standard` et `Core`) sont signées avec ce certificat identique, assurant continuité cryptographique et mises à jour sur place sans perte de données.
