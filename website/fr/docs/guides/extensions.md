---
title: Sources, Extensions & Réseau
description: Fonctionnement des sources natives, dépôts Aniyomi/Anikku, extensions Seanime JS/TS, vérification WebView façon Mihon et proxies.
---

# Sources, Extensions & Réseau

AnimeLab sépare clairement ses sources natives intégrées des écosystèmes d’extensions gérés dans **Sources → Extensions**.

## Sources natives intégrées

Dès l’installation, AnimeLab inclut des sources natives prêtes à l’emploi (avec découverte automatique de miroirs et réglages par source), dont **French-Stream**, **French-Manga**, **VoirAnime** et **AnimePahe**.

## Dépôts Aniyomi / Anikku / Animiru

Vous pouvez importer un ou plusieurs catalogues `index.min.json` simultanément :

- **Sur Ordinateur & Docker (`SourceRecipe`) :** AnimeLab analyse les métadonnées de l’APK, ses sélecteurs DEX et ses constantes réseau pour exécuter une recette Python (`SourceRecipe`) — incluant listes AJAX, format Anime-Sama `lien:` / `epsJeton` / `/api/lien.php`, infobulles `data-content` et sélecteurs Jsoup.
  - *Limite :* Les extensions basées sur du bytecode Kotlin obfusqué complexe ou des API propriétaires JSON (`APIOnlyExtensionError`) restent réservées à l’exécution Android.
- **Sur Android (`:extension-runtime`) :** Les builds exécutent l’APK dans un hôte isolé avec approbation explicite de l’empreinte/signature par l’utilisateur et passage réseau contrôlé (`GatewayInterceptor`).

## Extensions Seanime (JavaScript / TypeScript)

AnimeLab permet de parcourir les dépôts Seanime, tester localement une extension (syntaxe, recherche) et lire ou télécharger ses flux :

- **Ordinateur & Docker :** Exécution via un moteur **V8 embarqué (`mini-racer`)** (`seanime_runtime.py`).
- **Android :** Exécution via un pont **WebView isolé (`SeanimeJsBridge`)** avec gestion des appels asynchrones et annulation par tâche.

## Vérification WebView anti-bot & Proxies

Lorsqu’un site demande une vérification navigateur (Cloudflare ou protection similaire) :

1. AnimeLab déclenche une demande explicite **`VerificationRequired`** au lieu d’échouer silencieusement.
2. Cliquez sur **Vérifier dans la WebView** pour ouvrir une fenêtre propre et isolée :
   - **Android :** `VerificationActivity` avec barre de navigation et capture automatique des cookies dès validation.
   - **Linux / Windows / macOS :** Fenêtre dédiée GTK3/WebKit2GTK, Edge WebView2, WKWebView ou fenêtre compacte Chromium `--app`.
3. Une fois validé, AnimeLab récupère les cookies et relance automatiquement votre recherche ou votre téléchargement en pause.

Vous pouvez également configurer un **pool automatique de proxies HTTPS publics** ou votre propre proxy **HTTP / SOCKS5** dans **Paramètres → Proxy & Réseau**.
