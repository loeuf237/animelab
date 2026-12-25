package com.animan.app

import android.content.ContentValues
import android.provider.DocumentsContract
import android.os.Environment
import android.provider.MediaStore
import android.util.Base64
import android.webkit.MimeTypeMap
import org.json.JSONObject
import java.io.File
import java.io.FileInputStream
import java.nio.ByteBuffer
import java.util.concurrent.ConcurrentHashMap

object NativeHooks {
    private var lastNotification = 0L
    private var lastStructureSignature = ""
    internal val exportLock = Any()
    private val taskStates = ConcurrentHashMap<String, String>()
    @JvmStatic fun ready() {
        EngineHost.ready = true
        EngineHost.main.post { DownloadService.finishIdle(EngineHost.context) }
    }

    @JvmStatic @Synchronized fun updateDownloads(snapshotJson: String, taskId: String, status: String): Boolean {
        if (taskId.isNotBlank()) {
            taskStates[taskId] = status.uppercase()
        }
        val snapshot = try {
            JSONObject(snapshotJson)
        } catch (_: Exception) {
            return true
        }
        val activeCount = snapshot.optInt("activeCount", 0).coerceAtLeast(0)
        val pausedCount = snapshot.optInt("pausedCount", 0).coerceAtLeast(0)
        val aggregateProgress = snapshot.optInt("aggregateProgress", 0).coerceIn(0, 100)
        val items = snapshot.optJSONArray("items")
        val sigBuilder = StringBuilder()
            .append(activeCount).append('|').append(pausedCount)
        var firstLabel = ""
        if (items != null) {
            for (i in 0 until items.length()) {
                val item = items.optJSONObject(i) ?: continue
                if (firstLabel.isEmpty()) firstLabel = item.optString("title", item.optString("fileName", ""))
                sigBuilder.append(';').append(item.optString("id")).append(':').append(item.optString("status"))
            }
        }
        val structureSignature = sigBuilder.toString()
        val structuralChange = structureSignature != lastStructureSignature
        EngineHost.activeCount = activeCount
        EngineHost.pausedCount = pausedCount
        EngineHost.progress = aggregateProgress
        EngineHost.label = firstLabel
        EngineHost.downloadSnapshotJson = snapshotJson

        val now = android.os.SystemClock.elapsedRealtime()
        if (!structuralChange && now - lastNotification < 850L) return true
        lastNotification = now
        lastStructureSignature = structureSignature
        return DownloadService.update(EngineHost.context)
    }

    @JvmStatic @Synchronized fun progress(count: Int, percent: Int, label: String, taskId: String, status: String): Boolean {
        taskStates[taskId] = status.uppercase()
        val changed = count != EngineHost.activeCount
        EngineHost.activeCount = count
        EngineHost.progress = percent.coerceIn(0, 100)
        EngineHost.label = label
        val now = android.os.SystemClock.elapsedRealtime()
        if (!changed && now - lastNotification < 1000) return true
        lastNotification = now
        return DownloadService.update(EngineHost.context)
    }

    @JvmStatic fun exportFile(path: String, taskId: String): String = synchronized(exportLock) {
        try {
            val root = File(EngineHost.context.filesDir, "downloads").canonicalFile
            exportCompletedFile(path, root, taskId, null).also { StorageAccess.exportResult(it, null) }
        } catch (failure: Exception) {
            StorageAccess.exportResult(null, failure.message ?: "Storage export failed")
            throw failure
        }
    }

    @JvmStatic fun exportUpdateApk(path: String): String = synchronized(exportLock) {
        val source = File(path).canonicalFile
        require(source.extension.lowercase() == "apk") { "Only verified APK files can be exported as app updates" }
        val root = File(EngineHost.context.filesDir, "engine-state/app-updates").canonicalFile
        val uri = exportCompletedFile(source.path, root, null, "application/vnd.android.package-archive")
        EngineHost.context.getSharedPreferences("animan_update_apk_exports", ContextMode)
            .edit()
            .putString(uri, source.name)
            .commit()
        uri
    }

    @JvmStatic fun deleteUpdateApk(uriString: String): Boolean = synchronized(exportLock) {
        if (uriString.isBlank()) return false
        val prefs = EngineHost.context.getSharedPreferences("animan_update_apk_exports", ContextMode)
        val trackedName = prefs.getString(uriString, null) ?: return false
        if (!trackedName.lowercase().endsWith(".apk")) return false
        val deleted = deleteExportedCopy(uriString)
        if (deleted || !exportedCopyExists(uriString)) {
            prefs.edit().remove(uriString).commit()
        }
        deleted
    }

    @JvmStatic fun exportedCopyExists(uriString: String): Boolean = try {
        if (uriString.isBlank()) false
        else EngineHost.context.contentResolver.openFileDescriptor(android.net.Uri.parse(uriString), "r")?.use {
            it.statSize != 0L
        } == true
    } catch (_: Exception) {
        false
    }

    @JvmStatic fun deleteExportedCopy(uriString: String): Boolean = try {
        if (uriString.isBlank()) {
            false
        } else {
            val uri = android.net.Uri.parse(uriString)
            if (uri.scheme != "content") {
                false
            } else {
                val context = EngineHost.context
                val resolver = context.contentResolver
                val deleted = if (DocumentsContract.isDocumentUri(context, uri)) {
                    DocumentsContract.deleteDocument(resolver, uri)
                } else {
                    resolver.delete(uri, null, null) > 0
                }
                if (deleted) {
                    val preferences = context.getSharedPreferences("animan_exports", ContextMode)
                    val editor = preferences.edit()
                    var changed = false
                    for ((k, v) in preferences.all) {
                        if (v as? String == uriString) {
                            editor.remove(k)
                            changed = true
                        }
                    }
                    if (changed) editor.commit()
                }
                deleted
            }
        }
    } catch (_: Exception) {
        false
    }

    @JvmStatic fun exportedCopySize(uriString: String): Long = try {
        if (uriString.isBlank()) {
            -1L
        } else {
            val uri = android.net.Uri.parse(uriString)
            if (uri.scheme != "content") {
                -1L
            } else {
                EngineHost.context.contentResolver.openFileDescriptor(uri, "r")?.use { pfd ->
                    val stat = pfd.statSize
                    if (stat >= 0L) stat else FileInputStream(pfd.fileDescriptor).channel.use { it.size() }
                } ?: -1L
            }
        }
    } catch (_: Exception) {
        -1L
    }

    @JvmStatic fun readExportedCopyBase64(uriString: String, offset: Long, length: Int): String = try {
        if (uriString.isBlank() || offset < 0L || length <= 0) {
            ""
        } else {
            val uri = android.net.Uri.parse(uriString)
            if (uri.scheme != "content") {
                ""
            } else {
                val toRead = length.coerceAtMost(512 * 1024)
                EngineHost.context.contentResolver.openFileDescriptor(uri, "r")?.use { pfd ->
                    FileInputStream(pfd.fileDescriptor).channel.use { ch ->
                        val buf = ByteBuffer.allocate(toRead)
                        var pos = offset
                        while (buf.hasRemaining()) {
                            val read = ch.read(buf, pos)
                            if (read <= 0) break
                            pos += read
                        }
                        val total = buf.position()
                        if (total <= 0) ""
                        else {
                            val bytes = ByteArray(total)
                            buf.flip()
                            buf.get(bytes)
                            Base64.encodeToString(bytes, Base64.NO_WRAP)
                        }
                    }
                } ?: ""
            }
        }
    } catch (_: Exception) {
        ""
    }

    private fun exportCompletedFile(path: String, root: File, taskId: String?, mimeOverride: String?): String {
        val context = EngineHost.context
        val source = File(path).canonicalFile
        require(source.isFile && source.path.startsWith(root.path + File.separator)) { "Invalid completed media path" }
        val tree = StorageAccess.treeUri()
        check(if (tree == null) Environment.getExternalStorageState() == Environment.MEDIA_MOUNTED else StorageAccess.authorized(tree)) {
            "Storage access unavailable; authorize a folder in Settings > Storage"
        }
        val preferences = context.getSharedPreferences("animan_exports", ContextMode)
        val sourceKey = source.path + ":" + source.length() + ":" + source.lastModified()
        // Retain the existing Downloads registry across app updates. Only a
        // user-selected directory needs a separate destination identity.
        val key = if (tree == null) sourceKey else tree.toString() + ":" + sourceKey
        val previous = preferences.getString(key, null)
        if (previous != null) {
            try { context.contentResolver.openFileDescriptor(android.net.Uri.parse(previous), "r")?.use {
                if (it.statSize == source.length()) return previous
            } }
            catch (_: Exception) { /* User removed the shared copy; export it again. */ }
        }
        val pendingKey = "pending:" + key
        preferences.getString(pendingKey, null)?.let { pending ->
            val pendingUri = android.net.Uri.parse(pending)
            var published = false
            try {
                if (tree == null) context.contentResolver.query(pendingUri, arrayOf(MediaStore.Downloads.IS_PENDING), null, null, null)?.use {
                    published = it.moveToFirst() && it.getInt(0) == 0
                }
                if (published) {
                    val complete = context.contentResolver.openFileDescriptor(pendingUri, "r")?.use {
                        it.statSize == source.length()
                    } == true
                    if (complete) {
                        check(preferences.edit().putString(key, pending).remove(pendingKey).commit())
                        return pending
                    }
                }
                val removed = if (tree == null) context.contentResolver.delete(pendingUri, null, null) > 0
                    else DocumentsContract.deleteDocument(context.contentResolver, pendingUri)
                // Never forget a pending URI when deletion failed. Otherwise a
                // retry can publish a second copy while the first is still there.
                check(removed) { "The previous incomplete export could not be removed; restore folder access and retry" }
            } catch (_: java.io.FileNotFoundException) {
                // The user/provider already removed our incomplete document.
            }
            check(preferences.edit().remove(pendingKey).commit())
        }
        val mime = mimeOverride ?: MimeTypeMap.getSingleton().getMimeTypeFromExtension(source.extension.lowercase()) ?: "application/octet-stream"
        val values = ContentValues().apply {
            put(MediaStore.Downloads.DISPLAY_NAME, source.name)
            put(MediaStore.Downloads.MIME_TYPE, mime)
            put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS + "/" + StorageAccess.MEDIA_DIRECTORY)
            put(MediaStore.Downloads.IS_PENDING, 1)
        }
        val resolver = context.contentResolver
        val uri = requireNotNull(if (tree == null) {
            try { resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values) }
            catch (failure: IllegalArgumentException) {
                if (source.extension.lowercase() !in setOf("srt", "vtt", "ass", "ssa", "ttml")) throw failure
                // Android 11's original MediaProvider forces subtitle MIME
                // types into Movies/Music, even through the Downloads table.
                // Keep their real extension and use its supported collection.
                values.put(MediaStore.MediaColumns.RELATIVE_PATH, Environment.DIRECTORY_MOVIES + "/" + StorageAccess.MEDIA_DIRECTORY)
                resolver.insert(MediaStore.Files.getContentUri("external"), values).also {
                    if (it != null) StorageAccess.subtitleDestination(Environment.DIRECTORY_MOVIES + "/" + StorageAccess.MEDIA_DIRECTORY)
                }
            }
        } else DocumentsContract.createDocument(resolver, StorageAccess.directory(tree), mime, source.name)) { "The storage provider refused to create the file" }
        try {
            check(preferences.edit().putString(pendingKey, uri.toString()).commit())
            requireNotNull(resolver.openOutputStream(uri)).use { output -> source.inputStream().use { input ->
                val buffer = ByteArray(256 * 1024)
                while (true) {
                    check(taskId == null || taskStates[taskId] !in listOf("PAUSED", "CANCELLED")) { "Export was paused or cancelled" }
                    val count = input.read(buffer)
                    if (count < 0) break
                    output.write(buffer, 0, count)
                }
            } }
            check(resolver.openFileDescriptor(uri, "r")?.use { it.statSize < 0 || it.statSize == source.length() } == true) { "The exported file size does not match the download" }
            if (tree == null) check(resolver.update(uri, ContentValues().apply { put(MediaStore.Downloads.IS_PENDING, 0) }, null, null) == 1) { "The file could not be published in Downloads" }
            check(preferences.edit().putString(key, uri.toString()).remove(pendingKey).commit())
            return uri.toString()
        } catch (failure: Exception) {
            var removed = false
            try {
                removed = if (tree == null) resolver.delete(uri, null, null) > 0
                else DocumentsContract.deleteDocument(resolver, uri)
            } catch (_: Exception) { /* Preserve the original failure and pending URI for cleanup. */ }
            if (removed) preferences.edit().remove(pendingKey).commit()
            throw failure
        }
    }
    private const val ContextMode = android.content.Context.MODE_PRIVATE
}
