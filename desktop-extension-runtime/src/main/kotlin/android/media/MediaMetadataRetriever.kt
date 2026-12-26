@file:Suppress("unused", "UNUSED_PARAMETER")

package android.media

import java.io.Closeable

open class MediaMetadataRetriever : Closeable {
    companion object {
        const val METADATA_KEY_DURATION: Int = 9
        const val METADATA_KEY_VIDEO_WIDTH: Int = 18
        const val METADATA_KEY_VIDEO_HEIGHT: Int = 19
    }

    open fun setDataSource(uri: String, headers: Map<String, String>) = Unit
    open fun setDataSource(path: String) = Unit
    open fun extractMetadata(keyCode: Int): String? = null
    open fun release() = Unit
    override fun close() = release()
}
