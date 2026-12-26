plugins {
    id("org.jetbrains.kotlin.jvm") version "2.4.0"
    id("org.jetbrains.kotlin.plugin.serialization") version "2.4.0"
}

java {
    sourceCompatibility = JavaVersion.VERSION_17
    targetCompatibility = JavaVersion.VERSION_17
}

kotlin {
    compilerOptions {
        jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17)
        freeCompilerArgs.add("-Xjvm-default=all-compatibility")
        freeCompilerArgs.add("-Xcontext-parameters")
    }
}

// Reuse the pure-Kotlin extensions-lib 16 API and codec from :extension-runtime
// without duplicating source files across Android and Desktop.
sourceSets {
    main {
        kotlin.srcDir("../android/extension-runtime/src/main/java")
        kotlin.exclude(
            "com/animan/extensions/APKSignatures.kt",
            "com/animan/extensions/ExtensionHostClient.kt",
            "com/animan/extensions/ExtensionPreferences.kt",
            "com/animan/extensions/ExtensionRuntimeService.kt",
            "eu/kanade/tachiyomi/network/AndroidCookieJar.kt",
            "eu/kanade/tachiyomi/network/GatewayInterceptor.kt",
            "eu/kanade/tachiyomi/network/JavaScriptEngine.kt",
            "eu/kanade/tachiyomi/network/NetworkHelper.kt",
        )
    }
}

dependencies {
    implementation("org.jspecify:jspecify:1.0.0")
    implementation("com.squareup.okhttp3:okhttp:5.4.0")
    implementation("org.jsoup:jsoup:1.22.2")
    implementation("io.reactivex:rxjava:1.3.8")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-core:1.10.2")
    implementation("org.jetbrains.kotlinx:kotlinx-serialization-json:1.9.0")
    implementation("org.jetbrains.kotlinx:kotlinx-serialization-json-okio:1.9.0")
    implementation("com.github.mihonapp:injekt:91edab2317")
    implementation("org.nanohttpd:nanohttpd:2.3.1")
    implementation("org.json:json:20240303")
    implementation("org.mozilla:rhino:1.7.15")
    implementation("net.dongliu:apk-parser:2.6.10")
    implementation("com.github.ThexXTURBOXx.dex2jar:dex-translator:v63")
    implementation("org.ow2.asm:asm:9.7.1")
    implementation("org.ow2.asm:asm-tree:9.7.1")
    implementation("org.ow2.asm:asm-commons:9.7.1")
}

tasks.register<Jar>("desktopRuntimeJar") {
    group = "build"
    description = "Assembles a standalone fat JAR for the AnimeLab Desktop Anikku JVM runtime."
    archiveBaseName.set("animelab-desktop-extension-runtime")
    archiveClassifier.set("")
    archiveVersion.set("")
    duplicatesStrategy = DuplicatesStrategy.EXCLUDE
    manifest {
        attributes["Main-Class"] = "com.animan.desktop.DesktopRuntimeServerKt"
    }
    from(sourceSets.main.get().output)
    dependsOn(configurations.runtimeClasspath)
    from({
        configurations.runtimeClasspath.get()
            .filter { it.name.endsWith(".jar") }
            .map { zipTree(it) }
    }) {
        exclude("META-INF/*.SF", "META-INF/*.DSA", "META-INF/*.RSA", "META-INF/MANIFEST.MF")
    }
}
