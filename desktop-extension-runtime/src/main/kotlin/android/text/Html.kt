@file:Suppress("unused", "UNUSED_PARAMETER")

package android.text

import org.jsoup.Jsoup

interface Spanned : CharSequence

interface Editable : CharSequence, Appendable {
    fun clear()
}

interface TextWatcher {
    fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int)
    fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int)
    fun afterTextChanged(s: Editable?)
}

object Html {
    const val FROM_HTML_MODE_LEGACY: Int = 0
    const val FROM_HTML_MODE_COMPACT: Int = 63

    private class SimpleSpanned(private val text: String) : Spanned, CharSequence by text {
        override fun toString(): String = text
    }

    @JvmStatic
    fun fromHtml(source: String?): Spanned = SimpleSpanned(Jsoup.parse(source.orEmpty()).text())

    @JvmStatic
    fun fromHtml(source: String?, flags: Int): Spanned = fromHtml(source)

    @JvmStatic
    fun escapeHtml(text: CharSequence?): String =
        org.jsoup.nodes.Entities.escape(text?.toString().orEmpty())
}
