---
title: Notes de versions
description: Historique complet des versions et nouveautés d’AnimeLab sur Android, Windows, Linux, macOS et Docker.
---

# Notes de versions

Toutes les releases officielles et leurs sommes `SHA256SUMS.txt` sont disponibles sur [GitHub Releases](https://github.com/loeuf237/animelab/releases).

## v0.3.2 — Démarrage progressif Android & Shell SPA instantané

*2026-11-26 · [Release GitHub](https://github.com/loeuf237/animelab/releases/tag/v0.3.2) · [Comparer v0.3.1...v0.3.2](https://github.com/loeuf237/animelab/compare/v0.3.1...v0.3.2) · [SHA256SUMS.txt](https://github.com/loeuf237/animelab/releases/download/v0.3.2/SHA256SUMS.txt)*

### Nouveautés principales

- **Démarrage progressif du moteur Python (Android & Backend) :**
  - Découplage des dépendances Stage 0 (`sqlite_conn`, `request_origin`, `version_info`) et passage des paquets `models`, `routers` et `services` en exports paresseux PEP 562.
  - Génération différée du schéma OpenAPI et mise en cache par route des `TypeAdapter` dans `ContractRoute`.
  - Chargement progressif des routes ASGI (`ANIMELAB_PROGRESSIVE_BOOT=1`, `/api/engine/readiness`) avec initialisation SQLite WAL sérialisée dès le premier démarrage.
  - **Benchmarks Python 3.13 locaux (médiane sur 5 exécutions) :** modules chargés réduits de `794` → `538`, temps d’import réduit de **63,9 %** (`2168 ms` → `784 ms`), premier démarrage réduit de **47,2 %** (`2083 ms` → `1101 ms`).
- **Shell Vue SPA instantané avant `Python.start()` sur Android :**
  - Embarquement du build Vue 3 dans `assets/spa/` de l’APK et interception via `SpaAssetInterceptor` pour afficher l’interface en ~1,4–2,6 s sur émulateur pendant que le moteur Python démarre en parallèle.
  - Sonde de disponibilité loopback `EngineHost` et coordination `AnimeLabAndroid.getEngineState()` / `animelab:engine-ready`.
- **Démarrage non bloquant pour les utilisateurs déjà configurés :** Entrée immédiate dans la bibliothèque dès le lancement, avec notification asynchrone lorsqu’une mise à jour est disponible.

---

## v0.3.1 — Installeur de mise à jour intégré fiable (Android & Desktop)

*2026-11-25 · [Release GitHub](https://github.com/loeuf237/animelab/releases/tag/v0.3.1) · [Comparer v0.3.0...v0.3.1](https://github.com/loeuf237/animelab/compare/v0.3.0...v0.3.1) · [SHA256SUMS.txt](https://github.com/loeuf237/animelab/releases/download/v0.3.1/SHA256SUMS.txt)*

- **Correctif Android :** Exposition complète des méthodes JNI sur `ExtensionBridge`, lancement de l’installeur système depuis l’`Activity` au premier plan (évitant le blocage BAL d’Android 10–15), exposition des dossiers `app-updates/` dans `file_paths.xml` et suivi d’état temps réel (`permission_required`, `waiting_user`, `installed`).
- **Correctif Desktop :** Préservation des liens symboliques lors de l’extraction `.tar.gz`/`.zip`, assainissement des variables héritées PyInstaller avant relance et bascule `--launch --replace-instance` propre.
- **Interface claire :** Boutons d’action explicites (`Ouvrir l’installeur`, `Autoriser l’installation`, `Réessayer l’installation`, `Lancer la nouvelle version`).

---

## v0.3.0 — French-Stream, lecteurs externes, hors ligne & extensions

*2026-11-25 · [Release GitHub](https://github.com/loeuf237/animelab/releases/tag/v0.3.0) · [Comparer v0.2.0...v0.3.0](https://github.com/loeuf237/animelab/compare/v0.2.0...v0.3.0)*

- **Source native French-Stream :** Découverte automatique des miroirs, fiches séries/films et résolution d’hébergeurs aux côtés de VoirAnime, AnimePahe et French-Manga.
- **Lecteurs vidéo externes (`#49`) :** Lecture d’épisodes locaux ou en streaming via `mpv`, `VLC`, lecteur personnalisé ou `ACTION_VIEW` Android (`FileProvider`).
- **Fiches animés hors ligne façon Mihon :** Persistance SQLite des fiches et couvertures locales + lecture locale corrigée sur disque PC et URIs `content://` Android.
- **Pont Seanime Android & moteur Aniyomi/Anikku :** Stabilisation de `SeanimeJsBridge`, prise en charge `FetchType.Seasons`, `getHosterList` v16, sélecteurs Jsoup étendus et classification propre des APKs `APIOnlyExtensionError`.
- **Vérifications WebView isolées façon Mihon :** `VerificationActivity` dédiée sur Android et fenêtre éphémère GTK3/WebKit2GTK / WebView2 / Chromium `--app` sur ordinateur.

---

## v0.2.0 — Première version majeure

*2026-11-23 · [Release GitHub](https://github.com/loeuf237/animelab/releases/tag/v0.2.0) · [SHA256SUMS.txt](https://github.com/loeuf237/animelab/releases/download/v0.2.0/SHA256SUMS.txt)*

- **Mises à jour intégrées vérifiées par SHA-256** (canaux Stable et Bêta).
- **Nouvelle carte héroïque Sombre & Claire** avec couverture ambiante floutée sur les 5 palettes.
- **Support Anime-Sama (`lien:` / `epsJeton` / `/api/lien.php`)** et import compatible Bot-Guard (Codeberg).
- **Isolation stricte des éditions VF / VOSTFR / VO** et résolution multi-saisons améliorée.
