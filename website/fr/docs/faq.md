---
title: Foire aux questions (FAQ)
description: "Réponses aux questions fréquentes sur AnimeLab : hébergement de contenu, licence GPL-3.0, stockage Android, extensions et mises à jour."
---

# Questions fréquentes (FAQ)

## Général & Légalité

### AnimeLab héberge-t-il des animés ou des fichiers vidéo ?
**Non.** AnimeLab est un lecteur multimédia et gestionnaire de bibliothèque open-source (**GPL-3.0-only**). Il ne stocke, ne diffuse ni ne fournit aucun fichier vidéo et n’entretient aucune affiliation avec les sites sources ou dépôts d’extensions tiers.

### L’application est-elle gratuite et sans publicité ?
Oui. AnimeLab est entièrement gratuit, sans pisteurs publicitaires ni achats intégrés, avec un code source et des builds CI publiquement auditables sur [GitHub](https://github.com/loeuf237/animelab).

### Mes données et mon historique sont-ils envoyés à l’extérieur ?
Non. Vos favoris, historiques de visionnage, préférences Auto-DL et files de téléchargement restent strictement locaux dans votre base SQLite (ou sur votre propre serveur Docker auto-hébergé).

---

## Android

### Pourquoi l’APK Android pèse-t-il environ 90 Mo ?
Parce qu’il est **100 % autonome** : l’APK embarque **Python 3.13** (Chaquopy), les bibliothèques réseau (`curl_cffi`, `yt-dlp`), **FFmpeg / ffprobe** avec bibliothèques natives JNI pour le muxing/hardsub, ainsi que l’interface **Vue 3** complète. Aucun PC n’est nécessaire.

### Pourquoi l’identifiant du paquet Android est-il `com.animan.app` ?
AnimeLab s’appelait auparavant **Animan**. Conserver `com.animan.app` et le répertoire utilisateur `~/.animan` permet à toutes les installations existantes de se mettre à jour sans perdre leur bibliothèque ni leurs droits SAF.

### Comment fonctionne le stockage sur Android 10+ ?
Les fichiers temporaires et segments en cours restent dans le dossier privé de l’application pour garantir la reprise après coupure. Une fois terminés, les épisodes et sous-titres sont exportés automatiquement vers **`Downloads/AnimeLab`** ou dans le dossier choisi via le sélecteur système (SAF). En cas d’échec d’export, vous pouvez relancer l’export sans re-télécharger la vidéo.

---

## Ordinateur & Auto-hébergement

### Pourquoi Windows ou macOS affiche-t-il un avertissement de sécurité ?
Les binaires desktop open-source ne sont pas encore signés par un certificat commercial payant. Sur **Windows**, vérifiez l’empreinte `SHA256SUMS.txt` puis cliquez sur *Informations complémentaires → Exécuter quand même*. Sur **macOS**, notez que les paquets Apple Silicon et Intel portent la mention **`UNTESTED`** sur matériel Apple réel et nécessitent de retirer la quarantaine (`xattr -dr com.apple.quarantine AnimeLab.app`).

### Pourquoi ai-je une erreur `HTTP 400` sur mon réseau local ou via reverse proxy ?
Par mesure de sécurité, AnimeLab n’accepte par défaut que les en-têtes `Host` locaux (`127.0.0.1` et `localhost`). Ajoutez votre IP ou nom de domaine dans `ANIMELAB_ALLOWED_HOSTS` (par exemple `127.0.0.1,localhost,192.168.1.50,anime.exemple.org`). Consultez le [Guide d’auto-hébergement](/fr/docs/guides/self-hosting).

---

## Sources & Extensions

### Pourquoi une extension APK Aniyomi fonctionne sur Android mais pas sur PC ?
Sur Android, AnimeLab exécute l’APK dans un processus isolé `:extension-runtime`. Sur ordinateur/Docker (sans machine virtuelle Android), AnimeLab extrait les sélecteurs et requêtes sous forme de recette Python (`SourceRecipe`). Les sources HTML/AJAX/JSON fonctionnent sur PC, mais les extensions reposant sur du bytecode Kotlin complexe ou sur une API propriétaire (`APIOnlyExtensionError`) nécessitent l’environnement Android.
