package com.animan.app

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.ParcelFileDescriptor
import android.provider.Settings
import androidx.core.content.FileProvider
import com.animan.extensions.IExtensionHttp
import com.animan.extensions.ExtensionHostClient
import com.chaquo.python.Python
import java.io.File
import java.util.concurrent.*

/** Python talks only to this small, kept facade; extension classes live in :extensions. */
object ExtensionBridge {
    private lateinit var context: Context
    private lateinit var client: ExtensionHostClient
    private val network = ThreadPoolExecutor(6, 12, 30, TimeUnit.SECONDS, ArrayBlockingQueue(64)).apply {
        allowCoreThreadTimeOut(true)
    }

    private val gateway = object : IExtensionHttp.Stub() {
        override fun request(payload: String): ParcelFileDescriptor {
            require(payload.length <= 3_000_000)
            return ExtensionResponsePipe.open(network) {
                val data = try {
                    check(Python.isStarted()) { "The HTTP owner is not ready" }
                    Python.getInstance().getModule("android_runtime").callAttr("extension_http", payload).toString()
                } catch (_: Exception) { "{\"error\":\"source_network_unavailable\"}" }
                data.toByteArray(Charsets.UTF_8)
            }
        }
    }

    @JvmStatic fun configureHost(
        activityProvider: () -> Activity?,
        apkUriProvider: (Context, File) -> Uri?,
    ) {
        ExtensionPackages.activityProvider = activityProvider
        ExtensionPackages.apkUriProvider = apkUriProvider
    }

    @JvmStatic fun openUnknownSourcesSettings(activity: Activity) {
        activity.startActivity(
            Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:${activity.packageName}")),
        )
    }

    @JvmStatic @Synchronized fun initialize(value: Context) {
        if (::context.isInitialized) return
        context = value.applicationContext
        client = ExtensionHostClient(context,gateway)
        try { ExtensionPackages.reconcile(context) } catch (_: Exception) { }
    }
    @Synchronized private fun ensureInitialized() {
        if (!::context.isInitialized) {
            initialize(EngineHost.context)
        }
    }

    @JvmStatic fun discover(): String {
        ensureInitialized()
        return client.discover()
    }
    @JvmStatic fun invoke(payload: String): String {
        ensureInitialized()
        return client.invoke(payload)
    }
    @JvmStatic fun cancel(id: String) {
        ensureInitialized()
        client.cancel(id)
    }
    @JvmStatic fun inspect(path: String): String = ExtensionPackages.inspect(appContext(), path).toString()
    @JvmStatic fun install(path: String, expectedPackage: String): String = ExtensionPackages.install(appContext(), path, expectedPackage).toString()
    @JvmStatic fun uninstall(pkg: String): String = ExtensionPackages.uninstall(appContext(), pkg).toString()
    @JvmStatic fun operations(): String = ExtensionPackages.operations(appContext()).toString()
    @JvmStatic fun cancelInstallation(id: String): String = ExtensionPackages.cancel(appContext(), id).toString()
    @JvmStatic fun confirmOperation(id: String): String = ExtensionPackages.openConfirmation(appContext(), id).toString()
    private fun appContext(): Context = if (::context.isInitialized) context else EngineHost.context

    @JvmStatic fun installAppUpdate(path: String): String =
        ExtensionPackages.installSelfUpdate(appContext(), path).toString()

    @JvmStatic fun appUpdateStatus(operationId: String): String =
        ExtensionPackages.operationStatus(appContext(), operationId).toString()

    @JvmStatic fun confirmAppUpdate(operationId: String, path: String): String =
        ExtensionPackages.confirmOrLaunchSelfUpdate(appContext(), operationId, path).toString()

    @JvmStatic fun inspectSelfUpdate(path: String): String =
        ExtensionPackages.inspect(appContext(), path, allowSelfUpdate = true).toString()

    @JvmStatic fun selfUpdateUri(path: String): String {
        val ctx = appContext()
        return FileProvider.getUriForFile(ctx, "${ctx.packageName}.fileprovider", File(path)).toString()
    }

    @JvmStatic fun resumePendingInstalls() {
        if (::context.isInitialized) {
            ExtensionPackages.resume(context)
        } else {
            try { ExtensionPackages.resume(EngineHost.context) } catch (_: Exception) { }
        }
    }
}
