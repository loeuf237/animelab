# Votre première contribution à AnimeLab

[Français](first-contribution.md) | [English](first-contribution.en.md)

Choisissez une tâche ci-dessous et commentez son issue avec votre approche, votre
plateforme et l'aide souhaitée. Consultez les commentaires récents avant de
commencer pour éviter un travail en double. Le [suivi #12](https://github.com/loeuf237/animelab/issues/12)
recense également l'ensemble de la feuille de route.

Le mainteneur peut vous aider à cadrer le périmètre, repérer les fichiers et
lancer la suite locale (`uv run --locked python scripts/check.py all`). Un rapport
de test matériel ou une PR en brouillon suffit pour démarrer. Voir aussi le
[guide de contribution](../CONTRIBUTING.md).

État de référence au **28 décembre 2026** : release **[v2.0.0](https://github.com/loeuf237/animelab/releases/tag/v2.0.0)**
(**Python 3.15**, **Node.js 22.13+**, **uv**, **FFmpeg/ffprobe**, 7 palettes visuelles).
Indiquez toujours le tag ou le résultat de `git rev-parse HEAD` réellement testé.

## 1. Frontend & UX (`good first issue`)

- **[#57 — Code-splitting du bundle Vite](https://github.com/loeuf237/animelab/issues/57)** *(Priorité active)* :
  découper le bundle principal `frontend/` (routes lazy et chunks lourds) pour accélérer l'ouverture dans les WebViews Android et Desktop.
- **[#51 — Raccourcis clavier & Picture-in-Picture (PiP)](https://github.com/loeuf237/animelab/issues/51)** :
  ajouter les raccourcis clavier complets (`Espace`, flèches, `F`, `M`, etc.) et le mode PiP dans le lecteur intégré sur Desktop et Web.
- **[#78 — Modèles de nommage personnalisables (Plex / Jellyfin / Kodi)](https://github.com/loeuf237/animelab/issues/78)** :
  permettre à l'utilisateur de personnaliser le format de dossiers et noms de fichiers exportés.

**Validation locale :** `npm --prefix frontend run build` puis `uv run --locked python scripts/check.py frontend` (et `uv run --locked python scripts/i18n_sync.py check --strict-all` en cas d'ajout de chaînes traduites).

## 2. Tests matériel & hors-ligne (`help wanted` — aucun code requis)

- **[#55 — Validation sur Mac réel (Apple Silicon & Intel)](https://github.com/loeuf237/animelab/issues/55)** :
  nos binaires macOS `v2.0.0` sont compilés en CI mais encore marqués `UNTESTED`. Testez `AnimeLab-v2.0.0-macOS-arm64-UNTESTED.zip` ou `x64` après `xattr -dr com.apple.quarantine AnimeLab.app` et partagez un rapport court (lancement, WebView, lecture MKV, runtime JVM à la demande).
- **[#27 — Lecture hors-ligne Android en mode avion](https://github.com/loeuf237/animelab/issues/27)** *(Priorité active)* :
  vérifier le démarrage à froid, l'accès aux médias locaux/SAF, le changement de pistes audio/sous-titres MKV et la reprise de position sans connexion sur Android 10+ ARM64.

**Livrable :** un commentaire détaillé dans l'issue concernée (modèle, version OS, étapes observées, sans partager de cookies ni base personnelle).

## 3. Extensions & extracteurs vidéo (`good first issue` / `help wanted`)

- **[#62 — Extracteurs d'hébergeurs vidéo & secours d'embed](https://github.com/loeuf237/animelab/issues/62)** *(Priorité active)* :
  améliorer la résolution générique des flux vidéo et des variantes HLS/DASH dans l'écosystème compatible Aniyomi/Anikku/Seanime, tout en respectant la règle de cœur découplé (zéro site tiers en dur dans le dépôt principal).

## Proposer et recevoir une revue

Dans votre commentaire ou PR, précisez : tâche choisie, plateforme/version,
vérifications exécutées et aide attendue. Gardez chaque PR ciblée sur un seul
livrable.

Pour les questions ouvertes, privilégiez les [Discussions GitHub](https://github.com/loeuf237/animelab/discussions)
(ou le [groupe Telegram](https://t.me/AnimeLabGroup)). Les contributions acceptées
— code, tests matériel, traductions et documentation — sont créditées dans les
notes de version.
