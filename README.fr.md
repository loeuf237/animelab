<div align="center">

<h1>AnimeLab</h1>

<p><strong>Téléchargeur d'animes auto-hébergé et mobile, gestionnaire de bibliothèque et lecteur hors-ligne.</strong></p>

<p>
  <a href="README.md">English</a> · <strong>Français</strong>
</p>

<p>
  <a href="https://getanimelab.pages.dev">Site officiel</a> ·
  <a href="https://github.com/loeuf237/animelab/releases/latest">Dernière version (v0.4.10)</a> ·
  <a href="docs/releases/v0.4.10.md">Notes de version</a> ·
  <a href="https://github.com/loeuf237/animelab/issues/12">Feuille de route (#12)</a>
</p>

<p>
  <a href="https://github.com/loeuf237/animelab/releases/tag/v0.4.10"><img src="https://img.shields.io/badge/release-v0.4.10-0ea5e9?style=flat-square" alt="Version v0.4.10"></a>
  <a href="https://github.com/loeuf237/animelab/actions"><img src="https://img.shields.io/github/actions/workflow/status/loeuf237/animelab/ci.yml?branch=main&style=flat-square" alt="Statut CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/licence-GPL--3.0--only-22c55e?style=flat-square" alt="Licence GPL-3.0-only"></a>
  <img src="https://img.shields.io/badge/plateformes-Windows%20%7C%20Linux%20%7C%20Android%20%7C%20macOS%20(exp.)-6366f1?style=flat-square" alt="Plateformes">
</p>

</div>

---

## Aperçu visuel

Captures réalisées sur **Linux (thème AMOLED)** et **Android ARM64 (Waydroid)** avec des sources réelles (`VoirAnime`, `Anime-Sama`), des téléchargements complets de bout en bout et la présentation des thèmes.

<div align="center">
  <img src="docs/showcase/animelab-overview.gif" alt="Démonstration AnimeLab v0.4.0 Linux AMOLED" width="100%">
  <p>
    <a href="docs/showcase/animelab-demo.mp4">Voir la vidéo complète Desktop (MP4)</a> ·
    <a href="docs/showcase/animelab-android.mp4">Voir la vidéo complète Android Waydroid (MP4)</a>
  </p>
</div>

### Interface Desktop (AMOLED par défaut & thèmes)

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/showcase/03-home-dashboard.png" alt="Accueil AMOLED">
      <br><sub><strong>Accueil</strong> — Reprise récente, favoris et dernières sorties</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/showcase/04-quick-search.png" alt="Recherche rapide Ctrl+K">
      <br><sub><strong>Recherche rapide (Ctrl+K)</strong> — Recherche multi-sources instantanée</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/showcase/06-batch-download-modal.png" alt="Détail série et téléchargement groupé">
      <br><sub><strong>Fiche série & Téléchargement groupé</strong> — Sélection par plage en un clic</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/showcase/07a-downloads-overview.png" alt="File des téléchargements">
      <br><sub><strong>Téléchargements</strong> — Progression temps réel, limiteur de débit et reprises</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/showcase/08-library-autodl.png" alt="Bibliothèque et Auto-DL">
      <br><sub><strong>Bibliothèque & Auto-DL</strong> — Suivi automatique des nouveaux épisodes</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/showcase/09b-extensions-actions.png" alt="Catalogue des extensions">
      <br><sub><strong>Extensions</strong> — Sources intégrées et dépôts Aniyomi / Yūzōnō</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/showcase/12-settings-downloads-subtitles.png" alt="Paramètres Généraux et Téléchargements">
      <br><sub><strong>Paramètres</strong> — Thèmes, concurrence, allocation CPU et sous-titres</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/showcase/11-themes-palettes.png" alt="7 palettes de couleurs + mode clair">
      <br><sub><strong>Diversité des thèmes</strong> — AMOLED, Sarcelle, Indigo, Classic, Lavender, Ember & Clair</sub>
    </td>
  </tr>
</table>

### Interface Mobile (Android ARM64 / Waydroid)

<div align="center">
  <img src="docs/showcase/10-mobile-android-views.png" alt="Vues Android ARM64 AMOLED" width="100%">
</div>

<details>
<summary>Parcours animé sur Android Waydroid (GIF)</summary>
<div align="center">
  <br>
  <img src="docs/showcase/animelab-android.gif" alt="Parcours AnimeLab Android ARM64 Waydroid" width="380">
</div>
</details>

---

## Nouveautés de la v0.4.10

- **Interface multilingue (10 langues + RTL)** : Migration complète vers `vue-i18n` avec support FR, EN, ES, DE, IT, PT-BR, JA, ZH-Hans, RU et AR.
- **SDK Sources natives & import local** : Mise à jour/activation individuelle des sources intégrées et import de recettes `.json` ou scripts Python `.py` ([guide de création](docs/CREATING_SOURCES.md)).
- **Démarrage instantané sur la Bibliothèque & Hub Mobile Material 3** : Chargement paresseux optimisé même sur connexions lentes et nouveaux thèmes **Sarcelle (Teal)** et **Indigo**.
- **Qualités multiples `.m3u8` & fiabilité Android/Desktop** : Sélection de résolution HLS dédiée (`1080p`/`720p`/`480p`), barre de progression French-Manga calibrée en direct, correction de vérification AnimePahe/FFmpeg et WebView intégrée Android.

Détails complets dans [docs/releases/v0.4.10.md](docs/releases/v0.4.10.md).

---

## Téléchargements (v0.4.10)

| Plateforme | Archive / Paquet | Notes |
| --- | --- | --- |
| **Windows (x64)** | [`AnimeLab-v0.4.10-Windows-x64.zip`](https://github.com/loeuf237/animelab/releases/download/v0.4.10/AnimeLab-v0.4.10-Windows-x64.zip) | Fenêtre native WebView2 + lanceur |
| **Linux (x64)** | [`AnimeLab-v0.4.10-Linux-x64.tar.gz`](https://github.com/loeuf237/animelab/releases/download/v0.4.10/AnimeLab-v0.4.10-Linux-x64.tar.gz) | Bundle portable (`run.sh` / interface Web) |
| **Android (ARM64)** | [`AnimeLab-v0.4.10-Android-arm64.apk`](https://github.com/loeuf237/animelab/releases/download/v0.4.10/AnimeLab-v0.4.10-Android-arm64.apk) | APK ARM64 signé — testé sur appareil physique et Waydroid |
| **macOS (Apple Silicon)** | [`AnimeLab-v0.4.10-macOS-arm64-UNTESTED.zip`](https://github.com/loeuf237/animelab/releases/download/v0.4.10/AnimeLab-v0.4.10-macOS-arm64-UNTESTED.zip) | **Expérimental** — compilé en CI, non testé sur Mac |
| **macOS (Intel x64)** | [`AnimeLab-v0.4.10-macOS-x64-UNTESTED.zip`](https://github.com/loeuf237/animelab/releases/download/v0.4.10/AnimeLab-v0.4.10-macOS-x64-UNTESTED.zip) | **Expérimental** — compilé en CI, non testé sur Mac |

---

## Sources, extensions & vérification

- **Sources intégrées & pipeline de téléchargement** : Sources natives (`VoirAnime`, `AnimePahe`, `French-Stream`, `French-Manga`, etc.), file intelligente (pause/reprise, limite de débit, téléchargement par lot, muxing FFmpeg des sous-titres) et suivi Auto-DL des favoris.
- **Dépôts Aniyomi / Anikku / Animiru** :
  - Import simultané d'un ou plusieurs dépôts ; l'actualisation des catalogues préserve les versions installées et vos recettes personnalisées.
  - **Desktop / Serveur** : extrait les sélecteurs DEX, URLs et constantes de requêtes depuis les APKs vers des plans sérialisables `SourceRecipe` exécutés par le moteur Python partagé (épisodes AJAX, catalogues JSON, tableaux littéraux, extraction HTML et base `lien:` / `epsJeton` d'Anime-Sama). Le bytecode Kotlin compilé arbitraire ou chiffré ne peut pas être exécuté directement sur PC — voir [exécution des recettes et limites](docs/extension-recipes.md).
  - **Android** : exécute un hôte worker APK isolé `:extension-runtime` avec approbation explicite de confiance — voir [utilisation et statut des extensions](docs/studies/aniyomi-anikku/UTILISATION.md).
- **Extensions Seanime (JavaScript / TypeScript)** : Moteur **V8 (`mini-racer`)** intégré sur Desktop/Serveur (`seanime_runtime.py`) pour parcourir les catalogues, installer les extensions, exécuter recherche/tests locaux, streamer et télécharger, complété par un pont JS `WebView` hors-écran intégré sur Android.
- **CloudStream (`.cs3`) & extracteurs d'hébergeurs (Feuille de route)** : Support `.cs3` prévu sur PC ([#64](https://github.com/loeuf237/animelab/issues/64)) et Android ([#65](https://github.com/loeuf237/animelab/issues/65)), compatibilité DEX Anikku étendue ([#61](https://github.com/loeuf237/animelab/issues/61)) et extracteurs vidéo multi-hébergeurs ([#62](https://github.com/loeuf237/animelab/issues/62)).
- **Vérification anti-bot & proxys** : Vérification contrôlée avec capture de cookies ([docs/browser-verification.md](docs/browser-verification.md)), pré-vérification silencieuse en arrière-plan, WebView système temporaire sur Android, gestion isolée WebView natif / Edge / Chromium sur Desktop et configuration proxy dans **Paramètres → Proxy & Réseau**.

---

## Serveur partagé & comptes

Un mode multi-utilisateurs optionnel offre des comptes gérés par administrateur, des codes d'invitation et de récupération, des permissions par rôle ainsi que des bibliothèques, sessions de sources et files de téléchargement privées par utilisateur. Il fonctionne depuis les sources, Docker ou localement via l'onglet **Authentification** du lanceur desktop, tandis que le mode mono-utilisateur personnel reste le comportement par défaut. Voir [configuration et sécurité du serveur partagé](docs/shared-server.md).

---

## Exécuter depuis les sources & Docker

**Depuis une release** : Téléchargez l'archive de votre système dans le tableau [Téléchargements](#téléchargements-v0410), extrayez-la et lancez `AnimeLab` (fenêtre native ou `http://127.0.0.1:8080/app/`).

**Prérequis sources** : **Python 3.12 ou 3.13** (`.python-version` utilise `3.13`), **Node.js 22 LTS (22.13+)** + `npm`, **FFmpeg / ffprobe** dans le `PATH`, et **[uv](https://docs.astral.sh/uv/getting-started/installation/)**.

```bash
git clone https://github.com/loeuf237/animelab.git
cd animelab
uv sync --locked
npm --prefix frontend ci && npm --prefix frontend run build

# Serveur Web (http://localhost:8080/app/)
uv run --locked python run.py

# Ou lanceur Desktop (Linux & Windows)
uv sync --locked --group desktop
uv run --locked --group desktop python desktop.py
```

**Docker** : `docker compose up -d --build --wait` — embarque le backend Python, l'interface Vue compilée, FFmpeg et les volumes persistants ([guide Docker](docs/docker.md)).

<details>
<summary>Variables d'environnement & vérifications locales</summary>

| Variable | Rôle | Défaut |
| --- | --- | --- |
| `ANIMELAB_HOST` | Adresse d'écoute du serveur | `127.0.0.1` |
| `ANIMELAB_PORT` | Port HTTP du serveur | `8080` |
| `ANIMELAB_ALLOWED_HOSTS` | En-têtes HTTP `Host` acceptés (séparés par virgules) | `127.0.0.1,localhost` |
| `ANIMELAB_DOWNLOAD_DIR` | Dossier de téléchargement par défaut | `~/Downloads/AnimeLab` |
| `ANIMELAB_RELOAD` | Rechargement automatique en développement | `true` |
| `ANIMELAB_CHROMIUM_PATH` | Binaire Chromium pour la vérification manuelle | Détection auto |
| `ANIMELAB_CHROMIUM_HEADLESS` | Lancer Chromium de vérification en mode headless | `false` |

- **Compatibilité historique** : Les variables `ANIMAN_*`, `~/.animan` et l'ID Android `com.animan.app` restent pris en charge pour des mises à jour sans rupture ([docs/legacy-identifiers.md](docs/legacy-identifiers.md)).
- **Suite CI locale** : Exécutez `uv run --locked python scripts/check.py all` (Ruff, mypy, ESLint, Prettier, build Vue, pytest et Playwright).

</details>

---

## Communauté, feuille de route & contribution

- **Communauté** : [Groupe Telegram](https://t.me/AnimeLabGroup) · [Canal Telegram](https://t.me/animelabchannel) · [GitHub Discussions](https://github.com/loeuf237/animelab/discussions) · [CONTRIBUTING.md](CONTRIBUTING.md) ([English](CONTRIBUTING.en.md))
- **Feuille de route** : Suivie dans **[#12](https://github.com/loeuf237/animelab/issues/12)** — les 5 priorités actives sont **[#57](https://github.com/loeuf237/animelab/issues/57)** (code-splitting Vite), **[#25](https://github.com/loeuf237/animelab/issues/25)** (contrôles tactiles & fluidité Android), **[#27](https://github.com/loeuf237/animelab/issues/27)** (lecture hors-ligne Android), **[#61](https://github.com/loeuf237/animelab/issues/61)** (recettes DEX Anikku) et **[#62](https://github.com/loeuf237/animelab/issues/62)** (extracteurs vidéo).

---

## Licence

Distribué sous licence [GPL-3.0-only](LICENSE).
