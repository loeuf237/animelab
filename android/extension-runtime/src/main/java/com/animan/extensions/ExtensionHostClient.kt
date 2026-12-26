package com.animan.extensions

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.ServiceConnection
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import java.util.concurrent.*

/** Parent-side deadlines remain effective even if extension code blocks a Binder thread. */
class ExtensionHostClient(value: Context, private val gateway: IExtensionHttp?=null,
                          private val timeoutMillis: Long?=null) : AutoCloseable {
    private val context=value.applicationContext
    private val main=Handler(Looper.getMainLooper())
    @Volatile private var worker: IExtensionRuntime?=null
    @Volatile private var ready=CountDownLatch(1)
    @Volatile private var closed=false
    @Volatile private var bindingRequested=false
    private val bindLock = Any()
    private val calls=ThreadPoolExecutor(6,12,30,TimeUnit.SECONDS,ArrayBlockingQueue(64)).apply {
        allowCoreThreadTimeOut(true)
    }
    private val connection=object : ServiceConnection {
        override fun onServiceConnected(name: ComponentName,binder: IBinder) {
            val service=IExtensionRuntime.Stub.asInterface(binder)
            gateway?.let(service::attachGateway)
            synchronized(bindLock) {
                worker=service
                bindingRequested=false
                ready.countDown()
            }
        }
        override fun onServiceDisconnected(name: ComponentName) {
            rebind(unbindFirst = true)
        }
        override fun onBindingDied(name: ComponentName) {
            rebind(unbindFirst = true)
        }
        override fun onNullBinding(name: ComponentName) {
            rebind(unbindFirst = true)
        }
    }
    init { bind() }
    private fun bind() {
        synchronized(bindLock) {
            if (closed || bindingRequested) return
            bindingRequested = true
        }
        main.post {
            if (closed) return@post
            val bound = try {
                context.bindService(Intent(context, ExtensionRuntimeService::class.java), connection, Context.BIND_AUTO_CREATE)
            } catch (_: Exception) {
                false
            }
            if (!bound) {
                synchronized(bindLock) { bindingRequested = false }
            }
        }
    }
    private fun rebind(unbindFirst: Boolean = true) {
        synchronized(bindLock) {
            worker = null
            ready = CountDownLatch(1)
            bindingRequested = false
        }
        if (closed) return
        main.post {
            if (closed) return@post
            if (unbindFirst) {
                try { context.unbindService(connection) } catch (_: IllegalArgumentException) { }
            }
            bind()
        }
    }
    private fun runtime(): IExtensionRuntime {
        val deadline=System.nanoTime()+TimeUnit.SECONDS.toNanos(15)
        while(System.nanoTime()<deadline) {
            val current = worker
            if (current != null && current.asBinder().isBinderAlive) return current
            if (current != null) {
                rebind(unbindFirst = true)
            } else if (!bindingRequested) {
                bind()
            }
            ready.await(150,TimeUnit.MILLISECONDS)
            if(worker==null) Thread.sleep(15)
        }
        throw IllegalStateException("Extension worker did not bind")
    }
    private fun call(deadlineMillis: Long=timeoutMillis ?: 55_000, action: (IExtensionRuntime)->String): String {
        if(closed) return "{\"ok\":false,\"code\":\"extension_runtime_unavailable\"}"
        var lastError: Exception? = null
        for (attempt in 0 until 2) {
            val future=try { calls.submit<String> { action(runtime()) } }
                catch (_: RejectedExecutionException) { return "{\"ok\":false,\"code\":\"extension_runtime_busy\"}" }
            try {
                return future.get(deadlineMillis,TimeUnit.MILLISECONDS)
            } catch (_: TimeoutException) {
                future.cancel(true)
                try { worker?.terminate() } catch (_: Exception) { }
                rebind(unbindFirst = true)
                return "{\"ok\":false,\"code\":\"extension_runtime_timeout\"}"
            } catch (err: Exception) {
                lastError = err
                if (attempt == 0 && !closed) {
                    rebind(unbindFirst = true)
                    try { Thread.sleep(200) } catch (_: InterruptedException) { break }
                    continue
                }
            }
        }
        return if (lastError != null) "{\"ok\":false,\"code\":\"extension_runtime_unavailable\"}"
            else "{\"ok\":false,\"code\":\"extension_runtime_unavailable\"}"
    }
    fun discover(): String=call { it.discover() }
    fun invoke(payload: String): String {
        require(payload.length<=256_000)
        val deadline = timeoutMillis ?: ExtensionOperationPolicy.parentTimeoutMillis(org.json.JSONObject(payload).optString("operation"))
        val result=call(deadline) { it.invoke(payload) }
        if(org.json.JSONObject(payload).optString("operation")=="revoke" && org.json.JSONObject(result).optBoolean("ok")) {
            // Revocation must also stop non-cooperative code. Other in-flight
            // source calls can retry on the fresh worker; the Python owner lives.
            val previous=worker
            rebind(unbindFirst = true)
            try { previous?.terminate() } catch (_: Exception) { }
        }
        return result
    }
    fun cancel(id: String) { try { worker?.cancel(id) } catch (_: Exception) { } }
    override fun close() {
        closed=true; calls.shutdownNow()
        main.post { try { context.unbindService(connection) } catch (_: IllegalArgumentException) { } }
    }
}
