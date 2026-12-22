package com.animan.app

import android.app.Activity
import android.content.Context
import android.net.Uri
import java.io.File

/**
 * Minimal stub for the `standard` distribution flavor (without Anikku/Animiru
 * APK extension runtime or package-installer permissions).
 */
object ExtensionBridge {
    @JvmStatic fun configureHost(
        activityProvider: () -> Activity?,
        apkUriProvider: (Context, File) -> Uri?,
    ) = Unit

    @JvmStatic fun initialize(value: Context) = Unit

    @JvmStatic fun resumePendingInstalls() = Unit

    @JvmStatic fun openUnknownSourcesSettings(activity: Activity) = Unit
}
