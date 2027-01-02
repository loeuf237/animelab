# Rapport de validation matérielle — AnimeLab v2.0.0 macOS Apple Silicon

Date du test : 31 décembre 2026 et 1er janvier 2027 (heure de Douala).  
Paquet : [`AnimeLab-v2.0.0-macOS-arm64-UNTESTED.zip`](https://github.com/loeuf237/animelab/releases/download/v2.0.0/AnimeLab-v2.0.0-macOS-arm64-UNTESTED.zip).  
Machine : macOS 26.6.2, Apple Silicon (`arm64`).  
Installation : `/Users/lume/Applications/AnimeLab/`.  
Issue de suivi : [#55](https://github.com/loeuf237/animelab/issues/55).

Ce document décrit le test interactif de la dernière release macOS, étape par étape, avec une capture d’interface à chaque jalon. Les images sont des JPEG compressés issus des captures PNG du test.

## 1. Verdict

La release **v2.0.0** Apple Silicon s’installe et démarre. Le launcher Qt, la fenêtre native WKWebView, Safari, l’onboarding, l’extension démo Seanime, les diagnostics FFmpeg 9.1 et les scripts `.command` fonctionnent.

Trois points bloquent un usage complet :

1. **Gatekeeper** : signature ad hoc, pas de Team ID, quarantaine Safari conservée, invite réseau local sans texte dédié dans `Info.plist`.
2. **Lecture Sintel** : le lecteur WKWebView affiche *This video format cannot be played in this browser, or the file is unavailable* ; le lecteur externe reçoit `verification_required` pour `download.blender.org`.
3. **Téléchargement Sintel** : la file passe en `VERIFICATION_REQUIRED`, Turnstile s’ouvre, puis la tâche reste bloquée après fermeture de la fenêtre. Aucun fichier n’arrive dans `~/Downloads/AnimeLab`.

Intel x64 n’a pas été rejoué sur cette machine.

## 2. Artefact et environnement

| Élément | Valeur |
| --- | --- |
| Release | `v2.0.0`, publiée le 26 décembre 2026 à 09:14 (heure de Douala) |
| Archive | `AnimeLab-v2.0.0-macOS-arm64-UNTESTED.zip` |
| Taille | 144 245 795 octets |
| SHA-256 | `d73279e8b09ad34669d8131ab7a5a12e6c8960e7196d85a8a0fd15ab574e6d32` |
| Bundle | `AnimeLab.app`, identifiant `com.animan.desktop`, version `2.0.0` |
| Binaire | Mach-O 64-bit arm64 |
| Signature | `adhoc`, `TeamIdentifier=not set` |
| `spctl --assess` | `rejected` |
| FFmpeg / ffprobe | 9.1 Martin-Riedl, dans `Contents/Frameworks/bin/` |
| Données | `~/.animan/desktop/` (`config.json`, `diagnostics.json`, `engine.log`) |

Le SHA-256 local correspond au digest GitHub. `--version` répond `2.0.0`.

## 3. Installation et premier lancement

L’archive a été extraite dans `/Users/lume/Applications/AnimeLab/`. Le dossier contient `AnimeLab.app` et les scripts `Administration.command`, `Browser.command`, `Stop.command`.

Au premier lancement, macOS demande l’accès au réseau local. Le launcher Qt s’ouvre malgré la quarantaine encore présente (`com.apple.quarantine`). `Info.plist` ne contient pas `NSLocalNetworkUsageDescription`.

![Finder, dossier AnimeLab et invite réseau local](macos-v2.0.0-hardware/01-finder-reseau-local.jpg)

![Premier lancement du launcher avec invite réseau local](macos-v2.0.0-hardware/02-premier-lancement-launcher.jpg)

**Résultat :** installation OK. Premier lancement possible. Gatekeeper et l’invite réseau local restent visibles pour un utilisateur qui télécharge le ZIP avec Safari.

## 4. Launcher Qt — 11 onglets

Les 11 onglets s’affichent : WebUI, Server, Downloader, Directories, Requests, Proxy, Extensions, Authentication, Diagnostics, Backup, About. About indique **AnimeLab Desktop 2.0.0**. Server est réglé sur `127.0.0.1:8080`. Extensions détecte Java 21 et propose le pont Anikku (~20 Mo), laissé non installé.

![Onglet WebUI](macos-v2.0.0-hardware/03-launcher-webui.jpg)

![Onglet Server, 127.0.0.1:8080](macos-v2.0.0-hardware/04-launcher-server.jpg)

![Onglet Downloader](macos-v2.0.0-hardware/05-launcher-downloader.jpg)

![Onglet Directories avant sélection](macos-v2.0.0-hardware/06-launcher-directories.jpg)

![Onglet Requests](macos-v2.0.0-hardware/07-launcher-requests.jpg)

![Onglet Proxy](macos-v2.0.0-hardware/08-launcher-proxy.jpg)

![Onglet Extensions, Java 21 détecté](macos-v2.0.0-hardware/09-launcher-extensions.jpg)

![Onglet Authentication](macos-v2.0.0-hardware/10-launcher-authentication.jpg)

![Onglet Diagnostics avant Run checks](macos-v2.0.0-hardware/11-launcher-diagnostics.jpg)

![Onglet Backup](macos-v2.0.0-hardware/12-launcher-backup.jpg)

![Onglet About, version 2.0.0](macos-v2.0.0-hardware/13-launcher-about.jpg)

Le sélecteur de dossier macOS s’ouvre. Le dossier retenu est `/Users/lume/Downloads/AnimeLab/`.

![Sélecteur de dossier natif macOS](macos-v2.0.0-hardware/15-selecteur-dossier-macos.jpg)

![Dossier de téléchargement enregistré](macos-v2.0.0-hardware/16-dossier-telechargement.jpg)

**Résultat :** launcher OK. Les 11 onglets, About 2.0.0, le port 8080 et le sélecteur de dossier fonctionnent.

## 5. Diagnostics moteur arrêté

**Run checks** avec le moteur arrêté : frontend, stockages, base, FFmpeg 9.1, ffprobe 9.1 et Java 21 sont OK. Le backend échoue avec *Local engine is not ready*, ce qui est attendu tant que **Launch** n’a pas été cliqué.

![Diagnostics, moteur arrêté, backend en échec](macos-v2.0.0-hardware/14-diagnostics-moteur-arrete.jpg)

**Résultat :** diagnostics locaux OK. FFmpeg 9.1 embarqué répond.

## 6. Onboarding et bibliothèque

**Native window** ouvre l’assistant Welcome (thème Dark / Teal), puis le choix du dossier `~/Downloads/AnimeLab`. La bibliothèque arrive vide, avec **Discover anime**.

![Onboarding Welcome dans la fenêtre native](macos-v2.0.0-hardware/17-onboarding-welcome.jpg)

![Onboarding, dossier de téléchargement](macos-v2.0.0-hardware/18-onboarding-dossier.jpg)

![Bibliothèque vide après onboarding](macos-v2.0.0-hardware/19-bibliotheque-vide.jpg)

**Résultat :** fenêtre native WKWebView et onboarding OK.

## 7. Navigation WebUI

Feed liste AnimePahe, French-Manga, French-Stream, VoirAnime et YouTube. AnimePahe demande **Verify in WebView**. Help ouvre `getanimelab.pages.dev` (release v2.0.0).

![Feed AnimePahe, vérification requise](macos-v2.0.0-hardware/20-feed-animepahe-verification.jpg)

![Help ouvre le site getanimelab.pages.dev](macos-v2.0.0-hardware/36-aide-site.jpg)

**Résultat :** navigation OK. Les sources intégrées qui exigent une vérification affichent le bandeau prévu.

## 8. Extensions

**Open Animation Demo (CC-BY)** v1.0.0 s’installe et passe à **Enabled**. L’onglet Anikku propose d’activer le pont (~20 Mo). Le pont n’a pas été installé pendant ce test.

![Extension Open Animation Demo activée](macos-v2.0.0-hardware/21-extension-demo-activee.jpg)

![Onglet Anikku, pont JVM optionnel](macos-v2.0.0-hardware/22-anikku-pont-jvm.jpg)

**Résultat :** extension Seanime démo OK.

## 9. Recherche et fiche Sintel

Avec la source Open Animation Demo, la recherche `Sintel` renvoie un résultat. La fiche affiche 2 épisodes, VOSTFR, et **Get started**.

![Recherche Sintel sur la source démo](macos-v2.0.0-hardware/23-recherche-sintel.jpg)

![Fiche Sintel, 2 épisodes](macos-v2.0.0-hardware/24-fiche-sintel.jpg)

**Résultat :** recherche et fiche OK.

## 10. Lecture et sous-titres

Le lecteur s’ouvre. Le menu Audio & Subtitles propose `en` et `fr`, plus les vitesses. La vidéo ne démarre pas : *This video format cannot be played in this browser, or the file is unavailable.* **Open in external player** envoie Safari vers `/api/media/extension-resolve`, qui répond en JSON `verification_required` pour `download.blender.org`.

![Erreur de lecture Sintel dans WKWebView](macos-v2.0.0-hardware/25-lecteur-erreur.jpg)

![Menu sous-titres en et fr](macos-v2.0.0-hardware/26-lecteur-sous-titres.jpg)

![Safari affiche verification_required](macos-v2.0.0-hardware/27-lecteur-externe-verification.jpg)

**Résultat :** UI lecteur et sous-titres OK. Lecture Sintel en échec, liée au CDN Blender derrière Cloudflare.

## 11. Téléchargement et Cloudflare Turnstile

L’épisode 1 passe en **Verification required** (`0 MB downloaded`). **Verify in WebView** ouvre le widget Cloudflare *Verify you are human*. Après fermeture, la tâche reste bloquée. Un toast indique aussi une tentative de lecture externe. Le dossier `~/Downloads/AnimeLab` ne contient pas l’épisode. Le journal moteur confirme `VERIFICATION_REQUIRED`.

![Téléchargement Sintel en Verification required](macos-v2.0.0-hardware/28-telechargement-verification.jpg)

![Défi Cloudflare Turnstile dans la WebView](macos-v2.0.0-hardware/29-cloudflare-turnstile.jpg)

![Téléchargement toujours bloqué après la vérification](macos-v2.0.0-hardware/30-telechargement-toujours-bloque.jpg)

**Résultat :** la file détecte le challenge et ouvre la WebView. La reprise après Turnstile échoue sur ce CDN.

## 12. Paramètres, thème, mises à jour, FFmpeg

Le thème Light s’applique. **Check now** répond *Your version is up to date.* Downloads & bandwidth : 3 téléchargements simultanés, limite 0 KB/s, CPU 80 %. System & storage : FFmpeg **Operational**, dossier `~/Downloads/AnimeLab`. About : version 2.0.0, plateforme `desktop · darwin`.

![Thème Light](macos-v2.0.0-hardware/31-theme-clair.jpg)

![Check now, version à jour](macos-v2.0.0-hardware/32-mises-a-jour.jpg)

![Paramètres Downloads and bandwidth](macos-v2.0.0-hardware/33-bande-passante.jpg)

![FFmpeg Operational](macos-v2.0.0-hardware/34-ffmpeg-operationnel.jpg)

![About WebUI, version 2.0.0](macos-v2.0.0-hardware/35-about-webui.jpg)

**Résultat :** paramètres, thème, mises à jour et diagnostic FFmpeg OK.

## 13. Diagnostics moteur démarré

Moteur démarré : tous les contrôles passent, y compris backend. Le launcher affiche **Server ready**.

![Diagnostics moteur démarré, tous les contrôles OK](macos-v2.0.0-hardware/37-diagnostics-moteur-demarre.jpg)

**Résultat :** diagnostics complets OK une fois le moteur lancé.

## 14. Scripts d’administration et arrêt

`Administration.command` rouvre le launcher (**Server ready**). `Browser.command` ouvre Safari sur la bibliothèque. `Stop.command` libère le port 8080 ; Safari affiche l’écran hors ligne AniMan. Les journaux notent `timeout graceful shutdown exceeded`. Après l’arrêt, le launcher reste ouvert : le statut affiche **Server stopped**, et une ligne **Server started.** reste visible en dessous.

![Administration.command rouvre le launcher](macos-v2.0.0-hardware/38-administration-command.jpg)

![Browser.command ouvre la WebUI dans Safari](macos-v2.0.0-hardware/39-browser-command.jpg)

![Safari hors ligne après Stop.command](macos-v2.0.0-hardware/40-safari-hors-ligne.jpg)

![Launcher après arrêt, Server stopped, ligne Server started. encore visible](macos-v2.0.0-hardware/41-launcher-apres-stop.jpg)

**Résultat :** scripts `.command` OK. L’arrêt libère le port. Le warning d’arrêt gracieux reste dans les journaux. Le launcher conserve une ligne **Server started.** alors que le statut est **Server stopped**.

## 15. Tableau récapitulatif

| Étape | Résultat |
| --- | --- |
| Téléchargement, SHA-256, extraction | OK |
| Premier lancement, quarantaine, réseau local | Launcher ouvert ; invite réseau local ; Gatekeeper actif |
| Launcher Qt, 11 onglets | OK, About = 2.0.0 |
| Sélecteur de dossier macOS | OK, `~/Downloads/AnimeLab` |
| Diagnostics moteur arrêté | Frontend, stockages, FFmpeg et Java OK ; backend en attente du moteur |
| Fenêtre native, onboarding, bibliothèque | OK |
| Feed, Help | OK ; AnimePahe demande une vérification |
| Extension Open Animation Demo | Installée et activée |
| Recherche / fiche Sintel | OK |
| Lecture intégrée et sous-titres | Menu OK, lecture en échec |
| Lecteur externe | JSON `verification_required` |
| Téléchargement + Turnstile | Challenge ouvert, reprise en échec |
| Paramètres, thème, mises à jour, FFmpeg | OK |
| Diagnostics moteur démarré | Tous les contrôles OK |
| `Administration.command`, `Browser.command`, `Stop.command` | OK ; Safari hors ligne après Stop ; ligne **Server started.** encore visible |

## 16. Points bloquants

### Gatekeeper et signature

Le bundle est signé ad hoc, sans Team ID. Un ZIP téléchargé avec Safari conserve `com.apple.quarantine`. Pour un relancement propre : `xattr -dr com.apple.quarantine AnimeLab.app`, puis ouvrir le bundle depuis le dossier d’installation.

### Lecture et CDN Blender

Sintel est servi par `download.blender.org`. WKWebView ne lit pas le flux. L’endpoint `/api/media/extension-resolve` renvoie 403 `VERIFICATION_REQUIRED`. Les diagnostics FFmpeg restent verts.

### Reprise après Turnstile

La WebView de vérification s’ouvre. Après fermeture, cookies / clearance ne débloquent pas la tâche. Windows et Linux ont une WebView de vérification isolée ; macOS utilise une fenêtre Cocoa pywebview générique.

### Arrêt

`Stop.command` libère le port 8080. Le journal peut contenir `timeout graceful shutdown exceeded`. Le launcher affiche **Server stopped** et conserve la ligne **Server started.**

## 17. Périmètre non couvert

- Paquet Intel `macOS-x64-UNTESTED`.
- Installation du pont Anikku / JRE jlink.
- Lecture et mux d’un épisode réellement téléchargé (le téléchargement Sintel n’a pas abouti).
- Sources intégrées après vérification Cloudflare complète (AnimePahe, etc.).
- Notarisation Apple.

## 18. Conclusion

Sur Apple Silicon, AnimeLab v2.0.0 est utilisable pour installer, configurer, ouvrir l’UI, gérer les extensions démo et diagnostiquer FFmpeg. La lecture et le téléchargement de Sintel restent bloqués par Cloudflare sur le CDN Blender, et le premier lancement reste soumis à Gatekeeper. Le suffixe `-UNTESTED` peut être réévalué pour arm64 une fois ces points traités ou explicitement documentés. Intel reste à valider séparément.
