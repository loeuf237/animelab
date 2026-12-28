---
title: Notes de versions
description: Historique complet des versions et nouveautés d’AnimeLab sur Android, Windows, Linux, macOS et Docker.
---

# Notes de versions

Toutes les releases officielles, leurs empreintes `SHA256SUMS.txt` et leurs signatures Ed25519 (`SHA256SUMS.txt.sig`) sont disponibles sur [GitHub Releases](https://github.com/loeuf237/animelab/releases).

## v2.0.0 — Moteur hybride Anikku Desktop, Cœur découplé & Lecteur MKV multipistes

*2026-12-26 · [Release GitHub](https://github.com/loeuf237/animelab/releases/tag/v2.0.0) · [Comparer v1.0.0...v2.0.0](https://github.com/loeuf237/animelab/compare/v1.0.0...v2.0.0) · [SHA256SUMS.txt](https://github.com/loeuf237/animelab/releases/download/v2.0.0/SHA256SUMS.txt)*

### Nouveautés principales

- **Moteur hybride Anikku Desktop & runtime JVM à la demande (`0 Mo` embarqué par défaut) :**
  - Interpréteur pur Python REST JSON et GraphQL avec décodage de schémas DEX pour exécuter les extensions API sans JVM.
  - Runtime JVM Desktop optionnel (`desktop-extension-runtime`) utilisant en priorité votre **Java 17+ système**, ou installable en un clic (pont léger ~20 Mo ou mini-JRE `jlink` ~45 Mo) avec activation à chaud et parité avec Android.
- **Cœur découplé, édition Android `Core` & mises à jour OTA signées :**
  - Séparation des dépôts d’extensions externes hors du dépôt cœur.
  - Nouvelle édition **Android `Core`** (`AnimeLab-v2.0.0-Android-core-arm64.apk`) incluant le runtime Anikku avec **zéro dépôt préconfiguré**, aux côtés de `Complète` et `Standard`.
  - Mises à jour OTA des extensions sans réinstaller l’application + installation automatique des extracteurs compagnons.
- **Lecteur MKV multipistes natif & notifications Android style 1DM :**
  - Sélection native des pistes audio et sous-titres MKV embarqués sur Desktop (par défaut) et Android (y compris lecture directe SAF `content://` sans recopie).
  - Lecture locale prioritaire des épisodes déjà téléchargés depuis la fiche animé.
  - Notifications Android compactes par tâche avec progression, ETA, pause/annulation et *Tout suspendre*.
- **Améliorations runtime Android & vérifications :**
  - Support `HttpServer` loopback, résolution concurrente d’hébergeurs, capture de cookies WebView durcie, pont JS V8 embarqué et gestion propre *Bientôt disponible* des extensions torrent.

---

## v1.0.0 — Refonte Material 3, Cache hors-ligne & Modernisation Python 3.15

*2026-12-24 · [Release GitHub](https://github.com/loeuf237/animelab/releases/tag/v1.0.0) · [Comparer v0.5.0...v1.0.0](https://github.com/loeuf237/animelab/compare/v0.5.0...v1.0.0) · [SHA256SUMS.txt](https://github.com/loeuf237/animelab/releases/download/v1.0.0/SHA256SUMS.txt)*

- **Refonte Material 3 inspirée d’Anikku & 7 palettes :** Vue **Explorer** unifiée, nouvelle fiche animé, historique Flux compact, gestes glisser-pour-fermer, tirer-pour-actualiser et appui long sur la bibliothèque.
- **Priorité de file & muxing audio séparé HLS :** Menu `⋮` de priorité par série, muxing audio séparé automatique en mode `ORIGINAL` et cache hors-ligne renforcé.
- **WebView de vérification Android :** Barre d’outils Material 3 avec effacement des cookies, navigation et sessions persistantes.

---

## v0.3.2 — Démarrage progressif Android & Shell SPA instantané

*2026-11-26 · [Release GitHub](https://github.com/loeuf237/animelab/releases/tag/v0.3.2) · [Comparer v0.3.1...v0.3.2](https://github.com/loeuf237/animelab/compare/v0.3.1...v0.3.2)*

- **Démarrage progressif du moteur Python :** Exports paresseux PEP 562, schéma OpenAPI différé et démarrage ASGI par étapes (`/api/engine/readiness`) — modules chargés réduits de `794` → `538`, temps d’import réduit de **63,9 %** (`2168 ms` → `784 ms`) et premier démarrage réduit de **47,2 %** (`2083 ms` → `1101 ms`).
- **Shell Vue SPA instantané sur Android :** Embarquement du build Vue 3 dans `assets/spa/` (`SpaAssetInterceptor`) pour un affichage immédiat pendant le démarrage du moteur Python en arrière-plan.

---

## v0.2.0 – v0.3.1 — Fondations : Lecteurs externes, Fiches SQLite hors-ligne & Mises à jour vérifiées

*2026-11-23 – 2026-11-25*

- Lecteurs vidéo externes (`mpv`, `VLC`, Android `ACTION_VIEW` via `FileProvider`), fiches et couvertures persistées hors-ligne dans SQLite, fenêtres de vérification WebView isolées, isolation stricte `VF`/`VOSTFR`/`VO` et mises à jour vérifiées par SHA-256.
