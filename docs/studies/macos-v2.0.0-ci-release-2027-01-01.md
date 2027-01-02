# Rapport CI et release macOS — AnimeLab v2.0.0

Date : 1er janvier 2027 (heure de Douala).  
Périmètre : paquet `AnimeLab-v2.0.0-macOS-arm64-UNTESTED.zip`, workflows actuels de `main` (`13c9e03`), et processus de publication unifié.  
Machine de validation : macOS 26.6.2, Apple Silicon (`arm64`).  
Issue de suivi : [#55](https://github.com/loeuf237/animelab/issues/55).

Ce rapport relie le test matériel de la release macOS aux fichiers CI actuels, puis propose des changements concrets pour réduire les bugs livrés.

## 1. Synthèse

La release **v2.0.0** a été publiée le 26 décembre 2026 à 09:14 (heure de Douala). Le workflow [Release Android and desktop](https://github.com/loeuf237/animelab/actions/runs/51918643384) a réussi, y compris les jobs `Build macOS-arm64` (~3 min) et `Build macOS-x64` (~15 min). Le SHA-256 de l’archive Apple Silicon correspond à GitHub : `d73279e8b09ad34669d8131ab7a5a12e6c8960e7196d85a8a0fd15ab574e6d32`.

Le test sur Mac réel montre que le launcher Qt, la fenêtre native, Safari, l’onboarding, les extensions démo, les diagnostics FFmpeg 9.1 et les scripts `.command` fonctionnent. Trois classes de défauts restent visibles pour un utilisateur :

1. **Gatekeeper** : signature ad hoc, pas de Team ID, `spctl` rejette le bundle, quarantaine Safari conservée.
2. **Lecture WKWebView** : Sintel échoue avec *This video format cannot be played in this browser, or the file is unavailable* ; le lecteur externe reçoit `verification_required`.
3. **Vérification Cloudflare** : la file de téléchargement passe en `VERIFICATION_REQUIRED` et ouvre Turnstile, puis la tâche reste bloquée après fermeture de la fenêtre.

Ces défauts passent la CI actuelle. `ci.yml` n’exécute aucun job macOS. `release-desktop.yml` compile le bundle, lance `--self-test` / `--auth-self-test` / le cycle headless, puis archive. Les sondes `--launcher-self-test` et `--gui-self-test` tournent sur Windows (et le launcher sur Linux) ; elles sont **sautées** sur macOS. Android, lui, bloque la publication tant que les émulateurs API 29, 30 et 35 n’ont pas validé l’APK.

Le statut `-UNTESTED` et `macos_hardware_tested: false` décrivent donc encore le processus, même après ce test Apple Silicon. Intel n’a pas été rejoué ici.

## 2. Ce que le test matériel a établi

| Étape | Résultat | Lien avec la CI |
| --- | --- | --- |
| Téléchargement, SHA-256, extraction | OK | Checksums publiés ; pas de test d’extraction/`ditto` après archive |
| Premier lancement, quarantaine, réseau local | Launcher ouvert ; invite réseau local ; Gatekeeper actif | Aucune sonde Gatekeeper, Info.plist, ni App Translocation |
| Launcher Qt, 11 onglets | OK, About = 2.0.0 | `--launcher-self-test` existe, mais n’est pas lancé sur macOS en release |
| Fenêtre native WKWebView, onboarding, bibliothèque | OK | `--gui-self-test` existe, sauté sur macOS |
| Extension Open Animation Demo | Installée et activée | Sync des extensions au build ; pas de parcours UI macOS |
| Recherche / fiche Sintel | OK | Tests sources hors CI macOS packagée |
| Lecture intégrée et sous-titres `en`/`fr` | Menu OK, lecture en échec | `--self-test` encode un MP4 32×32 hors WebView |
| Téléchargement + Turnstile | `VERIFICATION_REQUIRED`, cookies non repris | Pas de WebView de vérification macOS isolée, contrairement à Windows/Linux |
| Paramètres, thème, mises à jour, FFmpeg | OK | Diagnostics headless couvrent FFmpeg, pas le lecteur |
| `Administration.command`, `Browser.command`, `Stop.command` | OK ; Safari hors ligne après Stop | Cycle headless testé ; scripts `.command` et `--stop` CLI absents du job macOS |
| Arrêt | Port 8080 libéré ; journal `timeout graceful shutdown exceeded` | `--self-test` exige l’arrêt du serveur, sans seuil sur ce warning |

Fichiers et journaux utiles : `~/.animan/desktop/config.json`, `diagnostics.json`, `engine.log`. Bundle installé : `/Users/lume/Applications/AnimeLab/AnimeLab.app`, identifiant `com.animan.desktop`, `Signature=adhoc`, `TeamIdentifier=not set`.

## 3. Lecture de la CI actuelle

### 3.1 `ci.yml` — aucun runner macOS

Le workflow **CI** se déclenche sur chaque push, pull request et `workflow_dispatch`. Jobs actuels :

| Job | Runner | Rôle |
| --- | --- | --- |
| Windows desktop launcher and native window | `windows-2022` | pytest desktop + `launcher-check --source` + `gui-check --source` |
| Python quality | `ubuntu-22.04` | lock, i18n, ruff, mypy |
| Docker server build and persistence | `ubuntu-22.04` | image + smoke |
| Interface tests and build | `ubuntu-22.04` | lint, typecheck, unit, Playwright, build Vue |
| Python 3.15 tests | `ubuntu-22.04` | suite pytest complète |
| Android manifest and launcher resources | `ubuntu-22.04` | ressources Gradle |

La porte de publication de `release-desktop.yml` exige seulement que ce workflow **CI**, événement `push`, ait réussi sur le SHA du tag. Un commit peut donc être tagué alors qu’aucun binaire Cocoa, Qt macOS, WKWebView ou FFmpeg Martin-Riedl n’a été exercé depuis la dernière release.

Le job Windows de `ci.yml` est le bon modèle : il attrape les régressions de launcher **avant** le tag. macOS n’a pas d’équivalent.

### 3.2 `release-desktop.yml` — build macOS sans sondes GUI

Matrice desktop :

- `windows-2022` → `Windows-x64` (35 min)
- `ubuntu-24.04` → `Linux-x64` (35 min)
- `macos-15` → `macOS-arm64` (45 min)
- `macos-15-intel` → `macOS-x64` (45 min)

Étapes macOS réellement exécutées pour v2.0.0 :

1. Build et tests Vue (`npm ci`, `npm test`, `npm run build`) — sans Playwright.
2. Téléchargement FFmpeg/ffprobe 9.1 Martin-Riedl, contrôle SHA-256, `xattr` sur les outils de **build**.
3. `pip install -r requirements-desktop.txt` (pas `uv sync --locked`).
4. `scripts/sync_release_extensions.py`.
5. `desktop_release.py prepare` — écrit toujours `'macos_hardware_tested': False`.
6. PyInstaller via `animelab.spec` (`codesign_identity=None`, `entitlements_file=None`).
7. `desktop_release.py check` : `--self-test`, `--auth-self-test`, supervisor headless, diagnostics, stop, relance, kill orphelin.
8. Archive `ditto` vers `AnimeLab-vX.Y.Z-macOS-*-UNTESTED.zip`.

Étapes **sautées** sur les deux jobs macOS v2.0.0 (confirmé dans les logs du run `51918643384`) :

- `Render and close the actual packaged Windows native window` (`gui-check`)
- `Render all tabs of the packaged Windows launcher` (`launcher-check`)
- `Render all tabs of the packaged Linux launcher`

`docs/desktop-distribution.md` le dit déjà : `--gui-self-test` et `--launcher-self-test` existent, CI les lance sur Windows, et « these automated checks do not certify real-hardware playback ». Sur macOS, même ces sondes packagées manquent.

`--self-test` imprime `"gui_hardware_tested": False`. Il vérifie le SPA, `curl_cffi`, les plugins Qt, et un encode FFmpeg local. Il n’ouvre ni Qt, ni WKWebView, ni le lecteur.

### 3.3 Écart avec Android

`release-android.yml` enchaîne `build` → `device-tests` (API 29/30/35) → `prepare-release`. `checksums --include-android` refuse un manifeste dont `emulator_api_levels_tested` n’est pas `[29, 30, 35]`. macOS n’a aucun job `device-tests` / `hardware-smoke` équivalent, et `checksums` n’exige aucun champ de validation macOS.

### 3.4 Packaging et Info.plist

`animelab.spec` produit `AnimeLab.app` avec :

```text
bundle_identifier='com.animan.desktop'
info_plist={CFBundleShortVersionString, CFBundleVersion, NSHighResolutionCapable}
codesign_identity=None
```

Le plist installé ne contient que 10 entrées. Il manque notamment `NSLocalNetworkUsageDescription`, alors que le premier lancement a demandé l’accès au réseau local. Les binaires FFmpeg embarqués vivent dans `Contents/Frameworks/bin/` et répondent `ffmpeg version 9.1`. Windows embarque FFmpeg 7.1.1 via Chocolatey : les deux plateformes ne valident pas le même outillage média.

Windows et Linux ont chacun une WebView de vérification isolée (`windows_verification_webview.py`, `linux_verification_webview.py`). Sur macOS, `window.py` retombe sur `webview.create_window(...)` Cocoa. Le test Sintel a ouvert Turnstile, puis la file est restée en `VERIFICATION_REQUIRED` : le pont cookies WKWebView n’est pas couvert par une sonde packagée.

### 3.5 Processus de release documenté

Le runbook `.agents/skills/animelab-release-process/SKILL.md` impose :

- bump de version et notes ;
- sync des extensions signées ;
- CI `push` verte sur le SHA exact **avant** le tag ;
- conservation des binaires FFmpeg macOS pinnés (jamais `brew install ffmpeg`) ;
- vérification des assets, dont les deux ZIP `-UNTESTED`.

Il n’impose pas de smoke macOS packagé, ni de checklist matérielle, ni de brouillon GitHub avant `make_latest: true`. La publication est directe (`draft: false`). Un ZIP macOS cassé pour Gatekeeper, Qt ou WKWebView devient donc « latest » dès que `--self-test` headless passe.

`tests/test_release_tools.py` verrouille le suffixe `-UNTESTED`, le timeout 45 min et le téléchargement FFmpeg pinné. Il ne vérifie pas que `gui-check` / `launcher-check` tournent sur `runner.os == 'macOS'`.

## 4. Cartographie bugs → trous CI / release

| Défaut observé | Pourquoi la CI le laisse passer | Contrôle qui l’aurait vu |
| --- | --- | --- |
| Gatekeeper / ad hoc / quarantaine | Aucun `codesign`, `spctl`, ni lancement depuis un ZIP quarantiné | Job macOS : `codesign -dv`, `spctl --assess`, ouverture après `ditto -x -k` |
| Invite réseau local sans texte dédié | Info.plist minimal, non asserté | Test : clés plist obligatoires |
| Launcher / fenêtre non sondés en release macOS | `if: runner.os == 'Windows'` / Linux seulement | Étendre `launcher-check` et `gui-check` à macOS |
| Régression Cocoa possible entre deux tags | `ci.yml` sans job macOS | Job PR `macos-15` source, comme Windows |
| Lecture WKWebView Sintel | Self-test média hors WebView | Fixture locale H.264/AAC + HLS dans `--gui-self-test` ou smoke packagé |
| Turnstile puis téléchargement toujours bloqué | Pas de WebView macOS isolée ; pas de test cookie post-fermeture | Smoke vérification avec fixture HTTP locale + import cookies |
| Scripts `.command` | Archive créée, scripts non exécutés | Extraire le ZIP et lancer `--admin` / `--browser` / `--stop` |
| Warning d’arrêt gracieux | Stop headless vérifie le code retour, pas les journaux | Faire échouer `check` si `timeout graceful shutdown exceeded` |
| `-UNTESTED` figé | Suffixe et `macos_hardware_tested` codés en dur | Champ manifeste + critère de publication |
| Intel non rejoué | Seul arm64 a été testé ici | Même smoke sur `macos-15-intel` avant de retirer `-UNTESTED` x64 |

## 5. Améliorations proposées

Priorité : d’abord les contrôles qui auraient bloqué ou signalé les défauts v2.0.0, ensuite le packaging, ensuite le processus humain.

### P0 — À faire avant la prochaine release desktop

**1. Ajouter un job macOS dans `ci.yml`, calqué sur Windows.**  
Runner `macos-15`, `uv sync --locked --group desktop`, pytest desktop, `launcher-check --source`, `gui-check --source`. Déclencher sur PR et push. Cela détecte les casses Qt/Cocoa/WKWebView avant le tag, alors que la release actuelle ne les voit jamais.

**2. Lancer `launcher-check` et `gui-check` sur les jobs macOS de `release-desktop.yml`.**  
Les commandes existent déjà (`desktop.py --launcher-self-test` / `--gui-self-test`). Il suffit d’élargir les `if:` :

```yaml
- name: Render all tabs of the packaged desktop launcher
  if: runner.os == 'Windows' || runner.os == 'macOS' || runner.os == 'Linux'
  run: ...
- name: Render and close the packaged native window
  if: runner.os == 'Windows' || runner.os == 'macOS'
  run: python scripts/desktop_release.py gui-check
```

Linux garde `xvfb-run` pour le launcher. Uploader `native-window-check.log` et `native-launcher-check.log` aussi pour `macOS-arm64` / `macOS-x64`.

**3. Étendre `tests/test_release_tools.py`.**  
Le test workflow doit exiger `launcher-check` et `gui-check` pour macOS, comme il exige déjà le SHA-256 FFmpeg et le timeout 45 min. Sinon un futur `if: runner.os == 'Windows'` peut à nouveau exclure macOS sans faire échouer la CI Linux.

**4. Smoke post-archive sur le ZIP réellement publié.**  
Aujourd’hui `check` s’exécute sur `dist/AnimeLab.app`, puis `archive` produit le ZIP. Ajouter après `ditto` :

- extraire avec `ditto -x -k` dans un dossier temporaire ;
- vérifier la présence de `AnimeLab.app`, `Administration.command`, `Browser.command`, `Stop.command` ;
- `codesign -dv` et `file` sur le Mach-O ;
- `--version`, `--diagnose --report-file`, `--headless` puis `--status` puis `--stop` ;
- exécuter les trois `.command` (ou au minimum `--admin` / `--browser` / `--stop`).

Cela couvre le layout utilisateur, que le self-test actuel ne voit pas.

**5. Enrichir `--gui-self-test` d’une lecture locale.**  
Servir un MP4 H.264/AAC et un HLS minuscule depuis le moteur de test, ouvrir le lecteur, attendre `video.readyState` / absence du message *format cannot be played*. La fixture reste hors ligne. Le cas Sintel/Blender CDN reste un test manuel, mais une régression WKWebView de codecs de base serait alors bloquante.

### P1 — Réduire les bugs visibles dès le premier lancement

**6. Compléter `Info.plist`.**  
Ajouter au minimum :

- `NSLocalNetworkUsageDescription` (serveur loopback / découverte locale) ;
- `LSMinimumSystemVersion` alignée sur `macos-15` et les Mac encore supportés ;
- `NSHumanReadableCopyright`.

Faire échouer `prepare` ou un test si une clé manque.

**7. Signature ad hoc déterministe, puis notarisation optionnelle.**  
Même sans compte Developer ID, un `codesign --force --deep --sign -` après PyInstaller, plus `codesign --verify --deep --strict`, stabilise le bundle. Quand les secrets Apple existent, enchaîner Developer ID + `notarytool` + staple, et seulement alors envisager un `.dmg`. Tant que `TeamIdentifier` est vide, conserver une note Gatekeeper explicite et le geste `xattr -dr com.apple.quarantine` **ciblé**.

**8. WebView de vérification macOS isolée.**  
Porter l’équivalent de `windows_verification_webview.py` / `linux_verification_webview.py` vers WKWebView : `WKWebsiteDataStore` dédié, export des cookies, reprise de la tâche. Ajouter un test packagé : fixture locale qui pose un cookie, fermeture de la fenêtre, assertion que le moteur a importé ce cookie. Le test Sintel a montré que l’UI Turnstile s’ouvre ; la reprise de session est le trou.

**9. Aligner l’arrêt.**  
`desktop.py` fixe `timeout_graceful_shutdown=10`. `--stop` attend jusqu’à 85 s. Le test matériel a vu `timeout graceful shutdown exceeded` alors que le port était bien libéré. Journaliser la cause, allonger le délai si des workers média sont actifs, et faire échouer `desktop_release.py check` si ce warning apparaît pendant le smoke d’arrêt.

**10. Exécuter FFmpeg depuis le bundle, quarantaine comprise.**  
Après archive, lancer `AnimeLab.app/Contents/Frameworks/bin/ffmpeg -version` **sans** retirer la quarantaine des outils, pour détecter un blocage Gatekeeper des binaires Martin-Riedl. Le job de build retire déjà `com.apple.quarantine` des outils de compilation ; l’utilisateur, lui, reçoit le ZIP Safari.

### P2 — Processus de release

**11. Publier d’abord en brouillon.**  
`softprops/action-gh-release` avec `draft: true`, puis un job `macos-acceptance` (smoke P0 + checklist). Passer `draft: false` et `make_latest: true` seulement ensuite. Android a déjà une validation appareil avant publication ; macOS peut suivre le même principe.

**12. Remplacer le booléen figé `macos_hardware_tested`.**  
`prepare()` écrit toujours `False`. Introduire dans `build-info-macOS-*.json` :

- `packaged_launcher_tested`
- `packaged_gui_tested`
- `archive_smoke_tested`
- `hardware_tested` (renseigné seulement après un rapport comme celui-ci)

`checksums` peut exiger les trois premiers à `true` avant publication. Garder `-UNTESTED` dans le nom de fichier tant que `hardware_tested` est faux **pour cette architecture**.

**13. Checklist matérielle obligatoire, courte, versionnée.**  
Reprendre le protocole de l’issue #55, mis à jour pour v2.x :

1. Extraction ZIP + Gatekeeper / `xattr` ciblé  
2. Launcher 11 onglets + fenêtre native + `.command`  
3. Onboarding + choix de dossier  
4. Source + vérification WebView + reprise téléchargement  
5. Téléchargement + FFmpeg/ffprobe + lecture locale  
6. Diagnostics + Stop  

Joindre le rapport (OS, puce, SHA-256) à l’issue #55 **avant** de retirer `-UNTESTED`. Intel reste requis séparément.

**14. Workflow `release-desktop.yml` en `workflow_dispatch` avant le tag.**  
Le dispatch existe déjà (`publish` défaut `false`, `source_ref` pour un build de test). En faire une étape du runbook : builder `main` sans publier, télécharger les artefacts macOS, lancer le smoke, **puis** taguer. Aujourd’hui le premier build macOS packagé d’un SHA arrive souvent au moment du tag.

**15. Aligner les dépendances de release sur `uv lock`.**  
La CI source utilise `uv sync --locked`. La release desktop fait `pip install -r requirements-desktop.txt`. Un écart de roue PySide6/pywebview peut n’apparaître qu’au tag. Préférer `uv` aussi sur les runners macOS.

**16. Mettre à jour le `default: v2.0.0` du dispatch** à chaque bump, comme le runbook le demande déjà, pour éviter un rebuild accidentel de l’ancienne version.

**17. Documenter l’écart FFmpeg 9.1 (macOS) / 7.1.1 (Windows).**  
Soit pinner la même ligne majeure partout, soit ajouter au self-test macOS un mux MKV + piste sous-titres, puisque v2.0.0 met en avant le lecteur multi-pistes.

### P3 — Quand le smoke P0 est vert

**18. Packaging `.dmg`** (périmètre de l’issue #55), avec lien symbolique vers `/Applications` et consigne Gatekeeper dans le volume.

**19. Job `macos-15-intel` dans la CI PR**, éventuellement `continue-on-error` au début si le quota Intel est contraint ; le garder bloquant en release.

**20. Ne retirer `-UNTESTED` arm64** qu’après P0 + checklist matérielle arm64. Ne retirer `-UNTESTED` x64 qu’après le même passage sur Intel.

## 6. Plan d’implémentation suggéré

Ordre recommandé, chaque étape restant petite :

1. Tests `test_release_tools.py` qui échouent tant que macOS n’exécute pas `launcher-check` / `gui-check`.
2. Étendre `release-desktop.yml` (P0.2) et uploader les logs.
3. Ajouter le job `macos-launcher` dans `ci.yml` (P0.1).
4. Smoke post-`ditto` + scripts `.command` (P0.4).
5. Fixture de lecture locale dans `--gui-self-test` (P0.5).
6. Info.plist + `codesign --verify` (P1.6–P1.7).
7. WebView de vérification macOS + test cookies (P1.8).
8. Brouillon de release + champs de manifeste (P2.11–P2.12).

Les étapes 1 à 4 réduisent déjà fortement le risque de livrer un `.app` qui compile mais ne s’ouvre pas, ou dont le launcher/WKWebView est cassé. Les étapes 5 à 7 visent les défauts réellement vus sur v2.0.0 (lecture, Turnstile, Gatekeeper).

## 7. Ce que la CI actuelle fait bien

- FFmpeg/ffprobe macOS pinnés par URL **et** SHA-256, avec retries `curl` (évite le build Homebrew trop lent, surtout Intel).
- Self-test packagé : SPA, `curl_cffi`, Qt plugins, FFmpeg, auth, supervisor, diagnostics, stop, verrou orphelin.
- Sync des extensions signées avant packaging.
- Porte « CI push verte sur le SHA exact » avant publication.
- Checksums + signature Ed25519 de `SHA256SUMS.txt`.
- Timeouts macOS 45 min adaptés (Intel v2.0.0 ≈ 15 min).
- Android : signature de production et tests émulateur bloquants.

Ces gardes expliquent pourquoi le bundle v2.0.0 **démarre** et pourquoi FFmpeg 9.1 répond. Elles ne couvrent pas le premier lancement Gatekeeper, le launcher packagé macOS, WKWebView, ni la reprise Cloudflare.

## 8. Conclusion

La CI macOS actuelle est une CI de **compilation et de self-test headless**. Windows a déjà une CI de **fenêtre native**. Android a déjà une CI d’**appareil**. macOS est publié en `latest` avec le suffixe `-UNTESTED`, ce qui est cohérent avec l’absence de sondes GUI, et insuffisant dès lors que des utilisateurs téléchargent le ZIP.

Le test Apple Silicon de v2.0.0 valide le démarrage, l’UI et FFmpeg. Il invalide l’idée que `--self-test` suffit : la lecture WKWebView et la reprise après Turnstile échouent, et Gatekeeper reste le premier obstacle. Les correctifs P0 (job CI macOS, sondes GUI en release, smoke du ZIP, test workflow) sont le levier le plus direct pour minifier les bugs de la prochaine release.

Intel x64 n’a pas été validé sur matériel réel dans ce rapport.
