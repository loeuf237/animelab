@file:Suppress("unused", "UNUSED_PARAMETER")

package android.graphics

import java.io.InputStream
import java.io.OutputStream

open class Bitmap(val width: Int = 1, val height: Int = 1) {
    enum class Config { ALPHA_8, RGB_565, ARGB_4444, ARGB_8888, RGBA_F16, HARDWARE }
    enum class CompressFormat { JPEG, PNG, WEBP, WEBP_LOSSY, WEBP_LOSSLESS }

    fun compress(format: CompressFormat, quality: Int, stream: OutputStream): Boolean = false
    fun recycle() = Unit

    companion object {
        @JvmStatic fun createBitmap(width: Int, height: Int, config: Config): Bitmap = Bitmap(width, height)
    }
}

object BitmapFactory {
    open class Options {
        @JvmField var inJustDecodeBounds: Boolean = false
        @JvmField var outWidth: Int = 0
        @JvmField var outHeight: Int = 0
        @JvmField var outMimeType: String? = null
    }

    @JvmStatic fun decodeByteArray(data: ByteArray, offset: Int, length: Int): Bitmap? = Bitmap()
    @JvmStatic fun decodeByteArray(data: ByteArray, offset: Int, length: Int, opts: Options?): Bitmap? = Bitmap()
    @JvmStatic fun decodeStream(isStream: InputStream?): Bitmap? = if (isStream == null) null else Bitmap()
    @JvmStatic fun decodeStream(isStream: InputStream?, outPadding: Any?, opts: Options?): Bitmap? = if (isStream == null) null else Bitmap()
}
