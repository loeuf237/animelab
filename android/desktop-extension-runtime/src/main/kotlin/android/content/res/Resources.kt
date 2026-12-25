@file:Suppress("unused", "UNUSED_PARAMETER")

package android.content.res

import android.util.DisplayMetrics

open class Resources {
    open val displayMetrics: DisplayMetrics = DisplayMetrics()
    open fun getString(id: Int): String = ""
}
