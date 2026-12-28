---
title: Bien démarrer
description: "Guide de prise en main d’AnimeLab v2.0.0 : premier démarrage, 7 palettes, 10 langues, téléchargements MKV multipistes, Auto-DL et lecture locale prioritaire."
---

# Bien démarrer avec AnimeLab

Bienvenue sur **AnimeLab v2.0.0**. Que vous utilisiez l’APK Android autonome, une archive Desktop ou un serveur Docker auto-hébergé, l’interface et l’expérience hors-ligne restent identiques.

## Configuration initiale

Au premier lancement, un assistant rapide vous aide à régler :

1. **Vérification des mises à jour (facultative) :** Interroge GitHub Releases sans rien télécharger sans votre accord. Aux lancements suivants, l’application s’ouvre immédiatement sur votre **Bibliothèque** pendant que les vérifications s’exécutent en arrière-plan.
2. **Thème & Langue :** Mode **Sombre**, **Clair** ou **Système**, **7 palettes de couleurs** (dont `Anikku Dark`, `AMOLED`, `Teal`, `Lavande`, etc.) et **10 langues** prises en charge.
3. **Dossier des téléchargements :**
   - Sur **Ordinateur / Docker**, choisissez le dossier cible (par défaut `~/Downloads/AnimeLab`).
   - Sur **Android**, utilisez `Downloads/AnimeLab` ou accordez un dossier personnalisé (`Documents/AnimeLab`, carte SD…) via le sélecteur système **SAF**.
4. **Permissions Android facultatives :** Notifications (suivi compact style 1DM), exécution en arrière-plan non restreinte pour les longues files, et installation d’APK (uniquement sur `Complète` / `Core` si vous installez des extensions APK Anikku).

## Navigation Bibliothèque d’abord & Recherche rapide (`Ctrl + K` / `Cmd + K`)

- **Bibliothèque** s’ouvre en premier dès le lancement pour accéder immédiatement à vos séries et épisodes téléchargés, même hors connexion ou en mode avion.
- **Flux** se charge paresseusement en arrière-plan pour afficher vos reprises récentes et les dernières sorties de vos dépôts actifs.
- Appuyez sur `Ctrl + K` (ou `Cmd + K` sur macOS) n’importe où sur Desktop/Web pour rechercher instantanément une série.

## Téléchargements parallèles & MKV multipistes

AnimeLab isole strictement les éditions **`VF`**, **`VOSTFR`** et **`VO`** par identité et chemin de fichier pour qu’une langue n’écrase jamais l’autre :

- Ouvrez une fiche animé pour télécharger un épisode ou une plage complète par lots.
- Choisissez votre format de sortie :
  - **MKV multipistes (sous-titres intégrés / softsub)** : multiplexe proprement audio et sous-titres via FFmpeg sans ré-encodage vidéo (rapide et sans perte).
  - **MP4 (sous-titres incrustés / hardsub)** : compatibilité universelle TV/lecteurs (avec accélération matérielle GPU optionnelle).
- Pilotez la file en direct : pause/reprise, limite de débit globale, priorité par série via le menu `⋮` et notifications compactes style 1DM sur Android.

## Lecteur intégré local-first & Lecteurs externes

- **Lecture locale prioritaire :** Cliquer sur un épisode déjà téléchargé depuis sa fiche lance directement le fichier local au lieu de streamer.
- **Lecteur MKV multipistes natif (par défaut sur Desktop & Android) :** Changez de piste audio et de sous-titres MKV directement dans le lecteur intégré — y compris depuis le stockage SAF `content://` d’Android sans recopie.
- **Lecteurs externes :** Transférez à tout moment un épisode vers `mpv`, `VLC` ou votre lecteur Android préféré.

## Bibliothèque hors-ligne & Auto-DL

1. Ajoutez une série à votre **Bibliothèque** : sa fiche détaillée et sa couverture sont enregistrées localement dans SQLite pour rester consultables hors connexion.
2. Activez **`Auto-DL`** par série selon votre langue/édition préférée.
3. Activez le **nommage Plex / Jellyfin** dans **Paramètres → Téléchargements** pour structurer automatiquement vos dossiers pour un serveur média.

## Aperçu de l’interface

<ShowcaseGallery lang="fr" />
