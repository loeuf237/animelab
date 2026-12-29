---
title: Venir d'Aniyomi, Anikku, Animiru ou Seanime
description: Comment réutiliser vos dépôts Aniyomi/Anikku et extensions Seanime JS/TS dans AnimeLab v2.0.0 sur ordinateur, Docker et Android.
---

# Vous venez d'Aniyomi, Anikku, Animiru ou Seanime ?

Vous n'avez pas besoin de tout reconfigurer pour essayer AnimeLab. L'application est conçue pour réutiliser directement vos dépôts **`index.min.json`** compatibles **Aniyomi / Anikku / Animiru** ainsi que vos marketplaces **Seanime** (JavaScript/TypeScript) — sur **ordinateur**, **Docker** et **Android**.

## Étape 1 : Tester d'abord sans aucun dépôt externe (Démo libre CC-BY)

Vous voulez vérifier la lecture MKV, le muxing multi-sous-titres et les téléchargements hors-ligne avant d'importer un dépôt tiers ?

1. Ouvrez **Extensions → Seanime** dans AnimeLab.
2. Cliquez sur **Charger la démo libre** (ou collez `https://getanimelab.pages.dev/demo/open-animation.json`).
3. Recherchez **`Sintel`**, **`Big Buck Bunny`**, **`Elephants Dream`** ou **`Tears of Steel`** (films ouverts officiels Creative Commons de la Blender Foundation) pour tester streaming, sous-titres `.vtt` EN/FR et téléchargement MKV local en moins d'une minute.

## Étape 2 : Importer vos dépôts Aniyomi / Anikku / Animiru

1. Ouvrez **Extensions → Anikku**.
2. Ajoutez une ou plusieurs URLs `index.min.json` (l'import multi-dépôts concurrent préserve vos versions installées et vos recettes personnalisées lors des actualisations).
3. **Sur Android (`Complète` ou `Core`) :** Installez l'APK d'une extension et approuvez une seule fois son certificat de signature / empreinte SHA-256. Elle s'exécute ensuite dans le processus isolé `:extension-runtime`.
4. **Sur Ordinateur & Docker (`Windows` / `Linux` / `macOS` / `Docker`) :**
   - Les extensions HTML, AJAX, REST JSON et GraphQL fonctionnent immédiatement en **Python 3.15** (**0 Mo de JVM embarqué**).
   - Pour les extensions reposant sur du bytecode Kotlin compilé, cliquez sur **Télécharger le runtime JVM léger** dans **Launcher Desktop → Extensions** ou **Extensions → Anikku** (priorité à votre **Java 17+ système**, ou installation à la demande d'un mini-JRE `jlink` ~45 Mo avec activation à chaud).

## Étape 3 : Importer vos Marketplaces ou manifestes Seanime

1. Ouvrez **Extensions → Seanime**.
2. Collez une URL de Marketplace (`Main.json`), un dépôt `{ "urls": [...] }` ou l'URL directe d'un manifeste `.json`.
3. Les extensions exécutables `onlinestream-provider` tournent nativement dans **V8 (`mini-racer`)** sur Desktop/Docker et via **WebView Android (`SeanimeJsBridge`)** sur toutes les éditions Android (y compris `Standard` et `Core`).

## Matrice de compatibilité honnête (`v2.0.0`)

| Fonctionnalité | Android (`Complète` / `Core`) | Android (`Standard`) | Desktop (`Windows` / `Linux`) | Docker / Auto-hébergé |
| --- | --- | --- | --- | --- |
| **Extensions APK Aniyomi / Anikku** | Worker isolé natif | Désactivé (sans perm. APK) | Hybride : Pur Python + JVM à la demande | Hybride : Pur Python + JVM optionnel |
| **Extensions Seanime JS/TS (`onlinestream-provider`)** | `SeanimeJsBridge` | `SeanimeJsBridge` | V8 embarqué (`mini-racer`) | V8 embarqué (`mini-racer`) |
| **Lecteur MKV multipistes & muxing FFmpeg** | Natif (incl. SAF `content://`) | Natif (incl. SAF `content://`) | Natif (lecteur par défaut) | WebUI + muxing FFmpeg |
| **Extensions torrent** | Marquées *Bientôt disponible* | Marquées *Bientôt disponible* | Marquées *Bientôt disponible* | Marquées *Bientôt disponible* |
| **Extensions CloudStream (`.cs3`)** | Feuille de route ([#65](https://github.com/loeuf237/animelab/issues/65)) | — | Feuille de route ([#64](https://github.com/loeuf237/animelab/issues/64)) | Feuille de route ([#64](https://github.com/loeuf237/animelab/issues/64)) |

## Sauvegardes & portabilité de bibliothèque

- **Sauvegarde des métadonnées d'extensions :** AnimeLab propose déjà l'export/import portable de vos dépôts et identités d'extensions sans exposer vos cookies de session ni vos approbations d'exécution.
- **Sauvegarde complète & migration (Feuille de route) :** L'export/import complet (bibliothèque, historique, réglages) est suivi dans l'[issue #46](https://github.com/loeuf237/animelab/issues/46) et la migration de séries entre sources dans l'[issue #47](https://github.com/loeuf237/animelab/issues/47).
- **Médias locaux standards :** Tous vos épisodes téléchargés sont des fichiers MKV/MP4 standards (avec nommage Plex/Jellyfin optionnel), lisibles directement par n'importe quel lecteur ou serveur média.
