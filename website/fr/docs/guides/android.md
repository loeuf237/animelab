---
title: Application Android autonome
description: Installer et configurer AnimeLab sur Android 10+ (ARM64) avec moteur Python embarqué, export SAF, lecteurs externes et mises à jour intégrées.
---

# Application Android autonome

AnimeLab sur Android est un **APK autonome** (`ARM64`, **Android 10 / API 29+**). Il embarque directement **Python 3.13**, **FastAPI** et **FFmpeg/ffprobe** sur votre téléphone — aucun serveur PC ni conteneur Docker requis.

## Installation

1. Téléchargez **`AnimeLab-v0.3.2-Android-arm64.apk`** depuis la page [Télécharger](/fr/download).
2. Ouvrez le fichier APK et autorisez l’installation depuis cette source si Android le demande.
3. Suivez les étapes de l’assistant initial (thème, dossier de destination, permissions facultatives).

::: tip Ouverture instantanée depuis la v0.3.2
Depuis la `v0.3.2`, l’interface Vue est servie immédiatement depuis les assets internes de l’APK (`SpaAssetInterceptor`) pendant que le moteur Python démarre en parallèle en arrière-plan.
:::

## Stockage & Export SAF

- **Travail privé :** Les téléchargements en cours, segments HLS et métadonnées SQLite restent dans le stockage privé de l’application pour résister aux coupures.
- **Export final :** Les vidéos MP4/MKV terminées et leurs sous-titres sont publiés atomiquement dans **`Downloads/AnimeLab`** (`MediaStore`) ou dans le dossier sélectionné via le **Storage Access Framework (SAF)**.
- **Reprise d’export :** Si un export échoue (ex. espace disque insuffisant), vous pouvez relancer l’export depuis l’onglet Téléchargements sans re-télécharger les segments vidéo.

## Lecteur intégré & Lecteurs externes

- **Lecteur WebView intégré :** Prend en charge le streaming HLS et les fichiers locaux / `content://` avec sélection de qualité, plein écran paysage et reprise mémorisée.
- **Lecteurs externes (`MPV`, `VLC`, `MX Player`, etc.) :** Configurez un lecteur externe pour lui transmettre l’URL du flux ou un URI `FileProvider` `content://` sécurisé ainsi que les pistes de sous-titres.

## Mises à jour intégrées

Lorsqu’une nouvelle version est disponible depuis **Paramètres → Général** (ou au démarrage) :

1. AnimeLab télécharge l’APK et vérifie son empreinte via `SHA256SUMS.txt`.
2. Il contrôle l’identifiant (`com.animan.app`) et la signature cryptographique avant d’ouvrir l’installeur Android (`PackageInstaller` / `ACTION_VIEW`) depuis l’activité au premier plan.
3. Si l’autorisation *Installer des applis inconnues* manque, AnimeLab vous redirige vers le réglage système et poursuit l’installation dès votre retour.

## Extensions Aniyomi & Seanime sur Android

- **APKs Aniyomi / Anikku :** Les builds embarquent l’hôte isolé `:extension-runtime` avec approbation explicite de signature/empreinte avant exécution et interception réseau contrôlée (`GatewayInterceptor`).
- **Extensions Seanime JS/TS :** Exécution via le pont WebView isolé `SeanimeJsBridge` (parité en amélioration continue dans `#63`).
- **Vérifications Cloudflare / Anti-bot :** La fenêtre intégrée `VerificationActivity` (`✕`, `←`, `→`, `↻`, `Terminer`) capture automatiquement les cookies de session dès la validation réussie.
