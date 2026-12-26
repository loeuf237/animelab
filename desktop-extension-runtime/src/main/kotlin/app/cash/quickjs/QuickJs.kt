@file:Suppress("unused", "UNUSED_PARAMETER")

package app.cash.quickjs

import org.mozilla.javascript.Context
import org.mozilla.javascript.Scriptable
import org.mozilla.javascript.ScriptableObject
import org.mozilla.javascript.Undefined
import java.io.Closeable
import java.util.Base64

/**
 * Pure-JVM implementation of `app.cash.quickjs.QuickJs` backed by Mozilla Rhino.
 * Executes extension JS (deobfuscators, token generators, packed scripts) on Desktop
 * without native JNI binaries across Linux, Windows, and macOS.
 */
class QuickJs private constructor() : Closeable {
    @Volatile
    private var closed = false
    private val bindings = LinkedHashMap<String, Any?>()

    fun evaluate(script: String): Any? = evaluate(script, "?")

    fun evaluate(script: String, fileName: String): Any? {
        check(!closed) { "QuickJs instance is closed" }
        val cx = Context.enter()
        return try {
            cx.optimizationLevel = -1 // Interpreted mode: avoids bytecode size limits on huge packed scripts
            cx.languageVersion = Context.VERSION_ES6
            val scope: Scriptable = cx.initSafeStandardObjects()
            installWebPolyfills(cx, scope)
            for ((k, v) in bindings) {
                ScriptableObject.putProperty(scope, k, Context.javaToJS(v, scope))
            }
            val result = cx.evaluateString(scope, script, fileName, 1, null)
            unwrap(result)
        } finally {
            Context.exit()
        }
    }

    fun <T> set(name: String, type: Class<T>, value: T) {
        bindings[name] = value
    }

    @Suppress("UNCHECKED_CAST")
    fun <T> get(name: String, type: Class<T>): T? = bindings[name] as? T

    private fun installWebPolyfills(cx: Context, scope: Scriptable) {
        ScriptableObject.putProperty(scope, "__jvm_b64_decode", object {
            @Suppress("unused")
            fun call(input: String): String =
                String(Base64.getDecoder().decode(input.replace(Regex("\\s+"), "")), Charsets.ISO_8859_1)
        })
        ScriptableObject.putProperty(scope, "__jvm_b64_encode", object {
            @Suppress("unused")
            fun call(input: String): String =
                Base64.getEncoder().encodeToString(input.toByteArray(Charsets.ISO_8859_1))
        })
        val polyfill = """
            var window = this;
            var self = this;
            var globalThis = this;
            if (typeof atob === 'undefined') {
                function atob(s) { return String(__jvm_b64_decode.call(String(s))); }
            }
            if (typeof btoa === 'undefined') {
                function btoa(s) { return String(__jvm_b64_encode.call(String(s))); }
            }
            if (typeof console === 'undefined') {
                var console = { log: function(){}, warn: function(){}, error: function(){}, info: function(){} };
            }
        """.trimIndent()
        cx.evaluateString(scope, polyfill, "<polyfill>", 1, null)
    }

    private fun unwrap(value: Any?): Any? = when (value) {
        null, Undefined.instance -> null
        is Boolean, is String, is Int, is Long, is Double, is Float -> value
        is Number -> {
            val d = value.toDouble()
            if (d == d.toLong().toDouble() && d in Int.MIN_VALUE.toDouble()..Int.MAX_VALUE.toDouble()) d.toInt() else d
        }
        else -> Context.toString(value)
    }

    override fun close() {
        closed = true
        bindings.clear()
    }

    companion object {
        @JvmStatic
        fun create(): QuickJs = QuickJs()
    }
}
