@file:Suppress("unused", "UNUSED_PARAMETER")

package android.database

import java.io.Closeable

interface Cursor : Closeable {
    fun getCount(): Int
    fun moveToFirst(): Boolean
    fun moveToNext(): Boolean
    fun getColumnIndex(columnName: String): Int
    fun getString(columnIndex: Int): String?
    fun getLong(columnIndex: Int): Long
    fun getInt(columnIndex: Int): Int
    override fun close()
}
