---
title: Télécharger AnimeLab
description: Téléchargez la dernière version d’AnimeLab pour Android (APK ARM64), Windows, Linux, macOS ou Docker avec empreintes SHA-256 vérifiées.
---

# Télécharger AnimeLab

Choisissez le paquet adapté à votre appareil. Chaque archive desktop et chaque APK Android sont générés par GitHub Actions et publiés avec leurs empreintes vérifiables `SHA256SUMS.txt`.

<DownloadCenter lang="fr" />

## Notes de mise à niveau & Plateformes

::: warning Mise à jour depuis la v0.2.0 ou v0.3.0
Les versions `v0.2.0` et `v0.3.0` utilisaient l’ancien mécanisme de lancement des mises à jour. Installez la **`v0.3.1` ou plus récente (`v0.3.2`) manuellement une fois** (APK ou archive desktop) pour activer l’installeur intégré corrigé pour toutes les futures versions.
:::

### Android (`ARM64 · Android 10+`)

- **APK autonome :** Inclut le moteur Python 3.13 / Chaquopy, FFmpeg/ffprobe et l’interface Vue hors ligne — aucun serveur PC requis.
- **Shell SPA instantané (`v0.3.2`) :** L’interface s’affiche dès l’ouverture depuis les ressources de l’APK pendant que le moteur Python démarre en arrière-plan.
- **Compatibilité des mises à niveau :** L’identifiant applicatif reste volontairement `com.animan.app` pour préserver votre bibliothèque, vos téléchargements et vos autorisations de dossier SAF lors des mises à jour.

### Ordinateur (`Windows · Linux · macOS`)

- **Windows x64 :** Décompressez l’intégralité du `.zip` et lancez `AnimeLab.exe`. Utilise Microsoft Edge WebView2 (ou votre navigateur par défaut en secours).
- **Linux x64 :** Nécessite `glibc 2.35+` (Ubuntu 22.04+, Debian 12+, Fedora 36+). Décompressez l’archive `.tar.gz`, vérifiez le droit d’exécution (`chmod +x AnimeLab`) puis lancez `./AnimeLab`.
- **macOS (`arm64` et `x64`) :** Compilés en CI GitHub Actions, non signés/notariés et **marqués `UNTESTED` sur matériel Apple réel**. En cas de blocage Gatekeeper, exécutez `xattr -dr com.apple.quarantine AnimeLab.app`.

### Code source & Docker

Vous préférez déployer sur un NAS, un VPS ou compiler depuis les sources ? Consultez le [Guide d’auto-hébergement](/fr/docs/guides/self-hosting).
