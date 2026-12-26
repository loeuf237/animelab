package com.animan.desktop

import android.content.Context
import androidx.preference.*
import eu.kanade.tachiyomi.animesource.AnimeSource
import eu.kanade.tachiyomi.animesource.ConfigurableAnimeSource
import org.json.JSONArray
import org.json.JSONObject

internal object DesktopExtensionPreferences {
    private fun screen(context: Context, source: AnimeSource): PreferenceScreen {
        if (source !is ConfigurableAnimeSource) throw UnsupportedOperationException("This source has no preferences")
        val manager = PreferenceManager(context)
        manager.sharedPreferencesName = "source_${source.id}"
        return manager.createPreferenceScreen(context).also(source::setupPreferenceScreen)
    }

    private fun collect(group: PreferenceGroup): List<Preference> = (0 until group.preferenceCount).flatMap {
        val preference = group.getPreference(it)
        listOf(preference) + if (preference is PreferenceGroup) collect(preference) else emptyList()
    }

    fun describe(context: Context, source: AnimeSource): JSONArray {
        val root = screen(context, source)
        return JSONArray(collect(root).map { preference ->
            val secret = preference is EditTextPreference &&
                Regex("(?i)password|passwd|token|secret|api.?key|credential|cookie|authorization")
                    .containsMatchIn("${preference.key} ${preference.title}")
            val type = when (preference) {
                is PreferenceGroup -> "group"
                is TwoStatePreference -> "boolean"
                is MultiSelectListPreference -> "multiSelect"
                is ListPreference -> "select"
                is EditTextPreference -> "text"
                else -> "unsupported"
            }
            val value = when (preference) {
                is TwoStatePreference -> preference.isChecked
                is MultiSelectListPreference -> JSONArray(preference.values.toList())
                is ListPreference -> preference.value
                is EditTextPreference -> preference.text
                else -> null
            }
            JSONObject()
                .put("key", preference.key)
                .put("title", preference.title?.toString())
                .put("summary", if (secret) JSONObject.NULL else (runCatching { preference.summary?.toString() }.getOrNull() ?: JSONObject.NULL))
                .put("type", type)
                .put("enabled", preference.isEnabled)
                .put("value", if (secret) "" else value)
                .put("secret", secret)
                .put("hasValue", secret && !preference.sharedPreferences?.getString(preference.key.orEmpty(), "").isNullOrEmpty())
                .put("entries", when (preference) {
                    is ListPreference -> JSONArray(preference.entries?.map { it.toString() } ?: emptyList<String>())
                    is MultiSelectListPreference -> JSONArray(preference.entries?.map { it.toString() } ?: emptyList<String>())
                    else -> JSONArray()
                })
                .put("entryValues", when (preference) {
                    is ListPreference -> JSONArray(preference.entryValues?.map { it.toString() } ?: emptyList<String>())
                    is MultiSelectListPreference -> JSONArray(preference.entryValues?.map { it.toString() } ?: emptyList<String>())
                    else -> JSONArray()
                })
        })
    }

    fun update(context: Context, source: AnimeSource, values: JSONObject): JSONObject {
        val root = screen(context, source)
        val allowed = collect(root).filter { !it.key.isNullOrEmpty() }.associateBy { it.key }
        val changes = values.keys().asSequence().map { key ->
            val preference = requireNotNull(allowed[key]) { "Unknown preference" }
            require(preference.isEnabled) { "Disabled preference" }
            val value: Any = when (preference) {
                is TwoStatePreference -> values.getBoolean(key)
                is MultiSelectListPreference -> values.getJSONArray(key).let { array ->
                    val allowedValues = preference.entryValues?.map { it.toString() }?.toSet() ?: emptySet()
                    (0 until array.length()).map { array.getString(it) }.toSet().also {
                        require(allowedValues.isEmpty() || it.all { v -> v in allowedValues })
                    }
                }
                is ListPreference -> values.getString(key).also { v ->
                    val allowedValues = preference.entryValues?.map { it.toString() }?.toSet() ?: emptySet()
                    require(allowedValues.isEmpty() || v in allowedValues)
                }
                is EditTextPreference -> values.getString(key).also { require(it.length <= 8192) }
                else -> throw IllegalArgumentException("Unsupported preference widget")
            }
            preference to value
        }.toList()
        changes.forEach { (preference, value) -> require(preference.callChangeListener(value)) { "Source rejected a preference" } }
        changes.forEach { (preference, value) ->
            when (preference) {
                is TwoStatePreference -> preference.isChecked = value as Boolean
                is MultiSelectListPreference -> { @Suppress("UNCHECKED_CAST") preference.values = value as Set<String> }
                is ListPreference -> preference.value = value as String
                is EditTextPreference -> preference.text = value as String
            }
        }
        return JSONObject().put("saved", true)
    }
}
