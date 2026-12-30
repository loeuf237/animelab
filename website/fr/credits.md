---
title: Crédits & Founding Testers
description: Contributeurs, traducteurs, programme Founding Testers macOS et technologies open-source derrière AnimeLab.
---

# Crédits & Founding Testers

AnimeLab est un projet libre et open-source (**GPL-3.0-only**). Cette page remercie les contributeurs, testeurs et projets libres qui rendent AnimeLab possible.

## Mainteneur & Contributeurs

| Contributeur | Domaine |
| --- | --- |
| **[@loeuf237](https://github.com/loeuf237)** | Créateur & mainteneur principal |
| **Beehtrix** | Résilience de la suite de tests ([PR #104](https://github.com/loeuf237/animelab/pull/104)) |
| **Mr-Neutr0n** | Documentation de compatibilité APK Aniyomi/Anikku ([Issue #16](https://github.com/loeuf237/animelab/issues/16)) |
| **Turgay Nalbant** | Filtrage local des titres de la bibliothèque ([PR #31](https://github.com/loeuf237/animelab/pull/31)) |

Voir aussi [CONTRIBUTORS.md](https://github.com/loeuf237/animelab/blob/main/CONTRIBUTORS.md) dans le dépôt GitHub.

---

## Programme Founding Testers (Tests macOS sur matériel réel)

Nos paquets macOS (`arm64` Apple Silicon et `x64` Intel) sont compilés via GitHub Actions sans accès à un Mac physique ; ils portent donc la mention **`UNTESTED`** tant qu'ils n'ont pas été validés par la communauté.

::: info Premières places ouvertes !
Aucun testeur fondateur macOS inscrit pour l'instant : les premiers volontaires qui réalisent la checklist de 5 minutes seront crédités de manière permanente sur cette page, dans `CONTRIBUTORS.md`, dans les notes de version et recevront le rôle **macOS Tester** sur Discord.
:::

**Comment participer en 5 minutes :**
1. Téléchargez la dernière archive macOS sur [GitHub Releases](https://github.com/loeuf237/animelab/releases).
2. Si macOS affiche un avertissement Gatekeeper, retirez la quarantaine (`xattr -dr com.apple.quarantine AnimeLab.app`) et lancez l'application.
3. Chargez la [Démo libre Open Animation (CC-BY)](/fr/demo) ou un dossier vidéo local, puis testez la lecture, les sous-titres et un téléchargement.
4. Partagez votre **version de macOS**, votre **puce (Apple Silicon / Intel)** et vos observations dans **`#macos-testers`** sur [Discord](https://discord.gg/uSDV9xkV5R) ou dans l'[issue #55](https://github.com/loeuf237/animelab/issues/55).

---

## Envie de contribuer ?

Nous maintenons des tâches bien cadrées étiquetées [`good first issue`](https://github.com/loeuf237/animelab/labels/good%20first%20issue) (par exemple `#51` raccourcis clavier & PiP, `#62` extracteurs vidéo, `#74` Discord Rich Presence, `#78` modèles de nommage Plex/Jellyfin).

- Consultez le [Guide de première contribution](https://github.com/loeuf237/animelab/blob/main/docs/first-contribution.md)
- Rejoignez notre [serveur Discord bilingue](https://discord.gg/uSDV9xkV5R) ou les [Discussions GitHub](https://github.com/loeuf237/animelab/discussions)

---

## Pile open-source & médias Creative Commons

- **Technologies clés :** Python 3.15, FastAPI, Vue 3, Vite, FFmpeg / ffprobe, SQLite, Chaquopy (Android), mini-racer (V8), PySide6 / WebView2 / WebKitGTK, VitePress.
- **Films de démonstration :** Films ouverts sous licence Creative Commons (**CC-BY**) de la **Blender Foundation** (*Sintel*, *Big Buck Bunny*, *Elephants Dream*, *Tears of Steel*).
