@file:Suppress("unused", "UNUSED_PARAMETER")

package android.app

import android.content.Context
import java.io.File

open class Application(dataDir: File = File(System.getProperty("java.io.tmpdir"), "animelab-jvm-runtime")) : Context(dataDir) {
    open fun onCreate() = Unit
}

open class Activity : Context() {
    open fun runOnUiThread(action: Runnable) {
        action.run()
    }
}
