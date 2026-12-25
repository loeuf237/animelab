---
name: waydroid-android-testing
description: Mandatory local Android ARM64 build and instrumentation testing workflow in Waydroid BEFORE triggering or relying on GitHub Actions emulator CI. Use whenever modifying `android/**`, `android_runtime.py`, `scripts/android_*.py`, or Python/frontend code packaged into the Android APK. Exécution obligatoire des tests Android ARM64 locaux dans Waydroid avant les tests d'émulateur CI GitHub.
---

# Waydroid Local Android Testing (ARM64 via `libhoudini`)

Run local Android builds and instrumentation tests in Waydroid **before** pushing or waiting for GitHub Actions emulator CI whenever you change:
- Kotlin / Java / Gradle / C++ native code under `android/`
- `android_runtime.py` or Chaquopy bridge code
- Python backend modules or built `frontend/dist` assets synced into the APK via `:app:syncPythonSource`
- Android packaging / CI scripts (`scripts/android_*.py`, `.github/workflows/android-*.yml`)

Waydroid on this host runs `x86_64` Android with native ARM64 translation (`ro.dalvik.vm.native.bridge = libhoudini.so`, `arm64-v8a` enabled), executing ARM64 `ffmpeg-kit`, `QuickJS` JNI, Chaquopy CPython, and real System WebView locally in seconds.

## 1. Host Prerequisites & Required Environment Variables

System `java` may point to OpenJDK 25, which breaks Gradle 8.10.2 / Kotlin. Always pin Java 21, Android SDK, NDK `llvm-strip`, and Python 3.15:

```bash
export JAVA_HOME=/usr/lib/jvm/java-21-openjdk-amd64
export ANDROID_HOME=/home/paulin/Android/Sdk
export ANIMAN_BUILD_PYTHON=/home/paulin/Projets/AnimeLab/.venv/bin/python
export ANIMAN_LLVM_STRIP=/home/paulin/Android/Sdk/ndk/27.2.12479018/toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-strip
```

> **Important Gradle flag:** Always pass `--no-parallel` alongside `--no-daemon --max-workers=2`. The user's `~/.gradle/gradle.properties` enables `org.gradle.parallel=true`, which causes `:app:compileValidationKotlin` state-lock errors unless `--no-parallel` is passed.

### Packaging Constraint for Python Changes
- Check `android/requirements.txt`: `cryptography` is **intentionally excluded** on Android (`# Android AES uses javax.crypto`).
- Any desktop `cryptography` import in backend modules imported during Android startup or scraping **must** be lazy with a `javax.crypto` (`java.jclass`) fallback when `ModuleNotFoundError` occurs (see `animelab/services/extensions/recipes/runtime.py` and `animelab/media/tools.py`).
- Never edit generated copies under `android/app/src/main/python/` directly; edit top-level `animelab/` or `android_runtime.py` and let `:app:syncPythonSource` copy them during Gradle build.
- Before assembling the APK for startup/verification/source changes, also run quick local invariant checks:
  `uv run --locked python -m pytest tests/test_android_release.py tests/test_lazy_boot_invariants.py -q`.

## 2. Start & Unfreeze Waydroid

Check container/session state first. Waydroid may auto-freeze when idle.

```bash
waydroid status
```

- If `Session: STOPPED`, start the session daemon in the background (with `IsDaemon: true`, `WaitMsBeforeAsync: 500`):
  ```bash
  waydroid session start
  ```
- Wait until `waydroid status` reports `Session: RUNNING`, then unfreeze the container and ensure the UI window can take foreground focus (required for `MainActivity` / `DocumentsUI` instrumentation checks):
  ```bash
  sudo waydroid container unfreeze
  waydroid show-full-ui
  ```

## 3. Build Validation & Test APKs

### Full, Standard & Core App (`:app` isolated validation `.a11test`)
Matches `.github/workflows/release-android.yml`:
- `core`: clean store/donation-friendly edition (includes Anikku runtime, zero bundled `sources_catalog`, zero preconfigured repos, zero hardcoded repository URLs). Always build `core` **first** with `-Panimelab.excludeBundledExtensions=true` before syncing `animelab-sources`!
- `full` & `standard`: run `uv run --locked python scripts/sync_release_extensions.py` first so the latest signed extensions from `loeuf237/animelab-sources` are merged into `animelab/sources_catalog/`, then clean afterward while preserving `.gitkeep`: `find animelab/sources_catalog -mindepth 1 ! -name '.gitkeep' -exec rm -rf {} +`.

Build one flavor per Gradle invocation with `--max-workers=1` on developer laptops to avoid simultaneous R8/Chaquopy memory spikes:

```bash
# 1. Core (zero bundled extensions)
cd android && \
ANIMAN_BUILD_PYTHON=/home/paulin/.local/share/uv/python/cpython-3.15.0-linux-x86_64-gnu/bin/python3.15 \
ANIMAN_LLVM_STRIP=/home/paulin/Android/Sdk/ndk/27.2.12479018/toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-strip \
JAVA_HOME=/usr/lib/jvm/java-21-openjdk-amd64 \
./gradlew :app:assembleCoreValidation \
  -Panimelab.isolatedValidation=true -Panimelab.excludeBundledExtensions=true \
  --no-daemon --no-parallel --max-workers=1 && cd .. && \
uv run --locked python scripts/android_release.py \
  android/app/build/outputs/apk/core/validation/app-core-validation.apk /tmp/core-check \
  --validation --optimized --flavor core

# 2. Sync official signed extensions for Full & Standard
uv run --locked python scripts/sync_release_extensions.py

# 3. Standard & Full
cd android && \
ANIMAN_BUILD_PYTHON=/home/paulin/.local/share/uv/python/cpython-3.15.0-linux-x86_64-gnu/bin/python3.15 \
ANIMAN_LLVM_STRIP=/home/paulin/Android/Sdk/ndk/27.2.12479018/toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-strip \
JAVA_HOME=/usr/lib/jvm/java-21-openjdk-amd64 \
./gradlew :app:assembleStandardValidation :app:assembleStandardValidationAndroidTest \
  -Panimelab.isolatedValidation=true --no-daemon --no-parallel --max-workers=1 && \
ANIMAN_BUILD_PYTHON=/home/paulin/.local/share/uv/python/cpython-3.15.0-linux-x86_64-gnu/bin/python3.15 \
ANIMAN_LLVM_STRIP=/home/paulin/Android/Sdk/ndk/27.2.12479018/toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-strip \
JAVA_HOME=/usr/lib/jvm/java-21-openjdk-amd64 \
./gradlew :app:assembleFullValidation :app:assembleFullValidationAndroidTest \
  -Panimelab.isolatedValidation=true --no-daemon --no-parallel --max-workers=1 && cd .. && \
find animelab/sources_catalog -mindepth 1 ! -name '.gitkeep' -exec rm -rf {} +
```

Outputs:
- `android/app/build/outputs/apk/core/validation/app-core-validation.apk`
- `android/app/build/outputs/apk/full/validation/app-full-validation.apk`
- `android/app/build/outputs/apk/androidTest/full/validation/app-full-validation-androidTest.apk`
- `android/app/build/outputs/apk/standard/validation/app-standard-validation.apk`
- `android/app/build/outputs/apk/androidTest/standard/validation/app-standard-validation-androidTest.apk`

### Extension Runtime Probe (`:extension-probe`)

```bash
cd android && \
ANIMAN_BUILD_PYTHON=/home/paulin/.local/share/uv/python/cpython-3.15.0-linux-x86_64-gnu/bin/python3.15 \
ANIMAN_LLVM_STRIP=/home/paulin/Android/Sdk/ndk/27.2.12479018/toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-strip \
JAVA_HOME=/usr/lib/jvm/java-21-openjdk-amd64 \
./gradlew :extension-runtime:assembleDebug :extension-probe:assembleValidation :extension-probe:assembleValidationAndroidTest \
  --no-daemon --no-parallel --max-workers=2
```

Outputs:
- `android/extension-probe/build/outputs/apk/validation/extension-probe-validation.apk`
- `android/extension-probe/build/outputs/apk/androidTest/validation/extension-probe-validation-androidTest.apk`

## 4. Install APKs Without Unauthorized ADB

TCP ADB (`192.168.240.112:5555`) can report `unauthorized` in headless agent shells. Install cleanly through the shared `/data/local/tmp/` mount and `sudo waydroid shell --`:

```bash
sudo waydroid container unfreeze && \
sudo cp android/app/build/outputs/apk/validation/app-validation.apk /home/paulin/.local/share/waydroid/data/local/tmp/app-validation.apk && \
sudo cp android/app/build/outputs/apk/androidTest/validation/app-validation-androidTest.apk /home/paulin/.local/share/waydroid/data/local/tmp/app-validation-androidTest.apk && \
sudo chmod 644 /home/paulin/.local/share/waydroid/data/local/tmp/app-validation.apk /home/paulin/.local/share/waydroid/data/local/tmp/app-validation-androidTest.apk && \
sudo waydroid shell -- pm install -r -t /data/local/tmp/app-validation.apk && \
sudo waydroid shell -- pm install -r -t /data/local/tmp/app-validation-androidTest.apk && \
sudo rm -f /home/paulin/.local/share/waydroid/data/local/tmp/app-validation.apk /home/paulin/.local/share/waydroid/data/local/tmp/app-validation-androidTest.apk
```

If an instrumentation test installs child APKs (`REQUEST_INSTALL_PACKAGES`), grant appops:
```bash
sudo waydroid shell -- appops set com.animan.app.a11test REQUEST_INSTALL_PACKAGES allow
```

### Side-by-Side Install on a Physical USB Device (`adb`)

With `-Panimelab.isolatedValidation=true`, all 3 flavors use distinct package IDs (`com.animan.app.a11test`, `com.animan.app.standard.a11test`, `com.animan.app.core.a11test`) and install side-by-side cleanly:

```bash
adb -s <serial> install -r android/app/build/outputs/apk/core/validation/app-core-validation.apk
adb -s <serial> install -r android/app/build/outputs/apk/full/validation/app-full-validation.apk
adb -s <serial> install -r android/app/build/outputs/apk/standard/validation/app-standard-validation.apk
adb -s <serial> logcat -d --pid=$(adb -s <serial> shell pidof com.animan.app.core.a11test) | rg "python\.stderr|Verification|Media"
```

## 5. Run Instrumentation Suites & Inspect Logcat

### Run `:app` Validation Suite

```bash
sudo waydroid shell -- logcat -c && \
sudo waydroid shell -- am instrument -w -r com.animan.app.a11test.test/androidx.test.runner.AndroidJUnitRunner
```

Expected outcome:
- `EmbeddedEngineTest#embeddedEngineAndNativeMedia` passes (Chaquopy startup, FastAPI HTTP routes, Vue WebView onboarding + home render, `DocumentsUI` picker cancel, `ffmpeg`/`ffprobe` native media + AES-128 HLS + subtitle mux + MediaStore export hash check, `SeanimeJsBridge.validateSyntax` + `invoke`, self-update inspection).
- `ExtensionResponsePipeTest` (2 tests) passes.
- `VerificationFlowTest` (2 tests) passes (verifies in-app `VerificationActivity` WebView routing rather than external browser fallback).
- `NativeExtensionIntegrationTest` and `SourceJourneyTest` skip via `assumeTrue` unless opt-in fixture/network args (`-e install_native_fixture true`) are supplied.
- Expect `OK (8 tests)` (5 active + 3 opt-in skipped via `AssumptionViolatedException`) and 0 failures.

### Run `:extension-probe` Suite

Run the JNI & network gateway tests directly:
```bash
sudo waydroid shell -- logcat -c && \
sudo waydroid shell -- am instrument -w -r \
  -e class com.animan.extensions.probe.QuickJsABITest,com.animan.extensions.probe.NetworkGatewayTest \
  com.animan.extensions.probe.test/androidx.test.runner.AndroidJUnitRunner
```

> **GAPPS Play Protect Caveat:** Waydroid's GAPPS image includes Play Store (`com.android.vending`), which can intercept PackageInstaller UI with `PlayProtectDialogsActivity` when `ExtensionAPKTest` installs legacy `targetSdk` fixtures (such as `api14`). Run `QuickJsABITest,NetworkGatewayTest` separately on GAPPS images, or run the full `ExtensionAPKTest` only on a non-GAPPS (`VANILLA`) image or with Play Protect disabled.

### Check Logcat for Errors or Crashes

Always inspect logs after any run, especially if an HTTP endpoint returns `500` or a test times out:

```bash
sudo waydroid shell -- logcat -d -b crash
sudo waydroid shell -- logcat -d -s AnimanEngine:I SeanimeJsBridge:W ANIMELAB_APK_PROOF:I AndroidRuntime:E
sudo waydroid shell -- logcat -d | grep -i -E "python\.stderr|traceback|exception" | tail -n 80
```

### Visual UI Verification (Screenshots)

Whenever capturing Android UI screenshots from Waydroid (`sudo waydroid shell -- screencap -p > /tmp/screen.png`), delegate the visual inspection of those screenshots to a dedicated visual verification agent targeting **`Gemini 4 Hydrogen Medium`** (pinned via `swarm` when in `/swarm`, or via `invoke_subagent` `research` / `Model: "flash"` outside `/swarm`, per `~/.gemini/config/rules/visual-ui-verification.md`).

## 6. Cleanup After Verification

Remove temporary test APKs, uninstall disposable test packages, and stop Waydroid when finished so it does not hold ~2 Go of idle RAM alongside IDEs and Gradle builds:

```bash
sudo rm -f /home/paulin/.local/share/waydroid/data/local/tmp/*.apk
sudo waydroid shell -- pm uninstall com.animan.app.a11test.test || true
sudo waydroid shell -- pm uninstall com.animan.extensions.probe.test || true
waydroid session stop || true
```
