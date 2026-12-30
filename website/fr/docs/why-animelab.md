---
title: Pourquoi AnimeLab existe (Notes d'ingénierie)
description: Les problèmes concrets à l'origine d'AnimeLab v2.0.0, les choix techniques (démarrage paresseux Python 3.15, JVM Desktop 0 Mo embarqué, MKV SAF Android) et les limites actuelles assumées.
---

# Pourquoi AnimeLab existe

AnimeLab n'est pas né d'un plan marketing, mais de trois frustrations quotidiennes très concrètes :

1. **Un mode hors-ligne réellement fiable en mode avion :** Trop d'applications de streaming échouent dès que le réseau coupe, ou enferment les téléchargements dans un dossier privé inaccessible aux autres lecteurs.
2. **Des téléchargements par lots propres en MKV multipistes :** Récupérer une saison entière avec séparation stricte `VF` / `VOSTFR` / `VO`, limite de débit, reprise fiable après coupure et muxing audio/sous-titres FFmpeg sans ré-encoder la vidéo.
3. **Un seul socle entre téléphone, PC et serveur familial :** Tourner en totale autonomie sur Android 10+ en déplacement, en application Desktop native sur Windows/Linux, ou en serveur Docker multi-utilisateurs à la maison — avec la même interface Vue 3 et un code 100 % open-source **GPL-3.0**.

## Arbitrages techniques assumés

### 1. Démarrage paresseux Python 3.15 & Shell SPA instantané sur Android
Embarquer un backend complet Python + FastAPI + FFmpeg directement dans un APK Android (via Chaquopy) évite d'avoir besoin d'un serveur PC, mais des imports Python naïfs rendent le démarrage à froid lent.

Au lieu d'enrober le problème, nous avons mesuré et refondu le démarrage Stage 0 :
- Passage des paquets `models`, `routers` et `services` en **exports paresseux PEP 562** et génération différée du schéma OpenAPI.
- Empaquetage du shell Vue 3 compilé dans `assets/spa/` via `SpaAssetInterceptor` afin d'afficher l'onglet **Bibliothèque** immédiatement pendant que Python démarre en arrière-plan (`/api/engine/readiness`).
- **Gains mesurés (médiane sur 5 lancements) :** modules chargés réduits de **`794` → `538`**, temps d'import réduit de **`63,9 %`** (`2168 ms` → `784 ms`) et premier démarrage réduit de **`47,2 %`** (`2083 ms` → `1101 ms`).

### 2. Moteur hybride Anikku Desktop (0 Mo de JVM embarqué par défaut)
Inclure une JVM complète dans chaque archive Windows/Linux alourdit inutilement le téléchargement pour tous ceux qui n'en ont pas besoin. À l'inverse, un parseur pur Python ne suffit pas pour exécuter le bytecode Kotlin complexe de toutes les extensions Anikku.

Notre réponse en `v2.0.0` repose sur deux niveaux :
- **Niveau 1 (0 Mo ajouté) :** Interpréteur pur Python HTML, AJAX, REST JSON et GraphQL avec décodage de schémas DEX.
- **Niveau 2 (À la demande) :** Runtime `desktop-extension-runtime` optionnel qui utilise en priorité votre **Java 17+ système** (~20 Mo de pont) ou installe un mini-JRE `jlink` (~45 Mo au total) en un clic, à chaud.

### 3. Lecture MKV multipistes directe depuis Android SAF (`content://`)
Sur Android 10+, les épisodes terminés sont exportés dans `Downloads/AnimeLab` ou dans votre dossier Storage Access Framework (`content://`) et la copie privée est supprimée pour ne pas doubler l'espace disque. Plutôt que de recopier des gigaoctets pour analyser les pistes MKV, `MediaBridge.kt` traduit directement les URI SAF pour `FFmpegKit` (`getSafParameterForRead`) : changement de piste audio et extraction de sous-titres WebVTT fonctionnent sans copie.

### 4. Cœur découplé
Mélanger des sites tiers dans le dépôt cœur génère de la dette de maintenance et une ambiguïté juridique. En `v2.0.0`, AnimeLab a découplé son cœur : zéro site de streaming codé en dur dans le dépôt principal, une édition `Android Core` totalement vierge, et une [démo libre Creative Commons](/fr/docs/guides/migrating#etape-1-tester-d-abord-sans-aucun-depot-externe-demo-libre-cc-by) pour tout tester immédiatement.

## Limites actuelles assumées

Plutôt que de masquer ce qui reste à améliorer, voici l'état honnête de la `v2.0.0` :

- **Binaires Desktop non signés :** Les paquets Windows et macOS sont générés par GitHub Actions sans certificat commercial payant, ce qui déclenche SmartScreen / Gatekeeper (vérifiez chaque archive avec `SHA256SUMS.txt` + `SHA256SUMS.txt.sig`).
- **Builds macOS encore `UNTESTED` sur Mac réel :** La CI compile les bundles `.app` (`arm64` et `x64`), mais nous cherchons des testeurs sur matériel Apple dans l'[issue #55](https://github.com/loeuf237/animelab/issues/55) avant de lever le statut expérimental.
- **Extensions torrent & CloudStream :** Les extensions torrent sont désactivées (*Bientôt disponible*) et le support CloudStream `.cs3` est sur la feuille de route ([#64](https://github.com/loeuf237/animelab/issues/64), [#65](https://github.com/loeuf237/animelab/issues/65)).
- **Distribution Android :** La distribution passe actuellement par **GitHub Releases + Obtainium** plutôt que les stores mobiles.

## Envie de contribuer ?

Rapports de bugs, tests sur Mac réel ([#55](https://github.com/loeuf237/animelab/issues/55)), traductions et PR sont les bienvenus. Commencez par le [Guide de première contribution](https://github.com/loeuf237/animelab/blob/main/docs/first-contribution.md), parcourez les `good first issue` ouvertes (`#51`, `#78`, `#62`), ou rejoignez notre [serveur Discord](https://discord.gg/uSDV9xkV5R), les [Discussions GitHub](https://github.com/loeuf237/animelab/discussions) et notre [groupe Telegram](https://t.me/AnimeLabGroup).
