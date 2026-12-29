---
title: Télécharger AnimeLab
description: Téléchargez AnimeLab v2.0.0 pour Android (APK ARM64 Complète, Standard, Core), Windows, Linux, macOS ou Docker avec vérification SHA-256 et Ed25519.
---

# Télécharger AnimeLab

Choisissez le paquet adapté à votre appareil. Chaque archive Desktop et chaque APK Android sont compilés dans des workflows GitHub Actions publics et publiés avec leurs empreintes `SHA256SUMS.txt` et signature Ed25519 (`SHA256SUMS.txt.sig`).

<DownloadCenter lang="fr" />

::: tip Première installation d'AnimeLab ?
Essayez notre **[Démo libre Open Animation (CC-BY)](/fr/demo)** (films officiels Blender Foundation + sous-titres EN/FR) pour tester lecteur, sous-titres et téléchargements MKV en 60 secondes sans aucun site tiers.
:::

## Quelle édition Android choisir ?

| Édition | Support APK Anikku | Dépôts inclus | Idéal pour |
| --- | --- | --- | --- |
| **Android — Complète** (`Android-arm64.apk`) | Oui (`:extension-runtime` isolé) | Bundle communautaire signé | Expérience complète via GitHub Releases / Obtainium |
| **Android — Standard** (`Android-standard-arm64.apk`) | Non (sans permission d’installation APK) | Bundle communautaire signé | Réduire les avertissements Google Play Protect |
| **Android — Core** (`Android-core-arm64.apk`) | Oui (`:extension-runtime` isolé) | **Zéro** (démarrage vierge) | N’ajouter que vos propres dépôts et médias locaux |

## Installation Android : Play Protect & Obtainium

- **APK ARM64 autonome (`Android 10+`) :** Embarque Python 3.15 (Chaquopy), FFmpeg/ffprobe et le shell Vue 3 (`SpaAssetInterceptor`) pour un lancement instantané sans aucun serveur PC.
- **Avertissement Google Play Protect :** AnimeLab étant open-source, distribué hors Google Play et intégrant un moteur Python/FFmpeg local, Play Protect peut afficher *« Appli dangereuse bloquée »* lors du sideloading. Si votre APK provient des releases GitHub officielles, touchez **Plus de détails → Installer quand même** uniquement pour cette installation — **ne désactivez jamais Play Protect globalement**.
- **Mises à jour automatiques via Obtainium :** Ajoutez `https://github.com/loeuf237/animelab` dans [Obtainium](https://obtainium.imranr.dev/) avec le filtre regex `AnimeLab-.*-Android-arm64\.apk` (ou `-standard-` / `-core-` selon votre édition) pour suivre automatiquement les releases GitHub signées.
- **Compatibilité des mises à niveau :** L’identifiant de paquet reste volontairement `com.animan.app` signé avec le certificat de production fixe (`bdfde1d5b941680c8efb28f8692d894294762a9ad02292805457d5a82a3160b5`), afin que les mises à jour sur place conservent votre bibliothèque, votre base SQLite et vos droits SAF.

## Ordinateur (`Windows · Linux · macOS`)

### Installeur rapide vérifié par SHA-256 (Linux x64 & macOS expérimental)

Prévisualisez la release, l'URL et le dossier cible sans rien modifier (`--dry-run`) :

```bash
curl -fsSL https://getanimelab.pages.dev/install.sh | bash -s -- --dry-run
```

Installez avec vérification automatique contre `SHA256SUMS.txt` sur GitHub Releases :

```bash
curl -fsSL https://getanimelab.pages.dev/install.sh | bash
```

*(Prend en charge `--version v2.0.0`, `--dir <chemin>` et `--uninstall`. Vous pouvez inspecter [install.sh](https://getanimelab.pages.dev/install.sh) avant exécution.)*

- **0 Mo de JVM empaqueté par défaut :** Les archives Desktop restent légères. AnimeLab utilise en priorité votre **Java 17+ système** pour les extensions Anikku complexes, ou propose l’installation en un clic du runtime JVM léger depuis **Launcher Desktop → Extensions** ou **Extensions → Anikku**.
- **Windows x64 :** Décompressez l’intégralité du `.zip` et lancez `AnimeLab.exe` (fenêtre native Edge WebView2, ou navigateur par défaut en secours). Les builds open-source n’étant pas encore signés commercialement, vérifiez `SHA256SUMS.txt` puis cliquez sur *Informations complémentaires → Exécuter quand même* si SmartScreen s’affiche.
- **Linux x64 :** Nécessite `glibc 2.39+`. Décompressez le `.tar.gz`, vérifiez le droit d’exécution (`chmod +x AnimeLab`) puis lancez `./AnimeLab`.
- **macOS (`arm64` & `x64` — Expérimental) :** Compilé automatiquement en CI GitHub Actions, non signé/notarié et **marqué `UNTESTED` sur matériel Apple réel**. Après extraction, retirez la quarantaine Gatekeeper avec `xattr -dr com.apple.quarantine AnimeLab.app`. Les retours de testeurs Mac sont bienvenus dans l’[issue #55](https://github.com/loeuf237/animelab/issues/55).

## Code source & Docker

Vous préférez déployer sur un NAS/VPS ou compiler depuis les sources en Python 3.15 ? Consultez le [Guide d’auto-hébergement](/fr/docs/guides/self-hosting).
