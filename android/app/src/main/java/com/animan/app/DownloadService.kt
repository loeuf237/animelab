package com.animan.app

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.IBinder
import android.os.PowerManager
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import org.json.JSONArray
import org.json.JSONObject
import java.util.Locale
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.atomic.AtomicInteger

class DownloadService : Service() {
    private var wakeLock: PowerManager.WakeLock? = null

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        instance = this
        ensureChannel(this)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        // startForegroundService must always post a foreground notification immediately.
        val summary = buildSummaryNotification(this, parseSnapshot())
        startForeground(SUMMARY_NOTIFICATION_ID, summary, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
        acquireWakeLock()

        when (intent?.action) {
            "pause", DownloadNotificationReceiver.ACTION_PAUSE_ALL -> EngineHost.command("pause_all")
            "resume", DownloadNotificationReceiver.ACTION_RESUME_ALL -> EngineHost.command("resume_all")
        }

        syncFromSnapshot()
        return START_NOT_STICKY
    }

    private fun acquireWakeLock() {
        if (wakeLock == null) {
            wakeLock = (getSystemService(POWER_SERVICE) as PowerManager)
                .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "Animan:downloads")
                .apply {
                    setReferenceCounted(false)
                    acquire(6 * 60 * 60 * 1000L)
                }
        }
    }

    private fun releaseWakeLock() {
        wakeLock?.let { if (it.isHeld) it.release() }
        wakeLock = null
    }

    private fun syncFromSnapshot() {
        val snapshot = parseSnapshot()
        if (EngineHost.ready && snapshot.activeCount == 0) {
            if (snapshot.pausedCount > 0) {
                renderNotifications(this, snapshot, postSummary = true)
                stopForeground(STOP_FOREGROUND_DETACH)
            } else {
                clearAllNotifications(this)
                stopForeground(STOP_FOREGROUND_REMOVE)
            }
            releaseWakeLock()
            stopSelf()
            return
        }

        val summary = buildSummaryNotification(this, snapshot)
        startForeground(SUMMARY_NOTIFICATION_ID, summary, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
        acquireWakeLock()
        renderNotifications(this, snapshot, postSummary = false)
    }

    override fun onTimeout(startId: Int, fgsType: Int) {
        EngineHost.command("pause_all")
        stopForeground(STOP_FOREGROUND_DETACH)
        releaseWakeLock()
        stopSelf()
    }

    override fun onDestroy() {
        if (instance === this) instance = null
        releaseWakeLock()
        super.onDestroy()
    }

    private data class DownloadItem(
        val id: String,
        val title: String,
        val status: String,
        val progress: Int,
        val speedBytes: Long,
        val etaSeconds: Long,
    )

    private data class Snapshot(
        val activeCount: Int,
        val pausedCount: Int,
        val aggregateProgress: Int,
        val aggregateSpeedBytes: Long,
        val aggregateEtaSeconds: Long,
        val hiddenCount: Int,
        val items: List<DownloadItem>,
    )

    companion object {
        private const val CHANNEL = "animan-downloads"
        private const val GROUP_KEY = "com.animan.app.DOWNLOADS"
        private const val SUMMARY_NOTIFICATION_ID = 1001
        private val nextChildId = AtomicInteger(2000)
        private val taskNotificationIds = ConcurrentHashMap<String, Int>()
        @Volatile private var instance: DownloadService? = null

        private fun ensureChannel(context: Context): NotificationManager {
            val manager = context.getSystemService(NotificationManager::class.java)
            val channel = NotificationChannel(
                CHANNEL,
                context.getString(R.string.download_channel),
                NotificationManager.IMPORTANCE_LOW,
            ).apply {
                setShowBadge(false)
                enableLights(false)
                enableVibration(false)
                setSound(null, null)
            }
            manager.createNotificationChannel(channel)
            return manager
        }

        private fun parseSnapshot(): Snapshot {
            val raw = EngineHost.downloadSnapshotJson
            if (raw.isNotBlank()) {
                try {
                    val obj = JSONObject(raw)
                    val arr: JSONArray? = obj.optJSONArray("items")
                    val list = ArrayList<DownloadItem>(arr?.length() ?: 0)
                    if (arr != null) {
                        for (i in 0 until arr.length()) {
                            val item = arr.optJSONObject(i) ?: continue
                            val id = item.optString("id", "").trim()
                            if (id.isEmpty()) continue
                            list.add(
                                DownloadItem(
                                    id = id,
                                    title = item.optString("title", item.optString("fileName", id)),
                                    status = item.optString("status", "DOWNLOADING").uppercase(Locale.US),
                                    progress = item.optInt("progress", 0).coerceIn(0, 100),
                                    speedBytes = item.optLong("speedBytes", 0L).coerceAtLeast(0L),
                                    etaSeconds = item.optLong("etaSeconds", -1L),
                                )
                            )
                        }
                    }
                    return Snapshot(
                        activeCount = obj.optInt("activeCount", EngineHost.activeCount).coerceAtLeast(0),
                        pausedCount = obj.optInt("pausedCount", EngineHost.pausedCount).coerceAtLeast(0),
                        aggregateProgress = obj.optInt("aggregateProgress", EngineHost.progress).coerceIn(0, 100),
                        aggregateSpeedBytes = obj.optLong("aggregateSpeedBytes", 0L).coerceAtLeast(0L),
                        aggregateEtaSeconds = obj.optLong("aggregateEtaSeconds", -1L),
                        hiddenCount = obj.optInt("hiddenCount", 0).coerceAtLeast(0),
                        items = list,
                    )
                } catch (_: Exception) {
                    // Fallback to scalar fields below.
                }
            }
            return Snapshot(
                activeCount = EngineHost.activeCount,
                pausedCount = EngineHost.pausedCount,
                aggregateProgress = EngineHost.progress,
                aggregateSpeedBytes = 0L,
                aggregateEtaSeconds = -1L,
                hiddenCount = 0,
                items = emptyList(),
            )
        }

        private fun openAppIntent(context: Context): PendingIntent {
            val intent = Intent(context, MainActivity::class.java).apply {
                flags = Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP
            }
            return PendingIntent.getActivity(
                context,
                0,
                intent,
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
            )
        }

        private fun actionIntent(context: Context, action: String, requestCode: Int, taskId: String? = null): PendingIntent {
            val intent = Intent(context, DownloadNotificationReceiver::class.java).setAction(action)
            if (!taskId.isNullOrBlank()) {
                intent.putExtra(DownloadNotificationReceiver.EXTRA_TASK_ID, taskId)
            }
            return PendingIntent.getBroadcast(
                context,
                requestCode,
                intent,
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
            )
        }

        private fun notificationIdForTask(taskId: String): Int =
            taskNotificationIds.computeIfAbsent(taskId) {
                val id = nextChildId.getAndIncrement()
                if (id > 90000) nextChildId.set(2000)
                id
            }

        private fun formatEta(seconds: Long): String {
            if (seconds <= 0L) return ""
            val h = seconds / 3600L
            val m = (seconds % 3600L) / 60L
            val s = seconds % 60L
            return when {
                h > 0L -> String.format(Locale.US, "%dh %02dm", h, m)
                m > 0L -> String.format(Locale.US, "%dm %02ds", m, s)
                else -> String.format(Locale.US, "%ds", s)
            }
        }

        private fun formatSpeed(context: Context, bytesPerSec: Long): String {
            if (bytesPerSec <= 0L) return ""
            val kb = bytesPerSec / 1024.0
            val mb = kb / 1024.0
            return when {
                mb >= 1.0 -> String.format(Locale.getDefault(), "%.1f %s", mb, context.getString(R.string.unit_mb_s))
                kb >= 1.0 -> String.format(Locale.getDefault(), "%.0f %s", kb, context.getString(R.string.unit_kb_s))
                else -> String.format(Locale.getDefault(), "%d %s", bytesPerSec, context.getString(R.string.unit_b_s))
            }
        }

        private fun buildItemMetricsLine(context: Context, item: DownloadItem): String {
            return when (item.status) {
                "PAUSED" -> "${context.getString(R.string.download_paused)} • ${item.progress}%"
                "PENDING" -> context.getString(R.string.download_queued)
                "RETRYING" -> context.getString(R.string.download_retrying)
                "MUXING", "EXPORTING" -> "${context.getString(R.string.download_finalizing)} • ${item.progress}%"
                else -> {
                    val parts = ArrayList<String>(3)
                    parts.add("${item.progress}%")
                    val eta = formatEta(item.etaSeconds)
                    if (eta.isNotEmpty()) parts.add(eta)
                    val speed = formatSpeed(context, item.speedBytes)
                    if (speed.isNotEmpty()) parts.add(speed)
                    parts.joinToString(" • ")
                }
            }
        }

        private fun buildSummaryNotification(context: Context, snapshot: Snapshot): Notification {
            val isActive = snapshot.activeCount > 0
            val isPausedOnly = !isActive && snapshot.pausedCount > 0
            val title = when {
                isActive -> context.getString(R.string.active_downloads, snapshot.activeCount)
                isPausedOnly -> context.getString(R.string.paused_downloads, snapshot.pausedCount)
                else -> context.getString(R.string.app_name)
            }
            val contentText = when {
                isActive -> {
                    val parts = ArrayList<String>(4)
                    parts.add("${snapshot.aggregateProgress}%")
                    val eta = formatEta(snapshot.aggregateEtaSeconds)
                    if (eta.isNotEmpty()) parts.add(eta)
                    val speed = formatSpeed(context, snapshot.aggregateSpeedBytes)
                    if (speed.isNotEmpty()) parts.add(speed)
                    if (snapshot.hiddenCount > 0) parts.add("+${snapshot.hiddenCount}")
                    parts.joinToString(" • ")
                }
                isPausedOnly -> "${context.getString(R.string.download_paused)} • ${snapshot.aggregateProgress}%"
                else -> context.getString(R.string.starting_engine)
            }

            val builder = NotificationCompat.Builder(context, CHANNEL)
                .setSmallIcon(
                    if (isPausedOnly) android.R.drawable.ic_media_pause
                    else android.R.drawable.stat_sys_download
                )
                .setContentTitle(title)
                .setContentText(contentText)
                .setContentIntent(openAppIntent(context))
                .setOngoing(isActive)
                .setOnlyAlertOnce(true)
                .setSilent(true)
                .setGroup(GROUP_KEY)
                .setGroupSummary(true)
                .setGroupAlertBehavior(NotificationCompat.GROUP_ALERT_SUMMARY)
                .setCategory(NotificationCompat.CATEGORY_PROGRESS)
                .setPriority(NotificationCompat.PRIORITY_LOW)

            if (isActive || isPausedOnly) {
                builder.setSubText("${snapshot.aggregateProgress}%")
                builder.setProgress(100, snapshot.aggregateProgress, !EngineHost.ready)
            } else {
                builder.setProgress(100, 0, true)
            }

            if (snapshot.items.isNotEmpty()) {
                val inbox = NotificationCompat.InboxStyle().setBigContentTitle(title)
                for (item in snapshot.items) {
                    val metrics = buildItemMetricsLine(context, item)
                    inbox.addLine("${item.title} — $metrics")
                }
                if (snapshot.hiddenCount > 0) {
                    inbox.setSummaryText("+${snapshot.hiddenCount} ${context.getString(R.string.download_more_items)}")
                }
                builder.setStyle(inbox)
            }

            if (isActive) {
                builder.addAction(
                    android.R.drawable.ic_media_pause,
                    context.getString(R.string.pause_all_downloads),
                    actionIntent(context, DownloadNotificationReceiver.ACTION_PAUSE_ALL, 101),
                )
            }
            if (snapshot.pausedCount > 0) {
                builder.addAction(
                    android.R.drawable.ic_media_play,
                    context.getString(R.string.resume_all_downloads),
                    actionIntent(context, DownloadNotificationReceiver.ACTION_RESUME_ALL, 102),
                )
            }
            return builder.build()
        }

        private fun buildChildNotification(context: Context, item: DownloadItem, index: Int): Notification {
            val isPaused = item.status == "PAUSED"
            val isIndeterminate = item.status in setOf("PENDING", "RETRYING") ||
                (item.status in setOf("MUXING", "EXPORTING") && item.progress == 0)
            val metrics = buildItemMetricsLine(context, item)
            val notifId = notificationIdForTask(item.id)

            val builder = NotificationCompat.Builder(context, CHANNEL)
                .setSmallIcon(
                    if (isPaused) android.R.drawable.ic_media_pause
                    else android.R.drawable.stat_sys_download
                )
                .setContentTitle(item.title)
                .setContentText(metrics)
                .setContentIntent(openAppIntent(context))
                .setOngoing(!isPaused)
                .setOnlyAlertOnce(true)
                .setSilent(true)
                .setGroup(GROUP_KEY)
                .setGroupAlertBehavior(NotificationCompat.GROUP_ALERT_SUMMARY)
                .setSortKey(String.format(Locale.US, "%02d_%s", index, item.id))
                .setCategory(NotificationCompat.CATEGORY_PROGRESS)
                .setPriority(NotificationCompat.PRIORITY_LOW)
                .setProgress(100, item.progress, isIndeterminate)

            if (!isIndeterminate) {
                builder.setSubText("${item.progress}%")
            }

            if (isPaused) {
                builder.addAction(
                    android.R.drawable.ic_media_play,
                    context.getString(R.string.resume_download),
                    actionIntent(context, DownloadNotificationReceiver.ACTION_RESUME_TASK, notifId * 4 + 1, item.id),
                )
            } else {
                builder.addAction(
                    android.R.drawable.ic_media_pause,
                    context.getString(R.string.pause_download),
                    actionIntent(context, DownloadNotificationReceiver.ACTION_PAUSE_TASK, notifId * 4 + 1, item.id),
                )
            }
            builder.addAction(
                android.R.drawable.ic_menu_close_clear_cancel,
                context.getString(R.string.cancel_download),
                actionIntent(context, DownloadNotificationReceiver.ACTION_CANCEL_TASK, notifId * 4 + 2, item.id),
            )
            return builder.build()
        }

        private fun renderNotifications(context: Context, snapshot: Snapshot, postSummary: Boolean) {
            val manager = ensureChannel(context)
            val activeIds = HashSet<String>(snapshot.items.size)
            snapshot.items.forEachIndexed { index, item ->
                activeIds.add(item.id)
                val notifId = notificationIdForTask(item.id)
                manager.notify(notifId, buildChildNotification(context, item, index))
            }
            // Cancel notifications for tasks that completed, failed, or were cancelled.
            val stale = taskNotificationIds.entries.filter { it.key !in activeIds }
            for ((taskId, notifId) in stale) {
                manager.cancel(notifId)
                taskNotificationIds.remove(taskId)
            }
            if (postSummary && (snapshot.activeCount > 0 || snapshot.pausedCount > 0)) {
                manager.notify(SUMMARY_NOTIFICATION_ID, buildSummaryNotification(context, snapshot))
            }
        }

        private fun clearAllNotifications(context: Context) {
            val manager = context.getSystemService(NotificationManager::class.java)
            for ((_, notifId) in taskNotificationIds) {
                manager.cancel(notifId)
            }
            taskNotificationIds.clear()
            manager.cancel(SUMMARY_NOTIFICATION_ID)
        }

        fun update(context: Context): Boolean {
            val snapshot = parseSnapshot()
            if (EngineHost.ready && snapshot.activeCount == 0) {
                EngineHost.main.post {
                    val service = instance
                    if (service != null) {
                        service.syncFromSnapshot()
                    } else if (snapshot.pausedCount > 0) {
                        renderNotifications(context, snapshot, postSummary = true)
                    } else {
                        clearAllNotifications(context)
                    }
                }
                return true
            }
            instance?.let { service ->
                EngineHost.main.post { service.syncFromSnapshot() }
                return true
            }
            return try {
                ContextCompat.startForegroundService(context, Intent(context, DownloadService::class.java))
                true
            } catch (failure: RuntimeException) {
                android.util.Log.w("AnimanService", "Android denied background transfer; queue will be paused", failure)
                false
            }
        }

        fun finishIdle(context: Context) {
            if (EngineHost.activeCount == 0) {
                val snapshot = parseSnapshot()
                if (snapshot.pausedCount == 0) {
                    clearAllNotifications(context)
                }
                context.stopService(Intent(context, DownloadService::class.java))
            }
        }
    }
}
