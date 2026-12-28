---
title: Application Android autonome
description: Installer et configurer AnimeLab v2.0.0 sur Android 10+ (ARM64) avec moteur Python 3.15 embarqué, lecture MKV multipistes SAF, notifications 1DM et Obtainium.
---

# Application Android autonome

AnimeLab sur Android est un **APK autonome** (`ARM64`, **Android 10 / API 29+**, `targetSdk 36`). Il embarque directement **Python 3.15**, **FastAPI** et **FFmpeg/ffprobe** sur votre appareil — aucun serveur PC ni conteneur Docker n’est requis.

## Installation & Choix de l’édition

1. Téléchargez l’APK `v2.0.0` correspondant à votre besoin depuis la page [Télécharger](/fr/download) :
   - **Complète (`Android-arm64.apk`)** : Moteur embarqué + runtime d’extensions APK Anikku isolé.
   - **Standard (`Android-standard-arm64.apk`)** : Sans permissions d’installation d’APK pour limiter les alertes Play Protect.
   - **Core (`Android-core-arm64.apk`)** : Édition vierge avec runtime Anikku et **zéro** dépôt préconfiguré.
2. Ouvrez l’APK et autorisez *Installer des applis inconnues* si nécessaire. Si Google Play Protect affiche un avertissement pour une application open-source installée hors store, vérifiez `SHA256SUMS.txt` puis touchez **Plus de détails → Installer quand même** uniquement pour cette installation (ne désactivez jamais Play Protect globalement).
3. Complétez l’assistant initial (thème, dossier de téléchargement, notifications).

::: tip Ouverture instantanée & Démarrage paresseux
Le shell Vue 3 est servi instantanément depuis l’APK (`SpaAssetInterceptor`) sur l’onglet **Bibliothèque** pendant que Python 3.15 et FastAPI démarrent progressivement en arrière-plan.
:::

## Mises à jour automatiques (Obtainium ou installeur intégré)

- **Obtainium (recommandé) :** Ajoutez `https://github.com/loeuf237/animelab` dans [Obtainium](https://obtainium.imranr.dev/) avec le filtre regex `AnimeLab-.*-Android-arm64\.apk` (ou `-standard-` / `-core-`).
- **Installeur intégré :** Télécharge l’APK de la release, vérifie `SHA256SUMS.txt`, contrôle l’identifiant (`com.animan.app`) et le certificat de signature fixe (`bdfde1d5b941680c8efb28f8692d894294762a9ad02292805457d5a82a3160b5`), puis ouvre l’installeur Android depuis l’activité au premier plan.

## Stockage, Export SAF & Notifications style 1DM

- **Travail privé fiable :** Les téléchargements en cours, segments HLS et métadonnées SQLite restent dans le stockage privé pour résister aux coupures.
- **Export public automatique :** Les vidéos MKV/MP4 terminées et sous-titres sont publiés atomiquement dans **`Downloads/AnimeLab`** (`MediaStore`) ou dans votre dossier **Storage Access Framework (SAF)**, libérant automatiquement la copie privée.
- **Notifications compactes style 1DM :** Suivez vitesse, progression, ETA et actions Pause/Annuler ou *Tout suspendre* directement depuis la barre de notifications.

## Lecteur MKV multipistes & Lecteurs externes

- **Lecteur MKV multipistes natif :** Lit les flux HLS et fichiers locaux `content://` (SAF) avec changement natif des **pistes audio** et extraction des **sous-titres MKV embarqués** sans recopier la vidéo.
- **Lecture locale prioritaire :** Ouvrir un épisode déjà téléchargé depuis sa fiche lance immédiatement la copie locale.
- **Lecteurs externes (`MPV`, `VLC`, `MX Player`, etc.) :** Partagez l’URL du flux ou l’URI sécurisé `FileProvider` `content://` avec sous-titres vers votre lecteur Android habituel.

## Extensions Aniyomi / Anikku & Seanime sur Android

- **APKs Aniyomi / Anikku (`Complète` & `Core`) :** Exécution dans le processus worker isolé `:extension-runtime` avec approbation explicite de signature/SHA-256, support `HttpServer` loopback, résolution concurrente d’hébergeurs et médiation réseau `GatewayInterceptor`.
- **Mises à jour OTA des extensions :** Les extensions installées se mettent à jour dans l’application sans réinstaller AnimeLab, avec installation automatique des extracteurs compagnons dans `Core`.
- **Seanime JS/TS :** Exécution dans le pont WebView isolé `SeanimeJsBridge`.
- **Vérification anti-bot :** Fenêtre Material 3 `VerificationActivity` (`✕`, `←`, `→`, `↻`, effacer les cookies, `Terminer`) qui capture proprement la session et reprend automatiquement recherche ou téléchargement.
