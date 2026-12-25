---
trigger: model_decision
description: Core product, architecture, Play Store compliance, Android WebView/SAF/V8, playback UX, verification, i18n, and GitHub maintenance invariants for AnimeLab. Apply when editing AnimeLab backend, frontend, Android, or managing repository issues/PRs.
---

# AnimeLab — Invariants Produit, Architecture & GitHub

## 1. Démarrage paresseux & navigation
- **Onglet de démarrage vs ordre visuel** : `Bibliothèque` doit rester à gauche et être la vue affichée par défaut à l'ouverture (`/` → `/library`), tandis que `Flux` / `Accueil` se charge paresseusement en arrière-plan et optimise l'affichage sur connexions très lentes.
- **Proxys publics** : la fonctionnalité de chargement de la liste des proxys publics doit rester marquée **expérimentale** et strictement manuelle (jamais chargée automatiquement au démarrage).
- **Invariants lazy-boot** : lors de modifications du démarrage paresseux ou des imports, exécuter `uv run --locked python -m pytest tests/test_lazy_boot_invariants.py -q` et vérifier qu'aucune importation lourde ni initialisation différée ne casse un chemin critique.

## 2. Conformité Play Store & Cœur découplé
- **Zéro référence tierce en dur dans le dépôt principal (`AnimeLab`) et l'APK `core`** : aucune mention codée en dur de marques/plateformes tierces (Google, YouTube, etc.), sites de streaming ou adultes, listes d'hébergeurs, profils de scraping dédiés ou URLs de dépôts d'extensions dans le code de production, les traductions et les tests génériques.
- **Dépôt externe `loeuf237/animelab-sources`** : toutes les sources spécifiques, extracteurs d'hébergeurs, solveurs JS spécifiques (`EJSBaseJCP`) et métadonnées d'authentification (`requiresAuthVerification`, `verificationAuthCookies`, `companions`) résident exclusivement dans `animelab-sources` (fusionnés à la release uniquement pour `full`, `standard` et Desktop).

## 3. Vérification WebView intégrée, cookies & pipeline de téléchargement
- **WebView intégrée obligatoire** : les vérifications utilisent la WebView intégrée (`VerificationActivity` sur Android, WebKitGTK sur Linux, Edge WebView2 isolée sur Windows), pilotée génériquement par le manifest des plugins (`requiresAuthVerification`, `verificationAuthCookies`), sans basculer silencieusement vers le navigateur externe.
- **Intégrité du `CookieManager` Android** :
  - Ne jamais pousser de réécritures/suppressions (`expires=1`) depuis `synchronize()` ni injecter de `seed_cookies` partiel dans le `CookieManager` persistant Android pendant une session WebView ouverte, et ne jamais appeler `CookieManager.flush()` dans la boucle de lecture 1 s (`VerificationBridge.cookies`).
  - Les nouveaux cookies capturés sur Android utilisent par défaut `path="/"` et le domaine `.apex` (en respectant strictement les préfixes RFC `__Host-` et `__Secure-`), et `_complete()` réplique les cookies + lève le blocage sur toute la famille apex.
  - « Effacer les cookies » dans `VerificationActivity` doit appeler `removeAllCookies` (puis restaurer le seul cookie loopback `animan_android_session`), vider `WebStorage` + cache/historique et recharger `verificationUrl` (jamais `browser.reload()` sur une page d'erreur). Garder `setSupportMultipleWindows(false)`, `useWideViewPort`, `loadWithOverviewMode`, un UA mobile Android et `REQUESTED_WITH_HEADER_ALLOW_LIST` vide.
- **Timing de vérification post-téléchargement & HLS** : la vérification d'intégrité/décodage vidéo ne se déclenche jamais avant la fin effective du transfert ni ne bloque l'assemblage des sous-titres ; préserver le mappage exact des variantes `.m3u8` multi-qualités.

## 4. Médias locaux Android SAF (`content://`), lecteur & UI Mobile / i18n
- **Médias exportés Android (`content://`)** : après export vers MediaStore/SAF, la copie privée `savePath` est supprimée (`_release_private_paths`). Toute sonde de pistes (`_probe_local_media_tracks`), extraction de sous-titres embarqués MKV (WebVTT) et remux de piste audio doit supporter aussi bien `Path` que les URI `content://` (traduites sans copie via `FFmpegKitConfig.getSafParameterForRead` dans `MediaBridge.kt`, avec parsing JSON FFprobe tolérant aux lignes de log FFmpegKit).
- **Pont JS embarqué générique** : sur Android (sans binaire `node`/`deno`/`bun`), l'exécution JS sandboxée passe par le pont générique `SeanimeJsBridge.evalScript` / `eval_js_script()`.
- **Lecteur intégré par défaut & lecture locale prioritaire** : sur Desktop, la lecture s'ouvre par défaut dans le lecteur intégré (`preferExternal: false`) avec bouton lecteur système dans la modale ; `ExternalPlayerSettings` auto-enregistre immédiatement et les vues forcent `loadExternalPlayerConfig(true)`. Depuis `AnimeDetailView`, un épisode déjà téléchargé est lu localement en priorité.
- **UI Mobile & 10 langues (`SUPPORTED_LANGUAGES`)** : hub Material 3 natif dans `Plus` / `Paramètres` (7 palettes préservées), cartes de téléchargements terminés compactes sur Android (actions secondaires dans le menu `⋮` / `task-overflow-*`), et `$t(...)` (`vue-i18n`) validé par `uv run --locked python scripts/i18n_sync.py check --strict-all`.

## 5. Runtime Python 3.15 & Validation isolée
- **Python 3.15 uniquement** : Python 3.12 et 3.13 sont abandonnés (CI, Desktop, Docker, Chaquopy Android).
- **Tests en stockage isolé** : valider les modifications backend avec `uv run --locked python scripts/check.py python` (qui isole `ANIMAN_DATA_DIR`/`ANIMAN_CACHE_DIR` comme la CI, évitant les faux positifs liés aux extensions/cookies locaux dans `~/.animan/`). Pour Playwright en local sur Linux, utiliser `PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH=/usr/bin/google-chrome`.

## 6. Hygiène GitHub (PR, issues & roadmap)
- **PRs de forks externes** : avant d'approuver l'exécution CI sur une PR soumise depuis un fork, auditer l'intégralité du diff pour vérifier qu'aucun code de production, workflow CI ou secret n'est exposé.
- **Issues ouvertes** : ne jamais fermer en masse ou sans accord explicite des issues ouvertes dans le backlog.
- **Issues de maintenance système** : les chantiers transverses touchant PyInstaller, Chaquopy ARM64, Docker et les matrices CI doivent rester pilotés par le mainteneur (ne pas poser `good first issue` / `help wanted`).
