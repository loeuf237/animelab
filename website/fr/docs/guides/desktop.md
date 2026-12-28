---
title: Guide Ordinateur (Windows, Linux & macOS)
description: Utiliser AnimeLab v2.0.0 sur Windows, Linux ou macOS avec le lanceur Qt Desktop, le runtime JVM à la demande (0 Mo embarqué), le lecteur MKV multipistes et les options CLI.
---

# Guide Ordinateur (Windows, Linux & macOS)

La distribution Desktop réunit dans un dossier portable le moteur **Python 3.15**, `curl_cffi`, `yt-dlp`, FFmpeg, ffprobe et l’interface Vue 3 compilée — avec **0 Mo de JVM empaqueté par défaut**.

## Démarrer selon votre système

### Windows (`x64`)
1. Téléchargez `AnimeLab-v2.0.0-Desktop-Windows-x64.zip` et **extrayez toute l’archive** avant exécution.
2. Double-cliquez sur **`AnimeLab.exe`** (ou lancez `.\AnimeLab.exe` dans PowerShell).
3. Utilise **Microsoft Edge WebView2** en fenêtre native, avec bascule automatique sur votre navigateur si WebView2 est absent.

### Linux (`x64 · glibc 2.39+`)
1. Décompressez `AnimeLab-v2.0.0-Linux-x64.tar.gz`.
2. Dans le dossier extrait, exécutez :
   ```bash
   chmod +x AnimeLab
   ./AnimeLab
   ```
3. Utilise **GTK 3 + WebKit2GTK** pour l’affichage natif, ou votre navigateur par défaut en secours.

### macOS (`arm64` & `x64` — Expérimental / Non testé)
::: warning Avertissement matériel Apple
Les archives macOS sont compilées sur GitHub Actions sans signature Apple Developer et **n’ont pas encore été testées sur un Mac réel**. Les retours de testeurs sont bienvenus dans l’[issue #55](https://github.com/loeuf237/animelab/issues/55).
:::
Après extraction d’`AnimeLab.app`, retirez la quarantaine Gatekeeper avant de tester :
```bash
xattr -dr com.apple.quarantine AnimeLab.app
open AnimeLab.app
```

## Runtime JVM Desktop à la demande (Optionnel, 0 Mo embarqué)

De nombreuses extensions Aniyomi/Anikku fonctionnent directement sur Desktop grâce au moteur pur Python (HTML, REST JSON et GraphQL) d’AnimeLab. Pour celles reposant sur du bytecode Kotlin compilé :

1. Ouvrez **Launcher Desktop → Extensions** ou **Extensions → Anikku** dans l’application.
2. AnimeLab détecte en priorité un **Java 17+ système** déjà présent (n’installant que le pont léger ~20 Mo).
3. Sans Java système, cliquez sur **Télécharger le runtime JVM léger (~45 Mo)** pour installer un mini-JRE `jlink` à la demande avec activation à chaud et zéro redémarrage.

Vous pouvez désactiver le worker JVM via `ANIMELAB_DISABLE_DESKTOP_JVM=true` ou indiquer un JDK précis via `ANIMELAB_JVM_JAVA`.

## Lanceur d’administration Desktop & Options CLI

Au lancement, le **Lanceur Qt AnimeLab** propose des onglets dédiés :

- **WebUI / Serveur :** Adresse d’écoute, port HTTP (bascule auto si occupé), fenêtre native ou navigateur, et démarrage/redémarrage/arrêt en un clic.
- **Téléchargeur / Répertoires :** Dossiers de sortie, limite de débit, allocation CPU et accélération GPU pour les sous-titres.
- **Extensions :** Gestion du runtime JVM Desktop optionnel, navigation des sources et diagnostics.
- **Authentification :** Activation optionnelle du serveur partagé multi-utilisateurs sur votre réseau local.
- **Proxy / Sauvegardes / Diagnostics :** Proxies HTTP/SOCKS5, export d’archives de diagnostic et sauvegardes.

### Commandes utiles

```bash
# Rouvrir la fenêtre d’administration même si le lancement direct est activé
./AnimeLab --admin

# Démarrer directement l’interface avec vos préférences enregistrées
./AnimeLab --launch
```

*(Remplacez `./AnimeLab` par `.\AnimeLab.exe` sous Windows.)*

## Lecteur MKV multipistes intégré & Lecteurs externes (`mpv`, `VLC`)

Sur ordinateur, AnimeLab ouvre par défaut les épisodes dans son **lecteur MKV multipistes intégré** (changement natif des pistes audio/sous-titres et lecture locale prioritaire des épisodes téléchargés). Un bouton dédié dans la modale permet à tout moment de basculer vers `mpv`, `VLC` ou un lecteur personnalisé.
