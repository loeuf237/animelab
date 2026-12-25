package com.animan.app

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/**
 * Handles compact 1DM-style download notification actions (per-task pause,
 * resume, cancel, and global pause-all / resume-all) without requiring a
 * foreground service start from background contexts on Android 12+.
 */
class DownloadNotificationReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent?) {
        val action = intent?.action ?: return
        val taskId = intent.getStringExtra(EXTRA_TASK_ID).orEmpty()
        when (action) {
            ACTION_PAUSE_ALL -> EngineHost.command("pause_all")
            ACTION_RESUME_ALL -> EngineHost.command("resume_all")
            ACTION_PAUSE_TASK -> if (taskId.isNotBlank()) EngineHost.command("pause_task", taskId)
            ACTION_RESUME_TASK -> if (taskId.isNotBlank()) EngineHost.command("resume_task", taskId)
            ACTION_CANCEL_TASK -> if (taskId.isNotBlank()) EngineHost.command("cancel_task", taskId)
        }
    }

    companion object {
        const val ACTION_PAUSE_ALL = "com.animan.app.action.DOWNLOAD_PAUSE_ALL"
        const val ACTION_RESUME_ALL = "com.animan.app.action.DOWNLOAD_RESUME_ALL"
        const val ACTION_PAUSE_TASK = "com.animan.app.action.DOWNLOAD_PAUSE_TASK"
        const val ACTION_RESUME_TASK = "com.animan.app.action.DOWNLOAD_RESUME_TASK"
        const val ACTION_CANCEL_TASK = "com.animan.app.action.DOWNLOAD_CANCEL_TASK"
        const val EXTRA_TASK_ID = "task_id"
    }
}
