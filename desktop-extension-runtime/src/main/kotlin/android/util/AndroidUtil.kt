@file:Suppress("unused", "UNUSED_PARAMETER")

package android.util

import java.util.Base64 as JvmBase64
import java.util.LinkedHashMap

object Log {
    const val VERBOSE = 2
    const val DEBUG = 3
    const val INFO = 4
    const val WARN = 5
    const val ERROR = 6
    const val ASSERT = 7

    @JvmStatic fun v(tag: String?, msg: String?): Int = 0
    @JvmStatic fun v(tag: String?, msg: String?, tr: Throwable?): Int = 0
    @JvmStatic fun d(tag: String?, msg: String?): Int = 0
    @JvmStatic fun d(tag: String?, msg: String?, tr: Throwable?): Int = 0
    @JvmStatic fun i(tag: String?, msg: String?): Int = 0
    @JvmStatic fun i(tag: String?, msg: String?, tr: Throwable?): Int = 0
    @JvmStatic fun w(tag: String?, msg: String?): Int = 0
    @JvmStatic fun w(tag: String?, msg: String?, tr: Throwable?): Int = 0
    @JvmStatic fun w(tag: String?, tr: Throwable?): Int = 0
    @JvmStatic fun e(tag: String?, msg: String?): Int = 0
    @JvmStatic fun e(tag: String?, msg: String?, tr: Throwable?): Int = 0
    @JvmStatic fun wtf(tag: String?, msg: String?): Int = 0
    @JvmStatic fun wtf(tag: String?, tr: Throwable?): Int = 0
    @JvmStatic fun wtf(tag: String?, msg: String?, tr: Throwable?): Int = 0
    @JvmStatic fun getStackTraceString(tr: Throwable?): String = tr?.stackTraceToString().orEmpty()
    @JvmStatic fun isLoggable(tag: String?, level: Int): Boolean = level >= WARN
    @JvmStatic fun println(priority: Int, tag: String?, msg: String?): Int = 0
}

object Base64 {
    const val DEFAULT = 0
    const val NO_PADDING = 1
    const val NO_WRAP = 2
    const val CRLF = 4
    const val URL_SAFE = 8
    const val NO_CLOSE = 16

    @JvmStatic
    fun decode(str: String, flags: Int): ByteArray = decode(str.toByteArray(Charsets.UTF_8), flags)

    @JvmStatic
    fun decode(input: ByteArray, flags: Int): ByteArray {
        val cleaned = String(input, Charsets.UTF_8).replace(Regex("\\s+"), "")
        val normalized = if ((flags and URL_SAFE) != 0) cleaned else cleaned.replace('-', '+').replace('_', '/')
        val padded = when (normalized.length % 4) {
            2 -> "$normalized=="
            3 -> "$normalized="
            else -> normalized
        }
        return if ((flags and URL_SAFE) != 0) {
            JvmBase64.getUrlDecoder().decode(padded)
        } else {
            JvmBase64.getDecoder().decode(padded)
        }
    }

    @JvmStatic
    fun decode(input: ByteArray, offset: Int, len: Int, flags: Int): ByteArray =
        decode(input.copyOfRange(offset, offset + len), flags)

    @JvmStatic
    fun encode(input: ByteArray, flags: Int): ByteArray = encodeToString(input, flags).toByteArray(Charsets.US_ASCII)

    @JvmStatic
    fun encode(input: ByteArray, offset: Int, len: Int, flags: Int): ByteArray =
        encode(input.copyOfRange(offset, offset + len), flags)

    @JvmStatic
    fun encodeToString(input: ByteArray, flags: Int): String {
        var encoder = if ((flags and URL_SAFE) != 0) JvmBase64.getUrlEncoder() else JvmBase64.getEncoder()
        if ((flags and NO_PADDING) != 0) {
            encoder = encoder.withoutPadding()
        }
        val raw = encoder.encodeToString(input)
        return if ((flags and NO_WRAP) != 0) raw else raw
    }

    @JvmStatic
    fun encodeToString(input: ByteArray, offset: Int, len: Int, flags: Int): String =
        encodeToString(input.copyOfRange(offset, offset + len), flags)
}

open class LruCache<K, V>(private val maxSize: Int) {
    private val map = object : LinkedHashMap<K, V>(16, 0.75f, true) {
        override fun removeEldestEntry(eldest: MutableMap.MutableEntry<K, V>?): Boolean = size > maxSize
    }

    @Synchronized fun get(key: K): V? = map[key]
    @Synchronized fun put(key: K, value: V): V? = map.put(key, value)
    @Synchronized fun remove(key: K): V? = map.remove(key)
    @Synchronized fun evictAll() = map.clear()
    @Synchronized fun size(): Int = map.size
    @Synchronized fun snapshot(): Map<K, V> = LinkedHashMap(map)
}

open class DisplayMetrics {
    @JvmField var density: Float = 2.0f
    @JvmField var densityDpi: Int = 320
    @JvmField var widthPixels: Int = 1080
    @JvmField var heightPixels: Int = 1920
    @JvmField var scaledDensity: Float = 2.0f
}
