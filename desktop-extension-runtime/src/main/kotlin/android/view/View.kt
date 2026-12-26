@file:Suppress("unused", "UNUSED_PARAMETER")

package android.view

import android.content.Context

open class View(open val context: Context = Context()) {
    companion object {
        const val VISIBLE: Int = 0
        const val INVISIBLE: Int = 4
        const val GONE: Int = 8
    }

    object MeasureSpec {
        const val UNSPECIFIED: Int = 0
        const val EXACTLY: Int = 1 shl 30
        const val AT_MOST: Int = 2 shl 30
        @JvmStatic fun makeMeasureSpec(size: Int, mode: Int): Int = (size and 0x3fffffff) or (mode and -0x40000000)
    }

    open var visibility: Int = VISIBLE
    open var isEnabled: Boolean = true
    open fun setOnClickListener(listener: OnClickListener?) = Unit

    fun interface OnClickListener {
        fun onClick(v: View)
    }
}

open class ContextThemeWrapper(base: Context, themeResId: Int = 0) : Context() {
    private val wrapped: Context = base
    override val applicationContext: Context get() = wrapped.applicationContext
    override fun getSharedPreferences(name: String, mode: Int) = wrapped.getSharedPreferences(name, mode)
}
