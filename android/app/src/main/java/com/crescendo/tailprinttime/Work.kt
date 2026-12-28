package com.crescendo.tailprinttime

import android.content.Context
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.Data
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.Worker
import androidx.work.WorkerParameters
import java.util.concurrent.TimeUnit

/** Background work: send what is kept on the phone, hear when a print is ready, and look for a new version. */
object Work {
    private val online = Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()

    fun watchForUpdates(c: Context) {
        WorkManager.getInstance(c).enqueueUniquePeriodicWork(
            "updates", ExistingPeriodicWorkPolicy.KEEP,
            PeriodicWorkRequestBuilder<UpdateWorker>(6, TimeUnit.HOURS).setConstraints(online).build()
        )
    }

    fun sendLater(c: Context) {
        val work = WorkManager.getInstance(c)
        work.enqueueUniqueWork(
            "send", ExistingWorkPolicy.REPLACE,
            OneTimeWorkRequestBuilder<SendWorker>().setConstraints(online)
                .setInitialDelay(30, TimeUnit.SECONDS)
                .setBackoffCriteria(BackoffPolicy.LINEAR, 1, TimeUnit.MINUTES).build()
        )
        // the back-off above grows while the server stays off; this keeps looking every 15 minutes
        work.enqueueUniquePeriodicWork(
            "send-periodic", ExistingPeriodicWorkPolicy.KEEP,
            PeriodicWorkRequestBuilder<SendWorker>(15, TimeUnit.MINUTES).setConstraints(online).build()
        )
    }

    fun stopSending(c: Context) {
        WorkManager.getInstance(c).cancelUniqueWork("send-periodic")
    }

    fun follow(c: Context, url: String, reply: Reply) {
        if (reply.id.isEmpty() || !Prefs.notifyReady(c)) return
        WorkManager.getInstance(c).enqueueUniqueWork(
            "follow-${reply.id}", ExistingWorkPolicy.REPLACE,
            OneTimeWorkRequestBuilder<FollowWorker>().setConstraints(online)
                .setInputData(Data.Builder().putString("url", url).putString("id", reply.id)
                    .putString("file", reply.file).build())
                .setBackoffCriteria(BackoffPolicy.LINEAR, 1, TimeUnit.MINUTES).build()
        )
    }
}

class UpdateWorker(c: Context, p: WorkerParameters) : Worker(c, p) {
    override fun doWork(): Result {
        val c = applicationContext
        val current = Updates.current(c)
        // paired servers are asked every time; GitHub once a day, or sooner when a server has news
        var heard = ""
        for (s in Prefs.servers(c)) {
            val said = try { Api.printers(s).latest } catch (e: Exception) { "" }
            if (Updates.newer(said, heard.ifEmpty { current })) heard = said
        }
        val found = Updates.check(c, current, heard = heard) ?: return Result.success()
        // only remembered as told if it could be shown
        if (Notify.allowed(c) && Updates.firstTold(c, found)) Notify.update(c, found)
        return Result.success()
    }
}

class SendWorker(c: Context, p: WorkerParameters) : Worker(c, p) {
    override fun doWork(): Result {
        if (Sender.flush(applicationContext)) return Result.retry()
        Work.stopSending(applicationContext)
        return Result.success()
    }
}

class FollowWorker(c: Context, p: WorkerParameters) : Worker(c, p) {
    override fun doWork(): Result {
        val c = applicationContext
        val server = Prefs.servers(c).firstOrNull { it.url == inputData.getString("url") } ?: return Result.success()
        val id = inputData.getString("id") ?: return Result.success()
        val file = inputData.getString("file").orEmpty().ifEmpty { "Your file" }
        var told = ""
        val end = System.currentTimeMillis() + 8 * 60 * 1000 // Android stops a worker after 10 minutes
        while (System.currentTimeMillis() < end && !isStopped) {
            try {
                val state = Api.jobState(server, id)
                when (state.state) {
                    "done" -> {
                        Notify.show(c, "Your print is ready", "$file has left the print queue on ${server.name}.",
                            picture = R.drawable.ic_mark_cup)
                        return Result.success()
                    }
                    "problem" -> if (state.message != told) {
                        told = state.message
                        Notify.show(c, "Check the printer", "${state.printer} ${state.message}. $file is waiting.")
                    }
                    "printing" -> {}
                    else -> return Result.success()
                }
            } catch (e: Unreachable) {
                // the server may be back in a moment
            } catch (e: Exception) {
                return Result.success()
            }
            try {
                Thread.sleep(5000)
            } catch (e: InterruptedException) {
                break
            }
        }
        return if (runAttemptCount < 3) Result.retry() else Result.success()
    }
}
