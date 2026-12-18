# Google Play Protect Appeals — Submission Template

- **Official Form URL (always keep `?hl=en`):** https://support.google.com/googleplay/android-developer/contact/protectappeals?hl=en
  *(Open in Incognito/Private mode if your browser redirects to `play.google.com/console/help`.)*

## Form Fields

| Field | Value |
| --- | --- |
| **Developer name** | `{{DEVELOPER_NAME}}` *(optional — default `AnimeLab` or the submitting maintainer's name/handle)* |
| **Application package name** | `com.animan.app` |
| **SHA256 Hash of the apk of the uploaded file on Virus Total** | `{{APK_SHA256}}` |

## Additional Information to Support Your Appeal (Copy-Paste in English)

```text
Subject: Google Play Protect False Positive Appeal — AnimeLab (com.animan.app v{{VERSION}})

Hello Google Play Protect Review Team,

I am a maintainer of AnimeLab (package name: com.animan.app), an open-source (GPL-3.0-only) self-hosted and mobile anime library manager and offline media downloader distributed via GitHub Releases. Users sideloading the official signed APK (v{{VERSION}}, versionCode {{VERSION_CODE}}) are encountering a "Harmful app blocked" warning from Play Protect.

Below are the verifiable technical details and clean binary scan for audit:

1. Full Public Source Code & Reproducible CI Provenance
- Repository: https://github.com/loeuf237/animelab
- Official Release: https://github.com/loeuf237/animelab/releases/tag/v{{VERSION}}
- Direct APK URL: https://github.com/loeuf237/animelab/releases/download/v{{VERSION}}/AnimeLab-v{{VERSION}}-Android-arm64.apk
- APK SHA-256: {{APK_SHA256}}
- VirusTotal Binary Scan ({{VT_SCORE}} detections): {{VT_URL}}
- Signing Certificate SHA-256: bdfde1d5b941680c8efb28f8692d894294762a9ad02292805457d5a82a3160b5
- Every APK is compiled and signed inside public GitHub Actions workflows with published SHA256SUMS.txt, Ed25519 signatures (SHA256SUMS.txt.sig), 16 KB ELF alignment checks, and automated Android instrumentation validation.

2. Why Embedded Runtimes Are Present (No Silent Remote Payloads)
- AnimeLab bundles Python 3.13 via Chaquopy (curl_cffi, pydantic-core, FastAPI/local loopback server), FFmpegKit (media remuxing/subtitles), and QuickJS locally inside the signed APK at build time.
- The app contains zero telemetry, zero ads, zero analytics SDKs, and never downloads hidden executable payloads in the background.

3. Strict Scoping of Sensitive Permissions & Dynamic Code Loading
- REQUEST_INSTALL_PACKAGES / REQUEST_DELETE_PACKAGES / QUERY_ALL_PACKAGES:
  Used exclusively for:
  (a) User-initiated in-app updates, where the downloaded APK is strictly verified to match both package name (com.animan.app) and the exact installed production signing certificate (bdfde1d5...) before Android's PackageInstaller prompt is shown.
  (b) Optional third-party Aniyomi-compatible extension APKs explicitly installed and trusted by the user.
- Extension Isolation (:extensions process):
  PathClassLoader is only invoked inside a non-exported isolated process (android:process=":extensions", android:exported="false") for extension APKs explicitly approved by the user per (packageName, versionCode, signingCertSha256) tuple.

4. Minimal Attack Surface & Network Security
- android:networkSecurityConfig enforces cleartextTrafficPermitted="false" globally, permitting HTTP only on loopback (127.0.0.1 and localhost) for the embedded UI/server bridge.
- android:allowBackup="false" and android:debuggable="false".
- The app does NOT request MANAGE_EXTERNAL_STORAGE, Accessibility Services, Notification Listener access, SMS, Call Log, or Location permissions.

Please review and whitelist AnimeLab v{{VERSION}} (com.animan.app, APK SHA-256 {{APK_SHA256}}, signing certificate SHA-256 bdfde1d5b941680c8efb28f8692d894294762a9ad02292805457d5a82a3160b5) so users installing official signed releases are not blocked by Play Protect.

Thank you for your time and review.
```
