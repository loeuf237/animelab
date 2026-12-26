@file:Suppress("unused", "UNUSED_PARAMETER")

package android.widget

import android.content.Context
import android.text.TextWatcher
import android.view.View

open class Toast private constructor(private val message: CharSequence?) {
    companion object {
        const val LENGTH_SHORT: Int = 0
        const val LENGTH_LONG: Int = 1

        @JvmStatic fun makeText(context: Context?, text: CharSequence?, duration: Int): Toast = Toast(text)
        @JvmStatic fun makeText(context: Context?, resId: Int, duration: Int): Toast = Toast("")
    }

    fun show() = Unit
    fun cancel() = Unit
}

open class TextView(context: Context = Context()) : View(context) {
    open var text: CharSequence = ""
    open var hint: CharSequence? = null
    open var error: CharSequence? = null
    open var inputType: Int = 0
    open fun addTextChangedListener(watcher: TextWatcher) = Unit
    open fun removeTextChangedListener(watcher: TextWatcher) = Unit
}

open class EditText(context: Context = Context()) : TextView(context) {
    open fun setSelection(index: Int) = Unit
}

open class Button(context: Context = Context()) : TextView(context)
