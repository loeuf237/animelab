@file:Suppress("unused", "UNUSED_PARAMETER")

package android.content

import android.content.pm.PackageInfo
import android.content.res.Resources
import android.net.Uri
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.concurrent.ConcurrentHashMap

open class Context(private val dataDir: File = File(System.getProperty("java.io.tmpdir"), "animelab-jvm-runtime")) {
    companion object {
        const val MODE_PRIVATE: Int = 0
    }

    private val prefsCache = ConcurrentHashMap<String, FileBackedSharedPreferences>()

    open val applicationContext: Context
        get() = this

    open val cacheDir: File
        get() = File(dataDir, "cache").apply { mkdirs() }

    open val filesDir: File
        get() = File(dataDir, "files").apply { mkdirs() }

    open val externalCacheDir: File?
        get() = cacheDir

    open val packageName: String
        get() = "com.animan.desktop"

    open val resources: Resources
        get() = Resources()

    open val contentResolver: ContentResolver
        get() = ContentResolver()

    open fun getSharedPreferences(name: String, mode: Int): SharedPreferences {
        val safeName = name.replace(Regex("[^A-Za-z0-9._-]"), "_")
        return prefsCache.computeIfAbsent(safeName) {
            val prefsDir = File(dataDir, "prefs").apply { mkdirs() }
            FileBackedSharedPreferences(File(prefsDir, "$safeName.json"))
        }
    }

    open fun getString(resId: Int): String = ""
    open fun getString(resId: Int, vararg formatArgs: Any?): String = ""
    open fun startActivity(intent: Intent) = Unit
}

interface SharedPreferences {
    interface OnSharedPreferenceChangeListener {
        fun onSharedPreferenceChanged(sharedPreferences: SharedPreferences, key: String?)
    }

    interface Editor {
        fun putString(key: String, value: String?): Editor
        fun putStringSet(key: String, values: Set<String>?): Editor
        fun putInt(key: String, value: Int): Editor
        fun putLong(key: String, value: Long): Editor
        fun putFloat(key: String, value: Float): Editor
        fun putBoolean(key: String, value: Boolean): Editor
        fun remove(key: String): Editor
        fun clear(): Editor
        fun commit(): Boolean
        fun apply()
    }

    fun getAll(): Map<String, *>
    fun getString(key: String, defValue: String?): String?
    fun getStringSet(key: String, defValues: Set<String>?): Set<String>?
    fun getInt(key: String, defValue: Int): Int
    fun getLong(key: String, defValue: Long): Long
    fun getFloat(key: String, defValue: Float): Float
    fun getBoolean(key: String, defValue: Boolean): Boolean
    fun contains(key: String): Boolean
    fun edit(): Editor
    fun registerOnSharedPreferenceChangeListener(listener: OnSharedPreferenceChangeListener)
    fun unregisterOnSharedPreferenceChangeListener(listener: OnSharedPreferenceChangeListener)
}

internal class FileBackedSharedPreferences(private val file: File) : SharedPreferences {
    private val lock = Any()
    private val values = ConcurrentHashMap<String, Any>()
    private val listeners = ConcurrentHashMap.newKeySet<SharedPreferences.OnSharedPreferenceChangeListener>()

    init {
        loadFromDisk()
    }

    private fun loadFromDisk() {
        if (!file.exists()) return
        runCatching {
            val obj = JSONObject(file.readText(Charsets.UTF_8))
            for (key in obj.keys()) {
                val raw = obj.opt(key) ?: continue
                if (raw === JSONObject.NULL) continue
                when (raw) {
                    is JSONArray -> {
                        val set = LinkedHashSet<String>()
                        for (i in 0 until raw.length()) set.add(raw.optString(i))
                        values[key] = set
                    }
                    is Number -> values[key] = raw
                    is Boolean -> values[key] = raw
                    else -> values[key] = raw.toString()
                }
            }
        }
    }

    private fun persistLocked() {
        runCatching {
            file.parentFile?.mkdirs()
            val obj = JSONObject()
            for ((k, v) in values) {
                when (v) {
                    is Set<*> -> obj.put(k, JSONArray(v.map { it.toString() }))
                    else -> obj.put(k, v)
                }
            }
            file.writeText(obj.toString(), Charsets.UTF_8)
        }
    }

    override fun getAll(): Map<String, *> = HashMap(values)

    override fun getString(key: String, defValue: String?): String? =
        (values[key] as? String) ?: defValue

    @Suppress("UNCHECKED_CAST")
    override fun getStringSet(key: String, defValues: Set<String>?): Set<String>? =
        (values[key] as? Set<String>)?.let { LinkedHashSet(it) } ?: defValues

    override fun getInt(key: String, defValue: Int): Int =
        (values[key] as? Number)?.toInt() ?: defValue

    override fun getLong(key: String, defValue: Long): Long =
        (values[key] as? Number)?.toLong() ?: defValue

    override fun getFloat(key: String, defValue: Float): Float =
        (values[key] as? Number)?.toFloat() ?: defValue

    override fun getBoolean(key: String, defValue: Boolean): Boolean =
        (values[key] as? Boolean) ?: defValue

    override fun contains(key: String): Boolean = values.containsKey(key)

    override fun registerOnSharedPreferenceChangeListener(listener: SharedPreferences.OnSharedPreferenceChangeListener) {
        listeners.add(listener)
    }

    override fun unregisterOnSharedPreferenceChangeListener(listener: SharedPreferences.OnSharedPreferenceChangeListener) {
        listeners.remove(listener)
    }

    override fun edit(): SharedPreferences.Editor = object : SharedPreferences.Editor {
        private val pending = LinkedHashMap<String, Any?>()
        private var clearAll = false

        override fun putString(key: String, value: String?) = apply { pending[key] = value }
        override fun putStringSet(key: String, values: Set<String>?) = apply {
            pending[key] = values?.let { LinkedHashSet(it) }
        }
        override fun putInt(key: String, value: Int) = apply { pending[key] = value }
        override fun putLong(key: String, value: Long) = apply { pending[key] = value }
        override fun putFloat(key: String, value: Float) = apply { pending[key] = value }
        override fun putBoolean(key: String, value: Boolean) = apply { pending[key] = value }
        override fun remove(key: String) = apply { pending[key] = null }
        override fun clear() = apply { clearAll = true }

        override fun commit(): Boolean {
            val changedKeys = ArrayList<String>()
            synchronized(lock) {
                if (clearAll) {
                    changedKeys.addAll(values.keys)
                    values.clear()
                }
                for ((k, v) in pending) {
                    if (v == null) values.remove(k) else values[k] = v
                    changedKeys.add(k)
                }
                persistLocked()
            }
            changedKeys.distinct().forEach { key ->
                listeners.forEach { runCatching { it.onSharedPreferenceChanged(this@FileBackedSharedPreferences, key) } }
            }
            return true
        }

        override fun apply() {
            commit()
        }
    }
}

open class Intent(var action: String? = null, var data: Uri? = null) {
    companion object {
        const val ACTION_VIEW: String = "android.intent.action.VIEW"
        const val FLAG_ACTIVITY_NEW_TASK: Int = 0x10000000
    }

    var flags: Int = 0
    private val extras = HashMap<String, Any?>()

    constructor(action: String?) : this(action, null)

    fun setData(uri: Uri?): Intent = apply { this.data = uri }
    fun addFlags(flags: Int): Intent = apply { this.flags = this.flags or flags }
    fun setFlags(flags: Int): Intent = apply { this.flags = flags }
    fun putExtra(name: String, value: String?): Intent = apply { extras[name] = value }
    fun putExtra(name: String, value: Boolean): Intent = apply { extras[name] = value }
    fun putExtra(name: String, value: Int): Intent = apply { extras[name] = value }
    fun getStringExtra(name: String): String? = extras[name] as? String
}

open class ActivityNotFoundException(message: String? = null) : RuntimeException(message)

open class ContentResolver {
    open fun query(
        uri: Uri,
        projection: Array<String>?,
        selection: String?,
        selectionArgs: Array<String>?,
        sortOrder: String?,
    ): android.database.Cursor? = null
}
