---
trigger: model_decision
description: Core product, architecture, UX, verification, i18n, and GitHub maintenance invariants for AnimeLab (lazy boot, in-app WebView verification, post-download checks, Material 3 mobile UI, 10-language vue-i18n, and PR/issue hygiene). Apply when editing AnimeLab backend, frontend, Android, or managing repository issues/PRs.
---

# AnimeLab — Invariants Produit, Architecture & GitHub

## 1. Démarrage paresseux & navigation
- **Onglet de démarrage vs ordre visuel** : `Bibliothèque` doit rester à gauche et être la vue affichée par défaut à l'ouverture (`/` → `/library`), tandis que `Accueil` se charge paresseusement en arrière-plan et optimise l'affichage sur connexions très lentes.
- **Proxys publics** : la fonctionnalité de chargement de la liste des proxys publics doit rester marquée **expérimentale** et strictement manuelle (jamais chargée automatiquement au démarrage).
- **Invariants lazy-boot** : lors de modifications du démarrage paresseux ou des imports, exécuter `uv run --locked python -m pytest tests/test_lazy_boot_invariants.py -q` et vérifier qu'aucune importation lourde ni initialisation différée ne casse un chemin critique.

## 2. Vérification navigateur & pipeline de téléchargement
- **WebView intégrée obligatoire** : les vérifications navigateur doivent utiliser la WebView intégrée (`VerificationActivity` sur Android, WebKitGTK sur Linux, Edge WebView2 isolée sur Windows), jamais basculer silencieusement vers le navigateur externe complet pour contourner une vérification.
- **Timing de vérification post-téléchargement** : la vérification d'intégrité/décodage vidéo ne doit **jamais** se déclencher avant le début ou la fin effective du transfert vidéo ni bloquer l'assemblage des sous-titres.
- **Flux `.m3u8` multi-qualités** : préserver la sélection et l'étiquetage exact des variantes de résolution HLS selon la qualité choisie par l'utilisateur.

## 3. UI Mobile & Internationalisation (i18n)
- **Paramètres & thème mobile** : privilégier le hub Material 3 natif dans `Plus` / `Paramètres` (pas de menus `<select>` compacts pour les sections de paramètres) et préserver les 7 palettes de thèmes (dont **Sarcelle** et **Indigo**).
- **10 langues (`SUPPORTED_LANGUAGES`)** : utiliser la constante unique `SUPPORTED_LANGUAGES` et `$t(...)` (`vue-i18n`) dans les vues Vue au lieu de vérifications `('fr', 'en')` ou d'ajouts au pont historique `tx()`. Valider avec `uv run --locked python scripts/i18n_sync.py check --strict-all`.

## 4. Hygiène GitHub (PR, issues & roadmap)
- **PRs de forks externes** : avant d'approuver l'exécution CI sur une PR soumise depuis un fork, auditer l'intégralité du diff pour vérifier qu'aucun code de production, workflow CI ou secret n'est exposé.
- **Issues ouvertes** : ne jamais fermer en masse ou sans accord explicite des issues ouvertes dans le backlog.
- **Issues de maintenance système** : les chantiers transverses touchant PyInstaller, Chaquopy ARM64, Docker et les matrices CI (ex. migration Python) doivent rester pilotés par le mainteneur (ne pas poser `good first issue` / `help wanted`).
