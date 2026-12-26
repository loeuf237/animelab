package com.animan.desktop

import com.googlecode.d2j.dex.Dex2jar
import com.googlecode.d2j.reader.MultiDexFileReader
import eu.kanade.tachiyomi.animesource.AnimeSource
import eu.kanade.tachiyomi.animesource.AnimeSourceFactory
import net.dongliu.apk.parser.ApkFile
import org.jsoup.Jsoup
import org.jsoup.parser.Parser
import java.io.File
import java.net.URLClassLoader
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.security.MessageDigest
import java.util.concurrent.ConcurrentHashMap

internal data class ApkMetadata(
    val pkg: String,
    val name: String,
    val version: String,
    val versionCode: Long,
    val apiLevel: Int,
    val classNames: List<String>,
    val isAnimeExtension: Boolean,
    val sha256: String,
    val apkFile: File,
)

internal data class LoadedDesktopExtension(
    val meta: ApkMetadata,
    val classLoader: URLClassLoader,
    val sources: List<AnimeSource>,
)

internal class DesktopApkLoader(private val cacheDir: File) {
    private val jarsDir = File(cacheDir, "dex_jars").apply { mkdirs() }
    private val loaded = ConcurrentHashMap<String, LoadedDesktopExtension>()
    private val loadLocks = ConcurrentHashMap<String, Any>()

    fun allLoaded(): List<LoadedDesktopExtension> = loaded.values.toList()

    fun get(pkg: String): LoadedDesktopExtension? = loaded[pkg]

    fun unload(pkg: String): Boolean {
        val removed = loaded.remove(pkg) ?: return false
        runCatching { removed.classLoader.close() }
        return true
    }

    fun unloadAll() {
        loaded.keys.toList().forEach(::unload)
    }

    fun inspect(apkFile: File): ApkMetadata {
        require(apkFile.isFile) { "APK file does not exist: ${apkFile.absolutePath}" }
        val bytes = apkFile.readBytes()
        val sha256 = sha256Hex(bytes)

        ApkFile(apkFile).use { apk ->
            val apkMeta = apk.apkMeta
            val pkg = apkMeta.packageName.orEmpty().trim()
            require(pkg.isNotEmpty()) { "Missing package name in AndroidManifest.xml" }
            val manifestXml = apk.manifestXml
            val doc = Jsoup.parse(manifestXml, "", Parser.xmlParser())

            val isExtFeature = doc.select("uses-feature").any { el ->
                val attr = el.attr("android:name").ifEmpty { el.attr("name") }
                attr == "tachiyomi.animeextension"
            }

            var classAttr = ""
            var extLib = 0
            var extName = ""
            for (meta in doc.select("meta-data")) {
                val mName = meta.attr("android:name").ifEmpty { meta.attr("name") }
                val mVal = meta.attr("android:value").ifEmpty { meta.attr("value") }
                when (mName) {
                    "tachiyomi.animeextension.class" -> classAttr = mVal
                    "aniyomix.extensionLib" -> extLib = mVal.toIntOrNull() ?: extLib
                    "aniyomix.name" -> extName = mVal
                }
            }

            val versionName = apkMeta.versionName.orEmpty()
            val resolvedApi = if (extLib != 0) {
                extLib
            } else {
                val prefix = versionName.substringBeforeLast('.', "")
                val numeric = prefix.toDoubleOrNull()
                if (numeric != null) {
                    if (numeric in 1.2..1.7) (numeric * 10 + 0.01).toInt() else numeric.toInt()
                } else {
                    16
                }
            }

            val classNames = classAttr.split(';')
                .map { it.trim() }
                .filter { it.isNotEmpty() }
                .map { if (it.startsWith('.')) pkg + it else it }

            return ApkMetadata(
                pkg = pkg,
                name = extName.ifBlank { apkMeta.label.orEmpty().ifBlank { pkg.substringAfterLast('.') } },
                version = versionName,
                versionCode = apkMeta.versionCode ?: 0L,
                apiLevel = resolvedApi,
                classNames = classNames,
                isAnimeExtension = isExtFeature || classNames.isNotEmpty(),
                sha256 = sha256,
                apkFile = apkFile,
            )
        }
    }

    fun load(apkFile: File): LoadedDesktopExtension {
        val meta = inspect(apkFile)
        require(meta.isAnimeExtension) { "APK is not an anime extension: ${meta.pkg}" }
        require(meta.apiLevel in 12..17) { "Unsupported extension API level: ${meta.apiLevel}" }
        require(meta.classNames.isNotEmpty()) { "Missing tachiyomi.animeextension.class metadata in ${meta.pkg}" }

        val lock = loadLocks.computeIfAbsent(meta.pkg) { Any() }
        synchronized(lock) {
            loaded[meta.pkg]?.takeIf { it.meta.sha256 == meta.sha256 }?.let { return it }
            loaded.remove(meta.pkg)?.let { old -> runCatching { old.classLoader.close() } }

            val jarFile = ensureConvertedJar(apkFile, meta.sha256)
            val classLoader = ChildFirstUrlClassLoader(arrayOf(jarFile.toURI().toURL()), javaClass.classLoader)
            val sources = try {
                meta.classNames.flatMap { className ->
                    val cls = Class.forName(className, true, classLoader)
                    val ctor = cls.getDeclaredConstructor().apply { isAccessible = true }
                    when (val instance = ctor.newInstance()) {
                        is AnimeSource -> listOf(instance)
                        is AnimeSourceFactory -> instance.createSources()
                        else -> throw IllegalArgumentException("Invalid source entry class: $className")
                    }
                }
            } catch (err: Throwable) {
                runCatching { classLoader.close() }
                throw err
            }

            require(sources.isNotEmpty() && sources.size <= 1000) { "Extension produced invalid source count" }
            require(sources.map { it.id }.distinct().size == sources.size) { "Duplicate source identifiers" }

            return LoadedDesktopExtension(meta, classLoader, sources).also {
                loaded[meta.pkg] = it
            }
        }
    }

    private fun ensureConvertedJar(apkFile: File, sha256: String): File {
        val target = File(jarsDir, "v6_$sha256.jar")
        if (target.isFile && target.length() > 128) return target

        val rawTmp = File(jarsDir, "v6_$sha256.${System.nanoTime()}.raw.jar")
        val tmp = File(jarsDir, "v6_$sha256.${System.nanoTime()}.tmp.jar")
        try {
            val apkBytes = apkFile.readBytes()
            val reader = MultiDexFileReader.open(apkBytes)
            Dex2jar.from(reader)
                .skipDebug(true)
                .optimizeSynchronized(true)
                .to(rawTmp.toPath())
            normalizeJarClassVersions(rawTmp, tmp)
            rawTmp.delete()
            Files.move(tmp.toPath(), target.toPath(), StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE)
        } catch (err: Throwable) {
            rawTmp.delete()
            // Fallback non-atomic move on filesystems where ATOMIC_MOVE isn't supported
            if (tmp.isFile && tmp.length() > 128 && !target.isFile) {
                runCatching { Files.move(tmp.toPath(), target.toPath(), StandardCopyOption.REPLACE_EXISTING) }
                    .onFailure {
                        tmp.delete()
                        throw err
                    }
            } else {
                tmp.delete()
                throw err
            }
        }
        return target
    }

    /**
     * dex2jar emits major version 52 (Java 8) without StackMapTable attributes and can
     * underestimate maxStack/maxLocals on Kotlin coroutine state machines.
     * Recomputing maxStack/maxLocals via ASM COMPUTE_MAXS and targeting major version 49
     * (Java 5 type-inference verifier) lets Java 17/21+ safely verify and execute every
     * extension without -Xverify:none and without HotSpot GC SIGABRT crashes.
     */
    private fun normalizeJarClassVersions(inputJar: File, outputJar: File) {
        java.util.zip.ZipFile(inputJar).use { zf ->
            java.util.zip.ZipOutputStream(outputJar.outputStream().buffered()).use { zos ->
                val entries = zf.entries()
                while (entries.hasMoreElements()) {
                    val entry = entries.nextElement()
                    val newEntry = java.util.zip.ZipEntry(entry.name)
                    zos.putNextEntry(newEntry)
                    if (!entry.isDirectory) {
                        var bytes = zf.getInputStream(entry).use { it.readBytes() }
                        if (entry.name.endsWith(".class") && bytes.size >= 8 &&
                            bytes[0] == 0xCA.toByte() && bytes[1] == 0xFE.toByte() &&
                            bytes[2] == 0xBA.toByte() && bytes[3] == 0xBE.toByte()
                        ) {
                            bytes = repairClassBytecode(bytes)
                        }
                        zos.write(bytes)
                    }
                    zos.closeEntry()
                }
            }
        }
    }

    private fun repairClassBytecode(classBytes: ByteArray): ByteArray {
        val hasIndy = usesInvokeDynamic(classBytes)
        val rewritten = try {
            val cr = org.objectweb.asm.ClassReader(classBytes)
            val cw = org.objectweb.asm.ClassWriter(org.objectweb.asm.ClassWriter.COMPUTE_MAXS)
            val cv = object : org.objectweb.asm.ClassVisitor(org.objectweb.asm.Opcodes.ASM9, cw) {
                override fun visit(
                    version: Int, access: Int, name: String?, signature: String?, superName: String?, interfaces: Array<out String>?,
                ) {
                    val targetVersion = if (!hasIndy && (version and 0xFFFF) > 49) org.objectweb.asm.Opcodes.V1_5 else version
                    super.visit(targetVersion, access, name, signature, superName, interfaces)
                }
            }
            cr.accept(cv, org.objectweb.asm.ClassReader.SKIP_FRAMES)
            cw.toByteArray()
        } catch (_: Throwable) {
            classBytes
        }
        return rewritten
    }

    private fun usesInvokeDynamic(classBytes: ByteArray): Boolean {
        return try {
            val cr = org.objectweb.asm.ClassReader(classBytes)
            var found = false
            cr.accept(object : org.objectweb.asm.ClassVisitor(org.objectweb.asm.Opcodes.ASM9) {
                override fun visitMethod(
                    access: Int, name: String?, descriptor: String?, signature: String?, exceptions: Array<out String>?,
                ): org.objectweb.asm.MethodVisitor {
                    return object : org.objectweb.asm.MethodVisitor(org.objectweb.asm.Opcodes.ASM9) {
                        override fun visitInvokeDynamicInsn(
                            name: String?, descriptor: String?, bsm: org.objectweb.asm.Handle?, vararg bsmArgs: Any?,
                        ) {
                            found = true
                        }
                    }
                }
            }, org.objectweb.asm.ClassReader.SKIP_DEBUG or org.objectweb.asm.ClassReader.SKIP_FRAMES)
            found
        } catch (_: Throwable) {
            false
        }
    }

    private fun sha256Hex(bytes: ByteArray): String {
        val digest = MessageDigest.getInstance("SHA-256").digest(bytes)
        return digest.joinToString("") { "%02x".format(it) }
    }

    private class ChildFirstUrlClassLoader(
        urls: Array<java.net.URL>,
        parent: ClassLoader,
    ) : URLClassLoader(urls, parent) {
        companion object {
            private val SHARED_PREFIXES = listOf(
                "java.",
                "javax.",
                "jdk.",
                "sun.",
                "android.",
                "androidx.",
                "kotlin.",
                "kotlinx.",
                "rx.",
                "okhttp3.",
                "okio.",
                "app.cash.quickjs.",
                "org.jsoup.",
                "org.json.",
                "org.mozilla.",
                "uy.kohesive.injekt.",
                "fi.iki.elonen.",
                "eu.kanade.tachiyomi.animesource.",
                "eu.kanade.tachiyomi.network.",
                "eu.kanade.tachiyomi.util.",
                "tachiyomi.core.",
                "mihon.core.",
            )
        }

        override fun loadClass(name: String, resolve: Boolean): Class<*> {
            if (SHARED_PREFIXES.any(name::startsWith)) {
                return super.loadClass(name, resolve)
            }
            synchronized(getClassLoadingLock(name)) {
                val loaded = findLoadedClass(name)
                if (loaded != null) return loaded
                val found = try {
                    findClass(name)
                } catch (_: ClassNotFoundException) {
                    super.loadClass(name, false)
                }
                if (resolve) resolveClass(found)
                return found
            }
        }
    }
}
