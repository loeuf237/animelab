---
title: Bien démarrer
description: "Guide de prise en main d’AnimeLab : premier démarrage, palettes visuelles, téléchargements par lots, Auto-DL et lecteurs vidéo."
---

# Bien démarrer avec AnimeLab

Bienvenue sur **AnimeLab**. Que vous utilisiez l’APK Android, la version Desktop ou le conteneur Docker, l’interface et les fonctionnalités restent identiques.

## Configuration initiale

Au premier lancement, un assistant rapide vous permet de régler :

1. **Vérification des mises à jour (facultative) :** Interroge GitHub Releases sans rien télécharger sans votre accord. Lors des lancements suivants, l’entrée dans la bibliothèque est immédiate et les mises à jour s’affichent via une bannière discrète.
2. **Thème & Langue :** Mode **Sombre**, **Clair** ou **Système**, **5 palettes** (`Classique`, `Teal`, `Lavande`, `Ambre/Ember`, `AMOLED`) et bascule instantanée **Français / Anglais**.
3. **Dossier des téléchargements :**
   - Sur **Ordinateur / Docker**, choisissez le dossier cible (par défaut `~/Downloads/AnimeLab`).
   - Sur **Android**, utilisez `Downloads/AnimeLab` ou accordez l’accès à un sous-dossier personnalisé (`Documents/AnimeLab`, carte SD…) via le sélecteur système.
4. **Permissions Android facultatives :** Autorisation d’installation d’extensions APK / mises à jour, notifications d’avancement et activité en arrière-plan illimitée.

## Navigation & Recherche rapide (`Ctrl + K` / `Cmd + K`)

- L’**Accueil** regroupe les dernières sorties par source et vos reprises récentes.
- Sur PC et Web, appuyez sur `Ctrl + K` (ou `Cmd + K`) n’importe où pour lancer la recherche globale instantanée.

## Téléchargements parallèles & Isolation VF / VOSTFR / VO

AnimeLab isole strictement les éditions **`VF`**, **`VOSTFR`** et **`VO`** par identité et chemin de fichier pour qu’une langue n’écrase jamais l’autre :

- Ouvrez une fiche animé et cliquez sur **Téléchargement par lots** (ou téléchargez épisode par épisode).
- Choisissez votre format de sortie :
  - **MKV (sous-titres intégrés / softsub)** : rapide, sans ré-encodage vidéo.
  - **MP4 (sous-titres incrustés / hardsub)** : compatibilité maximale sur TV et lecteurs simples.
- Réordonnez la file par glisser-déposer, mettez en pause/reprenez sans perte et plafonnez la bande passante dans **Téléchargements**.

## Bibliothèque hors ligne & Auto-DL

1. Ajoutez un animé à vos **Favoris** : sa fiche complète et sa couverture sont enregistrées localement dans SQLite pour rester accessibles même hors connexion.
2. Activez **`Auto-DL`** par série pour récupérer automatiquement les nouveaux épisodes publiés.
3. Activez le **nommage Plex / Jellyfin** dans **Paramètres → Téléchargements** si vous souhaitez classer vos vidéos directement pour un serveur multimédia.

## Aperçu de l’interface

<ShowcaseGallery lang="fr" />
