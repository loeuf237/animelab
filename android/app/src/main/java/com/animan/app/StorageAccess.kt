package com.animan.app

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.os.PowerManager
import android.provider.DocumentsContract
import androidx.core.content.ContextCompat
import androidx.core.app.NotificationManagerCompat
import org.json.JSONArray
import org.json.JSONObject
import java.security.MessageDigest
import java.util.Locale

/** Storage grants belong to the document provider, not to filesystem paths. */
object StorageAccess {
    const val MEDIA_DIRECTORY = "AnimeLab"
    const val DEFAULT_DESTINATION = "Downloads/AnimeLab"
    private val VIDEO_EXTENSIONS = setOf("mp4", "mkv", "webm", "avi", "mov", "m4v")
    private val SUBTITLE_EXTENSIONS = setOf("vtt", "srt", "ass", "ssa")
    private val POSTER_NAMES = setOf(
        "poster.jpg", "poster.jpeg", "poster.png", "poster.webp",
        "cover.jpg", "cover.jpeg", "cover.png", "cover.webp",
        "folder.jpg", "folder.jpeg", "folder.png", "folder.webp",
    )
    private val preferences get() = EngineHost.context.getSharedPreferences("animan_storage", Context.MODE_PRIVATE)
    @Volatile var selectionPending = false
    @Volatile var actionHandler: ((String) -> Unit)? = null

    fun treeUri(): Uri? = preferences.getString("tree_uri", null)?.let(Uri::parse)
    fun isStorageChosen(): Boolean = treeUri() != null || preferences.getBoolean("storage_chosen", false)
    fun directory(uri: Uri): Uri = DocumentsContract.buildDocumentUriUsingTree(uri, DocumentsContract.getTreeDocumentId(uri))

    fun authorized(uri: Uri): Boolean = try {
        val resolver = EngineHost.context.contentResolver
        val grant = resolver.persistedUriPermissions.any { it.uri == uri && it.isWritePermission && it.isReadPermission }
        grant && resolver.query(directory(uri), arrayOf(DocumentsContract.Document.COLUMN_FLAGS), null, null, null)?.use {
            it.moveToFirst() && it.getInt(0) and DocumentsContract.Document.FLAG_DIR_SUPPORTS_CREATE != 0
        } == true
    } catch (_: Exception) { false }

    fun select(uri: Uri, flags: Int) = synchronized(NativeHooks.exportLock) {
        val resolver = EngineHost.context.contentResolver
        val access = flags and (Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION)
        require(access and Intent.FLAG_GRANT_WRITE_URI_PERMISSION != 0 && access and Intent.FLAG_GRANT_READ_URI_PERMISSION != 0) {
            "The selected folder did not grant read and write access"
        }
        val previous = treeUri()
        resolver.takePersistableUriPermission(uri, access)
        require(authorized(uri)) { "The selected folder is not writable; select another folder" }
        val name = resolver.query(directory(uri), arrayOf(DocumentsContract.Document.COLUMN_DISPLAY_NAME), null, null, null)?.use {
            if (it.moveToFirst()) it.getString(0) else null
        } ?: uri.lastPathSegment.orEmpty()
        check(preferences.edit().putString("tree_uri", uri.toString()).putString("tree_name", name)
            .putBoolean("storage_chosen", true).remove("permission_error").commit())
        if (previous != null && previous != uri) try { resolver.releasePersistableUriPermission(previous, access) } catch (_: Exception) { }
    }

    fun useDownloads() = synchronized(NativeHooks.exportLock) {
        val previous = treeUri()
        check(preferences.edit().remove("tree_uri").remove("tree_name").putBoolean("storage_chosen", true).remove("permission_error").commit())
        if (previous != null) try { EngineHost.context.contentResolver.releasePersistableUriPermission(previous,
            Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION) } catch (_: Exception) { }
    }

    fun error(message: String?) { preferences.edit().putString("permission_error", message).apply() }
    fun subtitleDestination(path: String) { preferences.edit().putString("subtitle_destination", path).apply() }
    fun exportResult(uri: String?, error: String?) {
        preferences.edit().putString("export_error", error).putString("last_export_uri", uri).apply()
    }

    @JvmStatic fun status(): String {
        val uri = treeUri()
        val allowed = if (uri == null) Environment.getExternalStorageState() == Environment.MEDIA_MOUNTED else authorized(uri)
        val context = EngineHost.context
        // The `standard` distribution flavor intentionally omits
        // REQUEST_INSTALL_PACKAGES and the Anikku/Animiru APK runtime.
        val apkInstallSupported = EngineHost.extensionRuntimeEnabled
        val installAppsGranted = if (apkInstallSupported) {
            try {
                context.packageManager.canRequestPackageInstalls()
            } catch (_: SecurityException) { false }
        } else {
            false
        }
        return JSONObject().put("android", true).put("apiLevel", Build.VERSION.SDK_INT)
            .put("mode", if (uri == null) "downloads" else "directory")
            .put("destination", if (uri == null) DEFAULT_DESTINATION else preferences.getString("tree_name", ""))
            .put("subtitleDestination", if (uri == null) preferences.getString("subtitle_destination", null) ?: JSONObject.NULL else JSONObject.NULL)
            .put("authorized", allowed).put("selectionPending", selectionPending)
            .put("storageChosen", uri != null || preferences.getBoolean("storage_chosen", false))
            .put("apkInstallSupported", apkInstallSupported)
            .put("installAppsGranted", installAppsGranted)
            .put("batteryUnrestricted", (context.getSystemService(Context.POWER_SERVICE) as PowerManager)
                .isIgnoringBatteryOptimizations(context.packageName))
            .put("notificationsGranted", NotificationManagerCompat.from(context).areNotificationsEnabled() &&
                (Build.VERSION.SDK_INT < 33 || ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED))
            .put("error", preferences.getString("permission_error", null) ?: JSONObject.NULL)
            .put("exportError", preferences.getString("export_error", null) ?: JSONObject.NULL).toString()
    }

    @JvmStatic @Synchronized fun request(action: String): String {
        require(action in listOf("choose_directory", "use_downloads", "notifications", "app_settings", "open_downloads", "install_apps", "battery")) { "Unknown permission action" }
        if (action == "use_downloads") useDownloads()
        else if (action == "install_apps" && !EngineHost.extensionRuntimeEnabled) return status()
        else {
            val handler = actionHandler ?: throw IllegalStateException("Open AnimeLab before changing permissions")
            if (action == "choose_directory") {
                check(!selectionPending) { "A folder selection is already open" }
                selectionPending = true
            }
            EngineHost.main.post { handler(action) }
        }
        return status()
    }

    fun resolveTreeLabel(uri: Uri): String {
        val resolver = EngineHost.context.contentResolver
        val fromQuery = try {
            resolver.query(
                directory(uri),
                arrayOf(DocumentsContract.Document.COLUMN_DISPLAY_NAME),
                null,
                null,
                null,
            )?.use { cursor ->
                if (cursor.moveToFirst()) cursor.getString(0)?.trim() else null
            }
        } catch (_: Exception) {
            null
        }
        if (!fromQuery.isNullOrBlank()) return fromQuery
        val docId = try {
            DocumentsContract.getTreeDocumentId(uri)
        } catch (_: Exception) {
            uri.lastPathSegment.orEmpty()
        }
        val cleaned = docId.substringAfter(':', docId).trim('/')
        return cleaned.substringAfterLast('/').ifBlank { cleaned.ifBlank { "Local" } }
    }

    fun takeReadOnlyTreePermission(uri: Uri, flags: Int): String {
        val resolver = EngineHost.context.contentResolver
        val readFlag = flags and Intent.FLAG_GRANT_READ_URI_PERMISSION
        val effectiveFlag = if (readFlag != 0) readFlag else Intent.FLAG_GRANT_READ_URI_PERMISSION
        try {
            resolver.takePersistableUriPermission(uri, effectiveFlag)
        } catch (_: SecurityException) {
            // Some document providers grant read without explicit persistable flag; continue if queryable.
        }
        return resolveTreeLabel(uri)
    }

    @JvmStatic fun releaseSafWatchFolder(treeUriStr: String) {
        if (treeUriStr.isBlank()) return
        try {
            val uri = Uri.parse(treeUriStr)
            if (uri == treeUri()) return
            EngineHost.context.contentResolver.releasePersistableUriPermission(
                uri,
                Intent.FLAG_GRANT_READ_URI_PERMISSION,
            )
        } catch (_: Exception) {
        }
    }

    @JvmStatic fun safTreeFingerprint(treeUriStr: String): String {
        if (treeUriStr.isBlank()) return ""
        return try {
            val uri = Uri.parse(treeUriStr)
            if (uri.scheme != "content") return ""
            val resolver = EngineHost.context.contentResolver
            val rootDocId = DocumentsContract.getTreeDocumentId(uri)
            val digest = MessageDigest.getInstance("SHA-256")
            val projection = arrayOf(
                DocumentsContract.Document.COLUMN_DOCUMENT_ID,
                DocumentsContract.Document.COLUMN_DISPLAY_NAME,
                DocumentsContract.Document.COLUMN_MIME_TYPE,
                DocumentsContract.Document.COLUMN_LAST_MODIFIED,
                DocumentsContract.Document.COLUMN_SIZE,
            )

            fun walkFinger(parentDocId: String, depth: Int) {
                val childrenUri = DocumentsContract.buildChildDocumentsUriUsingTree(uri, parentDocId)
                val childDirs = mutableListOf<String>()
                val lines = mutableListOf<String>()
                resolver.query(childrenUri, projection, null, null, null)?.use { c ->
                    val idIdx = c.getColumnIndex(DocumentsContract.Document.COLUMN_DOCUMENT_ID)
                    val nameIdx = c.getColumnIndex(DocumentsContract.Document.COLUMN_DISPLAY_NAME)
                    val mimeIdx = c.getColumnIndex(DocumentsContract.Document.COLUMN_MIME_TYPE)
                    val modIdx = c.getColumnIndex(DocumentsContract.Document.COLUMN_LAST_MODIFIED)
                    val sizeIdx = c.getColumnIndex(DocumentsContract.Document.COLUMN_SIZE)
                    while (c.moveToNext()) {
                        val docId = if (idIdx >= 0) c.getString(idIdx).orEmpty() else continue
                        val name = if (nameIdx >= 0) c.getString(nameIdx).orEmpty() else ""
                        if (name.startsWith(".")) continue
                        val mime = if (mimeIdx >= 0) c.getString(mimeIdx).orEmpty() else ""
                        val mod = if (modIdx >= 0) c.getLong(modIdx) else 0L
                        val size = if (sizeIdx >= 0) c.getLong(sizeIdx) else 0L
                        lines += "$depth|$name|$mime|$mod|$size"
                        if (mime == DocumentsContract.Document.MIME_TYPE_DIR && depth < 2) {
                            childDirs += docId
                        }
                    }
                }
                lines.sort()
                for (line in lines) {
                    digest.update(line.toByteArray(Charsets.UTF_8))
                    digest.update('\n'.code.toByte())
                }
                childDirs.sort()
                for (subId in childDirs) {
                    walkFinger(subId, depth + 1)
                }
            }

            walkFinger(rootDocId, 0)
            digest.digest().joinToString("") { "%02x".format(it) }
        } catch (_: Exception) {
            "unavailable"
        }
    }

    @JvmStatic fun scanSafTree(treeUriStr: String, maxDepth: Int = 4, maxFiles: Int = 10000): String {
        if (treeUriStr.isBlank()) {
            return JSONObject().put("ok", false).put("error", "Empty SAF URI").toString()
        }
        return try {
            val treeUri = Uri.parse(treeUriStr)
            if (treeUri.scheme != "content") {
                return JSONObject().put("ok", false).put("error", "Invalid SAF URI").toString()
            }
            val resolver = EngineHost.context.contentResolver
            val rootDocId = DocumentsContract.getTreeDocumentId(treeUri)
            val rootLabel = resolveTreeLabel(treeUri)
            val projection = arrayOf(
                DocumentsContract.Document.COLUMN_DOCUMENT_ID,
                DocumentsContract.Document.COLUMN_DISPLAY_NAME,
                DocumentsContract.Document.COLUMN_MIME_TYPE,
                DocumentsContract.Document.COLUMN_SIZE,
                DocumentsContract.Document.COLUMN_LAST_MODIFIED,
            )
            val filesArray = JSONArray()
            var fileCount = 0

            data class DirChild(
                val docId: String,
                val name: String,
                val mime: String,
                val size: Long,
                val lastModified: Long,
            )

            fun walk(parentDocId: String, relSegments: List<String>, depth: Int) {
                if (fileCount >= maxFiles) return
                val childrenUri = DocumentsContract.buildChildDocumentsUriUsingTree(treeUri, parentDocId)
                val entries = mutableListOf<DirChild>()
                resolver.query(childrenUri, projection, null, null, null)?.use { c ->
                    val idIdx = c.getColumnIndex(DocumentsContract.Document.COLUMN_DOCUMENT_ID)
                    val nameIdx = c.getColumnIndex(DocumentsContract.Document.COLUMN_DISPLAY_NAME)
                    val mimeIdx = c.getColumnIndex(DocumentsContract.Document.COLUMN_MIME_TYPE)
                    val sizeIdx = c.getColumnIndex(DocumentsContract.Document.COLUMN_SIZE)
                    val modIdx = c.getColumnIndex(DocumentsContract.Document.COLUMN_LAST_MODIFIED)
                    while (c.moveToNext()) {
                        val docId = if (idIdx >= 0) c.getString(idIdx).orEmpty() else continue
                        val name = if (nameIdx >= 0) c.getString(nameIdx).orEmpty() else ""
                        if (name.isBlank() || name.startsWith(".")) continue
                        val mime = if (mimeIdx >= 0) c.getString(mimeIdx).orEmpty() else ""
                        val size = if (sizeIdx >= 0) c.getLong(sizeIdx) else 0L
                        val mod = if (modIdx >= 0) c.getLong(modIdx) else 0L
                        entries += DirChild(docId, name, mime, size, mod)
                    }
                }
                entries.sortBy { it.name.lowercase(Locale.US) }

                val subFiles = entries.filter { it.mime != DocumentsContract.Document.MIME_TYPE_DIR }
                val posterEntry = subFiles.firstOrNull { it.name.lowercase(Locale.US) in POSTER_NAMES && it.size > 0L }
                val posterUriStr = posterEntry?.let {
                    DocumentsContract.buildDocumentUriUsingTree(treeUri, it.docId).toString()
                }.orEmpty()
                val subtitleEntries = subFiles.filter { entry ->
                    val ext = entry.name.substringAfterLast('.', "").lowercase(Locale.US)
                    ext in SUBTITLE_EXTENSIONS && entry.size > 0L
                }

                for (entry in subFiles) {
                    if (fileCount >= maxFiles) break
                    val ext = entry.name.substringAfterLast('.', "").lowercase(Locale.US)
                    if (ext !in VIDEO_EXTENSIONS) continue
                    if (entry.size <= 0L) continue
                    val docUri = DocumentsContract.buildDocumentUriUsingTree(treeUri, entry.docId).toString()
                    val stem = entry.name.substringBeforeLast('.')
                    val matchedSubs = JSONArray()
                    for (sub in subtitleEntries) {
                        if (sub.name.startsWith("$stem.", ignoreCase = true)) {
                            matchedSubs.put(
                                JSONObject()
                                    .put("uri", DocumentsContract.buildDocumentUriUsingTree(treeUri, sub.docId).toString())
                                    .put("name", sub.name),
                            )
                        }
                    }
                    val relPath = (relSegments + entry.name).joinToString("/")
                    filesArray.put(
                        JSONObject()
                            .put("uri", docUri)
                            .put("name", entry.name)
                            .put("relativePath", relPath)
                            .put("size", entry.size)
                            .put("lastModified", entry.lastModified)
                            .put("sidecars", matchedSubs)
                            .put("posterUri", posterUriStr),
                    )
                    fileCount += 1
                }

                if (depth < maxDepth) {
                    for (entry in entries) {
                        if (fileCount >= maxFiles) break
                        if (entry.mime == DocumentsContract.Document.MIME_TYPE_DIR) {
                            walk(entry.docId, relSegments + entry.name, depth + 1)
                        }
                    }
                }
            }

            walk(rootDocId, emptyList(), 0)
            JSONObject()
                .put("ok", true)
                .put("label", rootLabel)
                .put("files", filesArray)
                .toString()
        } catch (exc: Exception) {
            JSONObject()
                .put("ok", false)
                .put("error", exc.message ?: "Unable to read SAF folder")
                .toString()
        }
    }
}
