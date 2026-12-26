@file:Suppress("unused")

package android.content.pm

open class PackageInfo {
    @JvmField var packageName: String = ""
    @JvmField var versionName: String? = null
    @JvmField var versionCode: Int = 0
}
