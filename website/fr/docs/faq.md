---
title: Foire aux questions (FAQ)
description: "Réponses aux questions fréquentes sur AnimeLab v2.0.0 : légalité, licence GPL-3.0, propriété des données, variantes Android, runtime JVM Desktop et extensions."
---

# Questions fréquentes (FAQ)

## Général, Légalité & Vie privée

### AnimeLab héberge-t-il des animés ou des fichiers vidéo ?
**Non.** AnimeLab est un client logiciel libre (**GPL-3.0-only**), un gestionnaire de bibliothèque et un lecteur multimédia hors-ligne. Il n’héberge aucun fichier vidéo, n’exploite aucun serveur de contenu et n’a aucune affiliation avec des sites ou dépôts tiers.

### L’application est-elle gratuite, sans publicité et sans télémétrie ?
Oui. AnimeLab est 100 % gratuit, sans publicité, sans traceurs analytiques et sans compte obligatoire. L’intégralité du code source et des pipelines CI de compilation est publiquement auditable sur [GitHub](https://github.com/loeuf237/animelab).

### Que devient ma bibliothèque si le projet s’arrête un jour ?
Vos fichiers **MKV/MP4** téléchargés, vos sous-titres et votre base **SQLite** résident localement sur votre appareil ou votre serveur Docker. Même si le projet disparaissait demain, l’intégralité de votre collection reste 100 % lisible dans AnimeLab ou tout lecteur standard (`mpv`, `VLC`, Jellyfin, Plex).

### Mes données et mon historique sont-ils envoyés à l’extérieur ?
Non. Vos favoris, historiques de visionnage, règles Auto-DL et files de téléchargement restent strictement locaux dans votre base SQLite (ou sur votre propre instance Docker auto-hébergée).

---

## Android

### Quelle variante d’APK Android dois-je installer ?
- **Complète (`Android-arm64.apk`) :** Expérience complète avec runtime d’extensions APK Anikku isolé et mises à jour OTA signées.
- **Standard (`Android-standard-arm64.apk`) :** Retire les permissions d’installation d’APK afin de limiter les alertes Google Play Protect.
- **Core (`Android-core-arm64.apk`) :** Inclut le runtime Anikku avec **zéro** dépôt préconfiguré pour partir d’une installation totalement vierge.

### Pourquoi l’APK Android pèse-t-il environ 95 Mo ?
Parce qu’il est **100 % autonome** : l’APK embarque **Python 3.15** (via Chaquopy), les bibliothèques réseau/média (`curl_cffi`, `yt-dlp`), **FFmpeg / ffprobe** en JNI pour le muxing MKV multipistes et l’extraction de sous-titres, ainsi que le shell **Vue 3** compilé. Aucun PC n’est requis.

### Pourquoi l’identifiant du paquet Android est-il `com.animan.app` ?
AnimeLab s’appelait initialement **Animan**. Conserver `com.animan.app` et `~/.animan` (signé avec le certificat fixe SHA-256 `bdfde1d5b941680c8efb28f8692d894294762a9ad02292805457d5a82a3160b5`) garantit des mises à jour sur place sans perte de bibliothèque, de téléchargements ni de droits SAF.

### Comment fonctionnent le stockage Android 10+ et la lecture SAF ?
Les transferts en cours et métadonnées restent dans le dossier privé pour résister aux coupures. Les vidéos MKV/MP4 terminées et sous-titres sont exportés automatiquement vers **`Downloads/AnimeLab`** ou le dossier accordé via le **Storage Access Framework (SAF)**. Le lecteur intégré lit les pistes multi-audio et sous-titres MKV directement depuis les URI `content://` sans recopier le fichier.

---

## Ordinateur & Auto-hébergement

### Pourquoi Windows ou macOS affiche-t-il un avertissement de sécurité ?
Les binaires Desktop open-source ne sont pas encore signés par un certificat commercial payant. Vérifiez toujours `SHA256SUMS.txt` (et `SHA256SUMS.txt.sig`) depuis GitHub Releases. Sur **Windows**, cliquez sur *Informations complémentaires → Exécuter quand même*. Sur **macOS**, notez que les archives Apple Silicon et Intel portent la mention **`UNTESTED`** sur matériel réel et nécessitent de retirer la quarantaine (`xattr -dr com.apple.quarantine AnimeLab.app`).

### Pourquoi ai-je une erreur `HTTP 400` sur mon réseau local ou via reverse proxy ?
Par mesure de sécurité, AnimeLab n’accepte par défaut que les en-têtes `Host` locaux (`127.0.0.1` et `localhost`). Ajoutez votre IP ou domaine dans `ANIMELAB_ALLOWED_HOSTS` (par exemple `127.0.0.1,localhost,192.168.1.50,anime.exemple.org`). Consultez le [Guide d’auto-hébergement](/fr/docs/guides/self-hosting).

---

## Sources & Extensions

### Les extensions Aniyomi / Anikku fonctionnent-elles sur ordinateur (Windows / Linux / Docker) ?
**Oui — grâce au moteur hybride depuis la `v2.0.0`.** AnimeLab exécute d’abord un décodeur pur Python HTML, REST JSON et GraphQL avec **0 Mo de JVM empaqueté**. Pour les extensions nécessitant du bytecode Kotlin compilé, vous pouvez activer le **runtime JVM Desktop optionnel à la demande** : AnimeLab utilise votre **Java 17+ système** en priorité, ou télécharge en un clic le pont léger (~20 Mo) / mini-JRE `jlink` (~45 Mo au total) depuis **Launcher Desktop → Extensions** ou **Extensions → Anikku**, à chaud et sans redémarrage.

### Les extensions torrent sont-elles prises en charge ?
Pas encore. Les extensions torrent des catalogues importés sont affichées clairement comme *Bientôt disponible* et désactivées proprement.
