@file:Suppress("unused", "UNUSED_PARAMETER")

package android.os

import java.io.Closeable
import java.io.FileDescriptor
import java.util.concurrent.Executors
import java.util.concurrent.ScheduledExecutorService
import java.util.concurrent.TimeUnit

open class Bundle {
    private val map = HashMap<String, Any?>()

    fun putString(key: String, value: String?) { map[key] = value }
    fun getString(key: String): String? = map[key] as? String
    fun getString(key: String, defaultValue: String): String = (map[key] as? String) ?: defaultValue
    fun putInt(key: String, value: Int) { map[key] = value }
    fun getInt(key: String, defaultValue: Int = 0): Int = (map[key] as? Int) ?: defaultValue
    fun putLong(key: String, value: Long) { map[key] = value }
    fun getLong(key: String, defaultValue: Long = 0L): Long = (map[key] as? Long) ?: defaultValue
    fun putBoolean(key: String, value: Boolean) { map[key] = value }
    fun getBoolean(key: String, defaultValue: Boolean = false): Boolean = (map[key] as? Boolean) ?: defaultValue
    fun containsKey(key: String): Boolean = map.containsKey(key)
    fun keySet(): Set<String> = map.keys
}

object Build {
    const val MANUFACTURER: String = "Google"
    const val MODEL: String = "Pixel 8"
    const val BRAND: String = "google"
    const val DEVICE: String = "shiba"
    const val PRODUCT: String = "shiba"
    const val FINGERPRINT: String = "google/shiba/shiba:15/AP3A.241005.015/12366759:user/release-keys"

    object VERSION {
        const val SDK_INT: Int = 35
        const val RELEASE: String = "15"
    }

    object VERSION_CODES {
        const val O: Int = 26
        const val P: Int = 28
        const val Q: Int = 29
        const val R: Int = 30
        const val S: Int = 31
        const val TIRAMISU: Int = 33
        const val UPSIDE_DOWN_CAKE: Int = 34
        const val VANILLA_ICE_CREAM: Int = 35
    }
}

class Looper private constructor() {
    companion object {
        private val main = Looper()
        @JvmStatic fun getMainLooper(): Looper = main
        @JvmStatic fun myLooper(): Looper = main
        @JvmStatic fun prepare() = Unit
        @JvmStatic fun loop() = Unit
    }

    fun quit() = Unit
    fun quitSafely() = Unit
}

open class Handler(val looper: Looper = Looper.getMainLooper()) {
    companion object {
        private val executor: ScheduledExecutorService = Executors.newScheduledThreadPool(4) { r ->
            Thread(r, "android-handler-compat").apply { isDaemon = true }
        }
    }

    constructor() : this(Looper.getMainLooper())

    open fun post(r: Runnable): Boolean {
        executor.execute(r)
        return true
    }

    open fun postDelayed(r: Runnable, delayMillis: Long): Boolean {
        executor.schedule(r, delayMillis.coerceAtLeast(0L), TimeUnit.MILLISECONDS)
        return true
    }

    open fun removeCallbacks(r: Runnable) = Unit
    open fun removeCallbacksAndMessages(token: Any?) = Unit
}

open class HandlerThread(name: String) : Thread(name) {
    private val looper = Looper.getMainLooper()
    fun getLooper(): Looper = looper
    fun quit(): Boolean = true
    fun quitSafely(): Boolean = true
}

object SystemClock {
    @JvmStatic fun elapsedRealtime(): Long = System.nanoTime() / 1_000_000L
    @JvmStatic fun uptimeMillis(): Long = System.nanoTime() / 1_000_000L
    @JvmStatic fun sleep(ms: Long) {
        if (ms > 0) runCatching { Thread.sleep(ms) }
    }
}

open class ParcelFileDescriptor : Closeable {
    val fileDescriptor: FileDescriptor = FileDescriptor()
    override fun close() = Unit
}
