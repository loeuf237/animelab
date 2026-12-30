<div align="center">

<h1>AnimeLab</h1>

<p><strong>Téléchargeur d'animes auto-hébergé et mobile, gestionnaire de bibliothèque et lecteur hors-ligne.</strong></p>

<p>
  <a href="README.md">English</a> · <strong>Français</strong>
</p>

<p>
  <a href="https://getanimelab.pages.dev/fr/">Site officiel</a> ·
  <a href="https://getanimelab.pages.dev/fr/demo">Démo libre</a> ·
  <a href="https://github.com/loeuf237/animelab/releases/latest">Dernière version (v2.0.0)</a> ·
  <a href="https://discord.gg/uSDV9xkV5R">Discord</a> ·
  <a href="https://paypal.me/viny237">Soutenir</a> ·
  <a href="https://github.com/loeuf237/animelab/issues/12">Feuille de route (#12)</a>
</p>

<p>
  <a href="https://github.com/loeuf237/animelab/releases/tag/v2.0.0"><img src="https://img.shields.io/badge/release-v2.0.0-0ea5e9?style=flat-square" alt="Version v2.0.0"></a>
  <a href="https://github.com/loeuf237/animelab/actions"><img src="https://img.shields.io/github/actions/workflow/status/loeuf237/animelab/ci.yml?branch=main&style=flat-square" alt="Statut CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/licence-GPL--3.0--only-22c55e?style=flat-square" alt="Licence GPL-3.0-only"></a>
  <a href="https://discord.gg/uSDV9xkV5R"><img src="https://img.shields.io/badge/Discord-Rejoindre-5865F2?style=flat-square&logo=discord&logoColor=white" alt="Rejoindre Discord"></a>
  <a href="https://paypal.me/viny237"><img src="https://img.shields.io/badge/soutenir-PayPal-ec4899?style=flat-square&logo=paypal&logoColor=white" alt="Soutenir via PayPal"></a>
  <img src="https://img.shields.io/badge/plateformes-Windows%20%7C%20Linux%20%7C%20Android%20%7C%20macOS%20(exp.)-6366f1?style=flat-square" alt="Plateformes">
</p>

</div>

---

## Ce qu'AnimeLab est (et ce qu'il n'est pas)

- **Ce qu'il est :** Un gestionnaire de bibliothèque d'animes, téléchargeur par lots MKV multipistes et lecteur hors-ligne libre (**GPL-3.0-only**), autonome ou auto-hébergé sur **Android**, **Windows**, **Linux**, **macOS** et **Docker**. Tous vos fichiers (MKV/MP4, sous-titres, base SQLite) résident localement sur votre appareil ou votre serveur — **même si le projet s'arrête demain, votre bibliothèque reste 100 % à vous**.
- **Ce qu'il n'est pas :** AnimeLab n'est **pas** un hébergeur de contenu, n'est **pas** un service de streaming et n'a **aucune affiliation** avec des sites ou dépôts d'extensions tiers. Il ne contient **aucune publicité**, **aucune télémétrie** et n'impose **aucun compte cloud**.

---

## Aperçu visuel

Captures réalisées sur **Desktop (Anikku Sombre, Clair & Launcher Qt)** et **Android ARM64 (interface mobile Material 3)** illustrant **AnimeLab v2.0.0** — Flux, Bibliothèque, Fiche animé avec lecteur MKV multipistes, Extensions Anikku hybrides avec runtime JVM Desktop à la demande et file de téléchargement.

<div align="center">
  <img src="docs/showcase/animelab-overview.gif" alt="Démonstration AnimeLab v2.0.0 Desktop" width="100%">
  <p>
    <a href="docs/showcase/animelab-demo.mp4">Voir la démonstration Desktop (MP4)</a> ·
    <a href="docs/showcase/animelab-android.mp4">Voir la démonstration Mobile Android (MP4)</a>
  </p>
</div>

<details>
<summary>Galerie de captures (Desktop, Launcher Qt, Mobile Android &amp; Thèmes)</summary>

| Bibliothèque &amp; Auto-DL | Flux &amp; Historique compact |
| --- | --- |
| ![Bibliothèque](docs/showcase/08-library-autodl.png) | ![Flux](docs/showcase/03-home-dashboard.png) |

| Fiche animé (Anikku Sombre) | Extensions &amp; Runtime JVM à la demande |
| --- | --- |
| ![Fiche animé](docs/showcase/05-series-episode-selection.png) | ![Extensions](docs/showcase/09-extensions-explorer.png) |

| File de téléchargement | Launcher natif Qt Desktop |
| --- | --- |
| ![Téléchargements](docs/showcase/07-active-downloads.png) | ![Launcher](docs/showcase/01-desktop-admin.png) |

| Vues mobiles Android | Palettes de thèmes (Sombre, AMOLED, Clair) |
| --- | --- |
| ![Android](docs/showcase/10-mobile-android-views.png) | ![Thèmes](docs/showcase/11-themes-palettes.png) |

</details>

---

## Nouveautés de la v2.0.0

- **Moteur hybride Anikku Desktop & runtime JVM à la demande** : Décodage pur Python REST JSON/GraphQL + runtime JVM léger optionnel (0 Mo empaqueté par défaut, priorité au Java 17+ système, installation en 1 clic depuis le Launcher ou l’onglet Extensions).
- **Cœur découplé, édition Android `Core` & mises à jour OTA des extensions** : Nouvelle édition **Android Core** vierge sans dépôts préconfigurés, mise à jour automatique des extensions sans réinstaller l’application et installation automatique des extracteurs compagnons.
- **Lecteur MKV multipistes natif & notifications Android style 1DM** : Sélection native des pistes audio et sous-titres MKV sur Desktop (par défaut) et Android (y compris SAF), lecture locale prioritaire des épisodes téléchargés et notifications de téléchargement compactes.

Détails complets dans [docs/releases/v2.0.0.md](docs/releases/v2.0.0.md) (et [notes v1.0.0](docs/releases/v1.0.0.md)).

---

## Téléchargements (v2.0.0)

| Plateforme | Archive / Paquet | Notes |
| --- | --- | --- |
| **Android — Complète (ARM64)** | [`AnimeLab-v2.0.0-Android-arm64.apk`](https://github.com/loeuf237/animelab/releases/download/v2.0.0/AnimeLab-v2.0.0-Android-arm64.apk) | APK ARM64 signé avec support des extensions APK Anikku |
| **Android — Standard (ARM64)** | [`AnimeLab-v2.0.0-Android-standard-arm64.apk`](https://github.com/loeuf237/animelab/releases/download/v2.0.0/AnimeLab-v2.0.0-Android-standard-arm64.apk) | APK ARM64 signé sans Anikku ni permissions d’installation (recommandé face à Play Protect) |
| **Android — Core (ARM64)** | [`AnimeLab-v2.0.0-Android-core-arm64.apk`](https://github.com/loeuf237/animelab/releases/download/v2.0.0/AnimeLab-v2.0.0-Android-core-arm64.apk) | APK ARM64 vierge avec runtime Anikku et zéro dépôt préconfiguré |
| **Windows (x64)** | [`AnimeLab-v2.0.0-Desktop-Windows-x64.zip`](https://github.com/loeuf237/animelab/releases/download/v2.0.0/AnimeLab-v2.0.0-Desktop-Windows-x64.zip) | Fenêtre native WebView2 + lanceur (0 Mo JVM embarqué) |
| **Linux (x64)** | [`AnimeLab-v2.0.0-Linux-x64.tar.gz`](https://github.com/loeuf237/animelab/releases/download/v2.0.0/AnimeLab-v2.0.0-Linux-x64.tar.gz) | Bundle portable (`run.sh` / interface Web, 0 Mo JVM embarqué) |
| **macOS (Apple Silicon)** | [`AnimeLab-v2.0.0-macOS-arm64-UNTESTED.zip`](https://github.com/loeuf237/animelab/releases/download/v2.0.0/AnimeLab-v2.0.0-macOS-arm64-UNTESTED.zip) | **Expérimental** — compilé en CI, non testé sur Mac |
| **macOS (Intel x64)** | [`AnimeLab-v2.0.0-macOS-x64-UNTESTED.zip`](https://github.com/loeuf237/animelab/releases/download/v2.0.0/AnimeLab-v2.0.0-macOS-x64-UNTESTED.zip) | **Expérimental** — compilé en CI, non testé sur Mac |

<details>
<summary>Installation Android : Google Play Protect &amp; Obtainium</summary>

- **Avertissement Google Play Protect** : AnimeLab étant un projet open-source distribué hors Google Play, intégrant un moteur Python/FFmpeg local et le support optionnel des extensions APK, Play Protect peut afficher *« Appli dangereuse bloquée »* lors de l’installation. Si votre APK provient bien des releases GitHub officielles ci-dessus, touchez **Plus de détails → Installer quand même** uniquement pour cette installation — **ne désactivez jamais Google Play Protect globalement**.
- **Vérifier l’intégrité et le certificat** : Chaque release fournit `SHA256SUMS.txt` et sa signature Ed25519 `SHA256SUMS.txt.sig`. Les APK officiels sont toujours signés avec le certificat de production fixe SHA-256 `bdfde1d5b941680c8efb28f8692d894294762a9ad02292805457d5a82a3160b5` (permettant les mises à jour sur place sans désinstaller).
- **Mises à jour automatiques via Obtainium** : Ajoutez `https://github.com/loeuf237/animelab` dans [Obtainium](https://obtainium.imranr.dev/) avec le filtre d’APK regex `AnimeLab-.*-Android-arm64\.apk` pour suivre automatiquement les releases GitHub signées.

</details>

---

## Sources, extensions & vérification

- **Cœur découplé & mises à jour OTA des extensions** : Les sources officielles et extracteurs compagnons résident dans le dépôt signé [`loeuf237/animelab-sources`](https://github.com/loeuf237/animelab-sources) (fusionnés automatiquement à la release pour Desktop, Android **Complète** et **Standard**, et exclus de l'édition **Android Core**). Les extensions installées se mettent à jour **OTA** dans l'application sans réinstaller AnimeLab.
- **File de téléchargement & lecteur MKV multipistes** : File intelligente (pause/reprise, limite de débit, menu `⋮` de priorité par série, lots d'épisodes, muxing audio/sous-titres FFmpeg, notifications Android compactes style 1DM), suivi Auto-DL des favoris, lecture locale prioritaire des épisodes téléchargés et sélection native des **pistes multi-audio et sous-titres MKV** sur Desktop et Android (y compris SAF `content://`).
- **Dépôts Aniyomi / Anikku / Animiru** :
  - Import simultané d'un ou plusieurs dépôts ; l'actualisation préserve les versions installées et vos recettes personnalisées. Les extensions torrent affichent clairement *Bientôt disponible*.
  - **Desktop / Serveur (Moteur hybride)** : Combine un **interpréteur pur Python HTML, REST JSON & GraphQL** (zéro JVM) avec un **runtime JVM Desktop optionnel à la demande** (`desktop-extension-runtime`, **0 Mo empaqueté par défaut**). AnimeLab utilise en priorité votre **Java 17+ système**, et propose en 1 clic le téléchargement du pont léger (~20 Mo) ou d'un mini-JRE `jlink` (~45 Mo au total) depuis **Launcher Desktop → Extensions** ou **Extensions → Anikku**, avec activation à chaud — voir [moteur hybride Anikku & recettes](docs/extension-recipes.md).
  - **Android** : Exécute un hôte worker APK isolé `:extension-runtime` avec approbation explicite de confiance, support `HttpServer` loopback et résolution concurrente des hébergeurs — voir [utilisation et statut des extensions](docs/studies/aniyomi-anikku/UTILISATION.md).
- **Extensions Seanime (JavaScript / TypeScript)** : Moteur **V8 (`mini-racer`)** intégré sur Desktop/Serveur (`seanime_runtime.py`) complété par un pont JS `WebView` hors-écran intégré sur Android.
- **CloudStream (`.cs3`) & extracteurs d'hébergeurs (Feuille de route)** : Support `.cs3` prévu sur PC ([#64](https://github.com/loeuf237/animelab/issues/64)) et Android ([#65](https://github.com/loeuf237/animelab/issues/65)), compatibilité Anikku étendue ([#61](https://github.com/loeuf237/animelab/issues/61)) et extracteurs vidéo multi-hébergeurs ([#62](https://github.com/loeuf237/animelab/issues/62)).
- **Vérification anti-bot & proxys** : Vérification générique pilotée par manifest avec capture de cookies ([docs/browser-verification.md](docs/browser-verification.md)), `VerificationActivity` Android style Anikku, gestion isolée WebKitGTK / Edge WebView2 / Chromium sur Desktop et configuration proxy dans **Paramètres → Proxy & Réseau**.

---

## Serveur partagé & comptes

Un mode multi-utilisateurs optionnel offre des comptes gérés par administrateur, des codes d'invitation et de récupération, des permissions par rôle ainsi que des bibliothèques, sessions de sources et files de téléchargement privées par utilisateur. Il fonctionne depuis les sources, Docker ou localement via l'onglet **Authentification** du lanceur desktop, tandis que le mode mono-utilisateur personnel reste le comportement par défaut. Voir [configuration et sécurité du serveur partagé](docs/shared-server.md).

---

## Exécuter depuis les sources & Docker

**Depuis une release** : Téléchargez l'archive de votre système dans le tableau [Téléchargements](#téléchargements-v200), extrayez-la et lancez `AnimeLab` (fenêtre native ou `http://127.0.0.1:8080/app/`).

**Prérequis sources** : **Python 3.15** (`.python-version` utilise `3.15`), **Node.js 22 LTS (22.13+)** + `npm`, **FFmpeg / ffprobe** dans le `PATH`, et **[uv](https://docs.astral.sh/uv/getting-started/installation/)**.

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
| `ANIMELAB_DISABLE_DESKTOP_JVM` | Forcer le moteur Anikku pur Python (désactiver le worker JVM Desktop) | `false` |
| `ANIMELAB_JVM_JAVA` | Chemin explicite d'un exécutable Java 17+ pour le worker JVM Desktop | Détection auto |

- **Compatibilité historique** : Les variables `ANIMAN_*`, `~/.animan` et l'ID Android `com.animan.app` restent pris en charge pour des mises à jour sans rupture ([docs/legacy-identifiers.md](docs/legacy-identifiers.md)).
- **Suite CI locale** : Exécutez `uv run --locked python scripts/check.py all` (Ruff, mypy, ESLint, Prettier, build Vue, pytest et Playwright).

</details>

---

## Communauté, feuille de route & contribution

- **Communauté** : [Serveur Discord](https://discord.gg/uSDV9xkV5R) · [Groupe Telegram](https://t.me/AnimeLabGroup) · [Canal Telegram](https://t.me/animelabchannel) · [GitHub Discussions](https://github.com/loeuf237/animelab/discussions) · [CONTRIBUTORS.md](CONTRIBUTORS.md) · [CONTRIBUTING.md](CONTRIBUTING.md) ([English](CONTRIBUTING.en.md))
- **Feuille de route** : Suivie dans **[#12](https://github.com/loeuf237/animelab/issues/12)** — les 5 priorités actives sont **[#57](https://github.com/loeuf237/animelab/issues/57)** (code-splitting Vite), **[#25](https://github.com/loeuf237/animelab/issues/25)** (contrôles tactiles & fluidité Android), **[#27](https://github.com/loeuf237/animelab/issues/27)** (lecture hors-ligne Android), **[#61](https://github.com/loeuf237/animelab/issues/61)** (recettes DEX Anikku) et **[#62](https://github.com/loeuf237/animelab/issues/62)** (extracteurs vidéo).

---

## Licence

Distribué sous licence [GPL-3.0-only](LICENSE).
