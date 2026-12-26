# Hybrid Desktop Anikku Engine & Extension Recipes

Starting with **AnimeLab v2.0.0**, Desktop and Server builds run Aniyomi/Anikku/Animiru APK extensions through a **two-tier Hybrid Engine** while keeping **0 MB of JVM runtime bundled by default**.

## Tier 1 — Zero-JVM Pure-Python Engine (Always Available)

When no Desktop JVM runtime is installed (or when `ANIMELAB_DISABLE_DESKTOP_JVM=1` is set), AnimeLab decodes APK DEX bytecode statically in Python (`animelab/services/extensions/aniyomi/dex_parser.py`) into a serializable `SourceRecipe`:

- **HTML & AJAX Interpreter** (`container.py`): Executes extracted CSS selectors, request paths, pagination templates, episode lists, and iframe/player resolution over AnimeLab's shared HTTP transport (with cookie jars, proxy settings, and verification prompts).
- **Phase A — REST JSON & GraphQL Interpreter** (`api_interpreter.py`): Extracts `kotlinx.serialization` `PluginGeneratedSerialDescriptor` schemas and GraphQL query constants from DEX bytecode, normalizes `%var` placeholders, evaluates JSONPath/JMESPath expressions, and executes JSON/GraphQL API extensions without any JVM.

## Tier 2 — Optional On-Demand Desktop JVM Runtime (`desktop-extension-runtime`)

For compiled Kotlin extensions that rely on custom bytecode, AES/crypto helpers, embedded QuickJS scripts, or local loopback servers, AnimeLab provides an isolated standalone Gradle Kotlin/JVM worker at [`desktop-extension-runtime/`](../desktop-extension-runtime/):

- Converts extension DEX bytecode on the fly using `dex2jar` + OW2 ASM (`COMPUTE_MAXS` / Java 5 classfile normalization, no `-Xverify:none`).
- Runs `extensions-lib` with desktop `AndroidCompat` shims, Mozilla Rhino QuickJS compatibility, and a loopback NanoHTTPD RPC server (`animelab/services/extensions/aniyomi/desktop_jvm.py`).
- **Lazy startup**: Zero JVM processes start at boot; the worker is spawned lazily only when an Anikku extension requires it and shares cookies/verification state with AnimeLab.
- **0 MB bundled & system Java 17+ priority**:
  - System Java 17+ is always preferred when installed (`JAVA_HOME`, `PATH`, or standard OS JVM paths).
  - Users can install only the ~20 MB bridge JAR (when system Java 17+ is present) or the bridge + ~25 MB minimal `jlink` Java 21 JRE into `~/.animan/runtime/` via **Desktop Launcher → Extensions** or **Extensions → Anikku**, sourced from the dedicated [`desktop-jvm-runtime`](https://github.com/loeuf237/animelab/releases/tag/desktop-jvm-runtime) release with SHA-256 verification, optional Ed25519 signature checks, and instant hot-reload (`jvm_installer.py`).

## Android Native APK Runtime

On Android (**Full** and **Core** editions), Anikku/Aniyomi APKs run natively inside the isolated `:extension-runtime` process (`android/extension-runtime/`) with explicit per-package `(packageName, versionCode, signingCertSha256)` user approval, loopback `HttpServer` rewriting, concurrent lazy hoster resolution, and IPC compaction. See [the Aniyomi/Anikku study](studies/aniyomi-anikku/README.md) for architectural details.
