---
title: Guide Ordinateur (Windows, Linux & macOS)
description: Utiliser AnimeLab sur Windows, Linux ou macOS avec le lanceur Desktop, WebView2, GTK/WebKit2GTK, lecteurs externes et options CLI.
---

# Guide Ordinateur (Windows, Linux & macOS)

La distribution Desktop réunit dans un seul dossier portable le moteur Python, `curl_cffi`, `yt-dlp`, FFmpeg, ffprobe et l’interface Vue compilée.

## Démarrer selon votre système

### Windows (`x64`)
1. Téléchargez `AnimeLab-v0.3.2-Windows-x64.zip` et **extrayez toute l’archive** avant exécution.
2. Double-cliquez sur **`AnimeLab.exe`** (ou lancez `.\AnimeLab.exe` dans PowerShell).
3. Utilise **Microsoft Edge WebView2** en fenêtre native, avec bascule automatique sur votre navigateur si WebView2 est absent.

### Linux (`x64 · glibc 2.35+`)
1. Décompressez `AnimeLab-v0.3.2-Linux-x64.tar.gz` (Ubuntu 22.04+, Debian 12+, Fedora 36+).
2. Dans le dossier extrait, exécutez :
   ```bash
   chmod +x AnimeLab
   ./AnimeLab
   ```
3. Utilise **GTK 3 + WebKit2GTK** pour l’affichage natif, ou votre navigateur par défaut en solution de repli.

### macOS (`arm64` & `x64` — générés en CI / non testés)
::: warning Avertissement matériel Apple
Les archives macOS sont compilées sur GitHub Actions sans signature Apple Developer et **n’ont pas encore été testées sur un Mac réel**.
:::
Si Gatekeeper bloque l’ouverture après extraction d’`AnimeLab.app`, supprimez la quarantaine macOS puis testez :
```bash
xattr -dr com.apple.quarantine AnimeLab.app
open AnimeLab.app
```

## Lanceur d’administration Desktop & Options CLI

Au lancement, le **Lanceur AnimeLab** donne accès à des onglets dédiés :

- **Général :** Adresse d’écoute, port HTTP (bascule automatique si déjà occupé), mode d’ouverture (**Fenêtre native** ou **Navigateur**) et démarrage/arrêt en un clic.
- **Téléchargements & Sources :** Dossiers de sortie et diagnostic rapide des sources.
- **Extensions :** Gestion des paquets Aniyomi et Seanime.
- **Authentification :** Activation éventuelle du mode serveur partagé multi-utilisateurs sur votre réseau local.
- **Proxies, Sauvegardes & Diagnostics :** Proxies HTTP/SOCKS5, export d’archive de diagnostic et sauvegarde de base.

### Commandes utiles

```bash
# Rouvrir la fenêtre d’administration même si le lancement direct est activé
./AnimeLab --admin

# Démarrer directement l’interface avec vos préférences enregistrées
./AnimeLab --launch
```

*(Remplacez `./AnimeLab` par `.\AnimeLab.exe` sous Windows.)*

## Lecteurs externes (`mpv`, `VLC`, personnalisé)

Sur ordinateur, AnimeLab détecte automatiquement `mpv` et `VLC` (ou vous laisse sélectionner n’importe quel exécutable vidéo) pour lire vos épisodes locaux ou en streaming avec demande de confirmation de progression.
