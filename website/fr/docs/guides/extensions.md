---
title: Sources, Extensions & Vérification
description: Architecture à cœur découplé d’AnimeLab v2.0.0, moteur hybride Aniyomi/Anikku (pur Python + JVM à la demande 0 Mo), extensions Seanime JS/TS et vérification WebView.
---

# Sources, Extensions & Vérification

AnimeLab repose sur un **cœur découplé** : l’application principale n’héberge **aucun fichier média** et n’embarque **aucun site de streaming tiers codé en dur**. La découverte de catalogues passe par des écosystèmes d’extensions choisis par l’utilisateur dans **Sources → Extensions**.

## Cœur découplé & Mises à jour OTA signées

- **Architecture propre :** Les dépôts communautaires et extracteurs compagnons résident hors du dépôt cœur et sont totalement absents de l’édition **Android Core** (`zéro dépôt préconfiguré`).
- **Mises à jour OTA :** Les extensions installées se mettent à jour directement dans AnimeLab sans réinstaller l’application, et les extracteurs vidéo compagnons s’installent automatiquement lors de l’ajout d’un dépôt dans `Android Core`.

## Dépôts Aniyomi / Anikku / Animiru

Ajoutez un ou plusieurs catalogues `index.min.json` simultanément ; l’actualisation préserve vos versions installées et recettes personnalisées. *(Les extensions torrent sont clairement marquées **Bientôt disponible** et désactivées proprement.)*

- **Sur Ordinateur & Docker (Moteur hybride — 0 Mo de JVM embarqué par défaut) :**
  1. **Phase Pur Python (Zéro JVM) :** Décode les sélecteurs HTML/Jsoup, requêtes AJAX, REST JSON et schémas GraphQL directement en Python 3.15.
  2. **Runtime JVM Desktop optionnel à la demande :** Pour les extensions à bytecode Kotlin compilé, AnimeLab utilise en priorité votre **Java 17+ système** ou installe en un clic le pont léger (~20 Mo) / mini-JRE `jlink` (~45 Mo au total) depuis **Launcher Desktop → Extensions** ou **Extensions → Anikku**, avec activation à chaud et parité avec Android.
- **Sur Android (`:extension-runtime`) :** Exécute les APK Anikku dans un processus worker isolé avec **approbation explicite de certificat/SHA-256**, support `HttpServer` loopback, résolution concurrente d’hébergeurs et médiation réseau `GatewayInterceptor`.

## Extensions Seanime (JavaScript / TypeScript)

Parcourez les dépôts Seanime, testez une extension localement et lisez ou téléchargez ses flux sur chaque plateforme :

- **Ordinateur & Docker :** Moteur **V8 sandboxé (`mini-racer`)** (`seanime_runtime.py`) avec stockage isolé et pont HTTP contrôlé.
- **Android :** Pont **WebView hors-écran isolé (`SeanimeJsBridge`)** avec gestion des appels asynchrones et annulation par tâche.

## Vérification WebView anti-bot & Proxies

Lorsqu’un hôte distant demande une vérification de sécurité ou anti-bot :

1. AnimeLab déclenche une demande générique **`VerificationRequired`** pilotée par le manifeste de l’extension.
2. Cliquez sur **Vérifier dans la WebView** pour ouvrir une fenêtre isolée intégrée :
   - **Android :** `VerificationActivity` Material 3 avec barre de navigation, réinitialisation propre des cookies, parité User-Agent mobile et capture automatique de session.
   - **Desktop (Linux / Windows / macOS) :** Fenêtre isolée WebKitGTK, Edge WebView2, WKWebView ou Chromium compact.
3. Une fois validé, AnimeLab enregistre les cookies localement et relance automatiquement votre recherche ou votre téléchargement.

Besoin de routage personnalisé ? Configurez vos proxies **HTTP / SOCKS5** dans **Paramètres → Proxy & Réseau**. *(Le chargement de la liste de proxies publics est strictement manuel et marqué expérimental — jamais déclenché automatiquement au démarrage.)*
