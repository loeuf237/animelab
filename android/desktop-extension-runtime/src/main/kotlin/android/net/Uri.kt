@file:Suppress("unused")

package android.net

import java.net.URI
import java.net.URLDecoder
import java.net.URLEncoder

open class Uri private constructor(private val raw: String) {
    private val parsed: URI? = runCatching { URI(raw) }.getOrNull()

    val scheme: String? get() = parsed?.scheme
    val host: String? get() = parsed?.host
    val port: Int get() = parsed?.port ?: -1
    val authority: String? get() = parsed?.authority
    val encodedAuthority: String? get() = parsed?.rawAuthority
    val path: String? get() = parsed?.path
    val encodedPath: String? get() = parsed?.rawPath
    val query: String? get() = parsed?.query
    val encodedQuery: String? get() = parsed?.rawQuery
    val fragment: String? get() = parsed?.fragment
    val encodedFragment: String? get() = parsed?.rawFragment

    val pathSegments: List<String>
        get() = (path ?: "").split('/').filter { it.isNotEmpty() }

    val lastPathSegment: String?
        get() = pathSegments.lastOrNull()

    fun getQueryParameter(key: String): String? {
        val q = encodedQuery ?: return null
        for (pair in q.split('&')) {
            if (pair.isEmpty()) continue
            val idx = pair.indexOf('=')
            val k = decode(if (idx >= 0) pair.substring(0, idx) else pair)
            if (k == key) {
                return if (idx >= 0) decode(pair.substring(idx + 1)) else ""
            }
        }
        return null
    }

    fun getQueryParameters(key: String): List<String> {
        val q = encodedQuery ?: return emptyList()
        val out = ArrayList<String>()
        for (pair in q.split('&')) {
            if (pair.isEmpty()) continue
            val idx = pair.indexOf('=')
            val k = decode(if (idx >= 0) pair.substring(0, idx) else pair)
            if (k == key) out.add(if (idx >= 0) decode(pair.substring(idx + 1)) else "")
        }
        return out
    }

    fun getQueryParameterNames(): Set<String> {
        val q = encodedQuery ?: return emptySet()
        val out = LinkedHashSet<String>()
        for (pair in q.split('&')) {
            if (pair.isEmpty()) continue
            val idx = pair.indexOf('=')
            out.add(decode(if (idx >= 0) pair.substring(0, idx) else pair))
        }
        return out
    }

    fun buildUpon(): Builder {
        val b = Builder()
        b.scheme(scheme)
        b.encodedAuthority(encodedAuthority)
        b.encodedPath(encodedPath)
        b.encodedQuery(encodedQuery)
        b.encodedFragment(encodedFragment)
        return b
    }

    override fun toString(): String = raw
    override fun equals(other: Any?): Boolean = other is Uri && other.raw == raw
    override fun hashCode(): Int = raw.hashCode()

    class Builder {
        private var scheme: String? = null
        private var authority: String? = null
        private var path: String = ""
        private var queryParts = ArrayList<String>()
        private var fragment: String? = null

        fun scheme(scheme: String?): Builder = apply { this.scheme = scheme }
        fun authority(authority: String?): Builder = apply { this.authority = authority }
        fun encodedAuthority(authority: String?): Builder = apply { this.authority = authority }
        fun path(path: String?): Builder = apply { this.path = path.orEmpty() }
        fun encodedPath(path: String?): Builder = apply { this.path = path.orEmpty() }

        fun appendPath(newSegment: String): Builder = apply {
            val encoded = encode(newSegment)
            path = if (path.endsWith("/")) "$path$encoded" else "$path/$encoded"
        }

        fun appendEncodedPath(newSegment: String): Builder = apply {
            val clean = newSegment.trimStart('/')
            path = if (path.endsWith("/")) "$path$clean" else "$path/$clean"
        }

        fun query(query: String?): Builder = apply {
            queryParts.clear()
            if (!query.isNullOrEmpty()) queryParts.add(query)
        }

        fun encodedQuery(query: String?): Builder = query(query)

        fun appendQueryParameter(key: String, value: String): Builder = apply {
            queryParts.add("${encode(key)}=${encode(value)}")
        }

        fun clearQuery(): Builder = apply { queryParts.clear() }
        fun fragment(fragment: String?): Builder = apply { this.fragment = fragment?.let { encode(it) } }
        fun encodedFragment(fragment: String?): Builder = apply { this.fragment = fragment }

        fun build(): Uri {
            val sb = StringBuilder()
            if (!scheme.isNullOrEmpty()) sb.append(scheme).append(':')
            if (!authority.isNullOrEmpty()) sb.append("//").append(authority)
            if (path.isNotEmpty()) {
                if (!authority.isNullOrEmpty() && !path.startsWith("/")) sb.append('/')
                sb.append(path)
            }
            if (queryParts.isNotEmpty()) sb.append('?').append(queryParts.joinToString("&"))
            if (!fragment.isNullOrEmpty()) sb.append('#').append(fragment)
            return Uri(sb.toString())
        }
    }

    companion object {
        @JvmField val EMPTY: Uri = Uri("")

        @JvmStatic
        fun parse(uriString: String?): Uri = Uri(uriString.orEmpty())

        @JvmStatic
        fun encode(s: String?): String = encode(s, null)

        @JvmStatic
        fun encode(s: String?, allow: String?): String {
            if (s == null) return ""
            var encoded = URLEncoder.encode(s, "UTF-8").replace("+", "%20")
            if (!allow.isNullOrEmpty()) {
                for (ch in allow) {
                    val hex = URLEncoder.encode(ch.toString(), "UTF-8").replace("+", "%20")
                    encoded = encoded.replace(hex, ch.toString(), ignoreCase = true)
                }
            }
            return encoded
        }

        @JvmStatic
        fun decode(s: String?): String {
            if (s == null) return ""
            return runCatching { URLDecoder.decode(s.replace("+", "%2B"), "UTF-8") }.getOrElse { s }
        }
    }
}
