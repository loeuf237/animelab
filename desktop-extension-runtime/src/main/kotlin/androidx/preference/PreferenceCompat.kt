@file:Suppress("unused", "UNUSED_PARAMETER")

package androidx.preference

import android.content.Context
import android.content.SharedPreferences
import android.widget.EditText

open class Preference(open val context: Context) {
    fun interface OnPreferenceChangeListener {
        fun onPreferenceChange(preference: Preference, newValue: Any?): Boolean
    }

    fun interface OnPreferenceClickListener {
        fun onPreferenceClick(preference: Preference): Boolean
    }

    open var key: String? = null
    open var title: CharSequence? = null
    open var summary: CharSequence? = null
    open var isEnabled: Boolean = true
    open var isVisible: Boolean = true
    open var isPersistent: Boolean = true
    private var defaultValueHolder: Any? = null
    open var onPreferenceChangeListener: OnPreferenceChangeListener? = null
    open var onPreferenceClickListener: OnPreferenceClickListener? = null
    open var preferenceManager: PreferenceManager? = null

    open val sharedPreferences: SharedPreferences?
        get() = preferenceManager?.sharedPreferences

    open fun setDefaultValue(defaultValue: Any?) {
        this.defaultValueHolder = defaultValue
        onSetInitialValue(defaultValue)
    }

    protected open fun onSetInitialValue(defaultValue: Any?) = Unit

    open fun callChangeListener(newValue: Any?): Boolean =
        onPreferenceChangeListener?.onPreferenceChange(this, newValue) ?: true

    internal open fun attach(manager: PreferenceManager) {
        preferenceManager = manager
        onSetInitialValue(defaultValueHolder)
    }
}

open class PreferenceGroup(context: Context) : Preference(context) {
    private val children = ArrayList<Preference>()

    val preferenceCount: Int get() = children.size
    fun getPreference(index: Int): Preference = children[index]

    open fun addPreference(preference: Preference): Boolean {
        preferenceManager?.let { preference.attach(it) }
        children.add(preference)
        return true
    }

    open fun removePreference(preference: Preference): Boolean = children.remove(preference)
    open fun removeAll() = children.clear()

    override fun attach(manager: PreferenceManager) {
        super.attach(manager)
        children.forEach { it.attach(manager) }
    }
}

open class PreferenceScreen(context: Context) : PreferenceGroup(context)

open class DialogPreference(context: Context) : Preference(context) {
    open var dialogTitle: CharSequence? = null
    open var dialogMessage: CharSequence? = null
    open var positiveButtonText: CharSequence? = null
    open var negativeButtonText: CharSequence? = null
}

open class TwoStatePreference(context: Context) : Preference(context) {
    private var checkedState: Boolean = false
    private var initialized: Boolean = false

    open var summaryOn: CharSequence? = null
    open var summaryOff: CharSequence? = null

    open var isChecked: Boolean
        get() {
            val k = key
            val prefs = sharedPreferences
            if (isPersistent && !k.isNullOrEmpty() && prefs != null && prefs.contains(k)) {
                return prefs.getBoolean(k, checkedState)
            }
            return checkedState
        }
        set(value) {
            checkedState = value
            initialized = true
            val k = key
            if (isPersistent && !k.isNullOrEmpty()) {
                sharedPreferences?.edit()?.putBoolean(k, value)?.apply()
            }
        }

    override fun onSetInitialValue(defaultValue: Any?) {
        val def = (defaultValue as? Boolean) ?: false
        val k = key
        val prefs = sharedPreferences
        checkedState = if (isPersistent && !k.isNullOrEmpty() && prefs != null) prefs.getBoolean(k, def) else def
        initialized = true
    }
}

open class SwitchPreferenceCompat(context: Context) : TwoStatePreference(context)
open class CheckBoxPreference(context: Context) : TwoStatePreference(context)

open class ListPreference(context: Context) : DialogPreference(context) {
    open var entries: Array<CharSequence>? = null
    open var entryValues: Array<CharSequence>? = null
    private var currentValue: String? = null

    open var value: String?
        get() {
            val k = key
            val prefs = sharedPreferences
            if (isPersistent && !k.isNullOrEmpty() && prefs != null && prefs.contains(k)) {
                return prefs.getString(k, currentValue)
            }
            return currentValue
        }
        set(v) {
            currentValue = v
            val k = key
            if (isPersistent && !k.isNullOrEmpty()) {
                sharedPreferences?.edit()?.putString(k, v)?.apply()
            }
        }

    open val entry: CharSequence?
        get() {
            val idx = findIndexOfValue(value)
            val list = entries
            return if (idx >= 0 && list != null && idx < list.size) list[idx] else null
        }

    open fun findIndexOfValue(value: String?): Int {
        val list = entryValues ?: return -1
        if (value == null) return -1
        for (i in list.indices) {
            if (list[i].toString() == value) return i
        }
        return -1
    }

    override fun onSetInitialValue(defaultValue: Any?) {
        val def = defaultValue?.toString()
        val k = key
        val prefs = sharedPreferences
        currentValue = if (isPersistent && !k.isNullOrEmpty() && prefs != null) prefs.getString(k, def) else def
    }
}

open class MultiSelectListPreference(context: Context) : DialogPreference(context) {
    open var entries: Array<CharSequence>? = null
    open var entryValues: Array<CharSequence>? = null
    private var currentValues: Set<String> = emptySet()

    open var values: Set<String>
        get() {
            val k = key
            val prefs = sharedPreferences
            if (isPersistent && !k.isNullOrEmpty() && prefs != null && prefs.contains(k)) {
                return prefs.getStringSet(k, currentValues) ?: currentValues
            }
            return currentValues
        }
        set(v) {
            currentValues = LinkedHashSet(v)
            val k = key
            if (isPersistent && !k.isNullOrEmpty()) {
                sharedPreferences?.edit()?.putStringSet(k, currentValues)?.apply()
            }
        }

    @Suppress("UNCHECKED_CAST")
    override fun onSetInitialValue(defaultValue: Any?) {
        val def = (defaultValue as? Set<*>)?.map { it.toString() }?.toSet() ?: emptySet()
        val k = key
        val prefs = sharedPreferences
        currentValues = if (isPersistent && !k.isNullOrEmpty() && prefs != null) {
            prefs.getStringSet(k, def) ?: def
        } else def
    }
}

open class EditTextPreference(context: Context) : DialogPreference(context) {
    fun interface OnBindEditTextListener {
        fun onBindEditText(editText: EditText)
    }

    private var currentText: String? = null
    private var bindListener: OnBindEditTextListener? = null

    open var text: String?
        get() {
            val k = key
            val prefs = sharedPreferences
            if (isPersistent && !k.isNullOrEmpty() && prefs != null && prefs.contains(k)) {
                return prefs.getString(k, currentText)
            }
            return currentText
        }
        set(v) {
            currentText = v
            val k = key
            if (isPersistent && !k.isNullOrEmpty()) {
                sharedPreferences?.edit()?.putString(k, v)?.apply()
            }
        }

    open fun setOnBindEditTextListener(listener: OnBindEditTextListener?) {
        this.bindListener = listener
    }

    override fun onSetInitialValue(defaultValue: Any?) {
        val def = defaultValue?.toString()
        val k = key
        val prefs = sharedPreferences
        currentText = if (isPersistent && !k.isNullOrEmpty() && prefs != null) prefs.getString(k, def) else def
    }
}

open class PreferenceManager(val context: Context) {
    var sharedPreferencesName: String = "default"
    val sharedPreferences: SharedPreferences
        get() = context.getSharedPreferences(sharedPreferencesName, Context.MODE_PRIVATE)

    fun createPreferenceScreen(context: Context): PreferenceScreen =
        PreferenceScreen(context).also { it.attach(this) }
}
