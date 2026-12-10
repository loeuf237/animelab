<div align="center">

<h1>AnimeLab</h1>

<p><strong>Téléchargeur d'animes auto-hébergé et mobile, gestionnaire de bibliothèque et lecteur hors-ligne.</strong></p>

<p>
  <a href="README.md">English</a> · <strong>Français</strong>
</p>

<p>
  <a href="https://getanimelab.pages.dev">Site officiel</a> ·
  <a href="https://github.com/loeuf237/animelab/releases/latest">Dernière version (v0.4.0)</a> ·
  <a href="docs/releases/v0.4.0.md">Notes de version</a> ·
  <a href="https://github.com/loeuf237/animelab/issues/12">Feuille de route (#12)</a>
</p>

<p>
  <a href="https://github.com/loeuf237/animelab/releases/tag/v0.4.0"><img src="https://img.shields.io/badge/release-v0.4.0-0ea5e9?style=flat-square" alt="Version v0.4.0"></a>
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
      <img src="docs/showcase/11-themes-palettes.png" alt="5 palettes de couleurs + mode clair">
      <br><sub><strong>Diversité des thèmes</strong> — AMOLED, Teal, Classic, Lavender, Ember & Clair</sub>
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

## Nouveautés de la v0.4.0

- **APK Android allégé** : Taille de l'APK `arm64` réduite à **55,1 Mo** (**-41,65 %** par rapport à la `v0.3.2`) avec moteur Python embarqué optimisé.
- **Vérification anti-bot fiable sur toutes les plateformes** : Pré-vérification silencieuse à l'ouverture des sources, bouton dédié non bloquant sur la page d'accueil et gestion isolée WebView système / Edge / Chromium sous Windows, Linux et Android.
- **Thème AMOLED & 5 palettes** : Noir absolu `#000000` (AMOLED) ainsi que Classic, Teal, Lavender, Ember et un mode Clair contrasté.
- **Téléchargements & fusion FFmpeg** : Extraction résiliente (HLS / hébergeurs / segments), limitation de bande passante en direct et fusion matérielle des sous-titres.

Détails complets dans [docs/releases/v0.4.0.md](docs/releases/v0.4.0.md).

---

## Téléchargements (v0.4.0)

| Plateforme | Archive / Paquet | Notes |
| --- | --- | --- |
| **Windows (x64)** | [`AnimeLab-v0.4.0-Windows-x64.zip`](https://github.com/loeuf237/animelab/releases/download/v0.4.0/AnimeLab-v0.4.0-Windows-x64.zip) | Fenêtre native WebView2 + lanceur |
| **Linux (x64)** | [`AnimeLab-v0.4.0-Linux-x64.tar.gz`](https://github.com/loeuf237/animelab/releases/download/v0.4.0/AnimeLab-v0.4.0-Linux-x64.tar.gz) | Bundle portable (`run.sh` / interface Web) |
| **Android (ARM64)** | [`AnimeLab-v0.4.0-Android-arm64.apk`](https://github.com/loeuf237/animelab/releases/download/v0.4.0/AnimeLab-v0.4.0-Android-arm64.apk) | `55,1 Mo` — testé sur ARM64 et Waydroid |
| **macOS (Apple Silicon)** | [`AnimeLab-v0.4.0-macOS-arm64-UNTESTED.zip`](https://github.com/loeuf237/animelab/releases/download/v0.4.0/AnimeLab-v0.4.0-macOS-arm64-UNTESTED.zip) | **Expérimental** — compilé en CI, non testé sur Mac |
| **macOS (Intel x64)** | [`AnimeLab-v0.4.0-macOS-x64-UNTESTED.zip`](https://github.com/loeuf237/animelab/releases/download/v0.4.0/AnimeLab-v0.4.0-macOS-x64-UNTESTED.zip) | **Expérimental** — compilé en CI, non testé sur Mac |

---

## Fonctionnalités principales

- **Moteur multi-sources** : Sources intégrées (`VoirAnime`, `AnimePahe`, `French-Stream`, `French-Manga`, etc.) et import de dépôts Aniyomi / Yūzōnō.
- **File d'attente intelligente** : Pause, reprise, limitation de vitesse, priorisation, téléchargement par lot et muxing FFmpeg automatique.
- **Bibliothèque Auto-DL** : Surveille vos séries favorites et récupère automatiquement les nouveaux épisodes.
- **Interface personnalisable** : Français et anglais complets, mode Clair / Sombre / Système et 5 palettes d'accentuation.

---

## Démarrage rapide

### Depuis une release
1. Téléchargez le paquet correspondant à votre système dans le tableau [Téléchargements](#téléchargements-v040) (ou installez l'APK Android).
2. Extrayez l'archive et lancez `AnimeLab` (interface native ou `http://127.0.0.1:8080/app/`).

### Depuis les sources (Python 3.11+ & Node.js 20+)
```bash
git clone https://github.com/loeuf237/animelab.git
cd animelab
pip install -r requirements.txt
npm --prefix frontend install && npm --prefix frontend run build
python3 run.py
```

### Docker
```bash
docker compose up -d
```

---

## Feuille de route & Contribution

Le suivi général est centralisé dans l'issue **[#12](https://github.com/loeuf237/animelab/issues/12)**. Les **5 priorités actives** pour la suite sont :

- **[#57](https://github.com/loeuf237/animelab/issues/57)** — Découpage du bundle Vite (code-splitting) et performances frontend
- **[#25](https://github.com/loeuf237/animelab/issues/25)** — Contrôles tactiles du lecteur Android et fluidité UI
- **[#27](https://github.com/loeuf237/animelab/issues/27)** — Lecture hors-ligne des téléchargements sur Android
- **[#61](https://github.com/loeuf237/animelab/issues/61)** — Recettes de compatibilité DEX Anikku / Aniyomi
- **[#62](https://github.com/loeuf237/animelab/issues/62)** — Couverture et fiabilité des extracteurs vidéo

Les signalements de bugs et pull requests sont les bienvenus !

---

## Licence

Distribué sous licence [GPL-3.0-only](LICENSE).
