package com.crescendo.tailprinttime

import android.os.Handler
import android.util.Log
import android.widget.Toast
import android.os.Looper
import android.os.ParcelFileDescriptor
import android.print.PrintAttributes
import android.print.PrinterCapabilitiesInfo
import android.print.PrinterId
import android.print.PrinterInfo
import android.printservice.PrintJob
import android.printservice.PrintService
import android.printservice.PrinterDiscoverySession
import java.io.File

/**
 * Makes the printers of your TailPrint Time servers show up in Android's own Print dialog
 * (Chrome, Gallery, Docs, Files...). Enable it in Settings > Printing > TailPrint Time.
 */
class TailPrintService : PrintService() {

    private val main = Handler(Looper.getMainLooper())

    override fun onCreatePrinterDiscoverySession(): PrinterDiscoverySession = Session()

    override fun onRequestCancelPrintJob(printJob: PrintJob) {
        printJob.cancel()
    }

    override fun onPrintJobQueued(printJob: PrintJob) {
        printJob.start()
        val info = printJob.info
        val local = info.printerId?.localId.orEmpty()
        val serverName = local.substringBefore("||")
        val printer = local.substringAfter("||", "")
        val server = Prefs.servers(this).firstOrNull { it.name == serverName }
        val pfd: ParcelFileDescriptor? = printJob.document?.data
        if (server == null || printer.isEmpty() || pfd == null) {
            printJob.fail("Printer isn't available. Open TailPrint Time to check your servers.")
            return
        }
        val attrs = info.attributes
        val opts = PrintOptions(
            printer = printer,
            copies = info.copies.coerceIn(1, 99),
            duplex = when (attrs.duplexMode) {
                PrintAttributes.DUPLEX_MODE_LONG_EDGE -> "long"
                PrintAttributes.DUPLEX_MODE_SHORT_EDGE -> "short"
                else -> ""
            },
            mono = attrs.colorMode == PrintAttributes.COLOR_MODE_MONOCHROME,
            paper = paperCode(attrs.mediaSize)
        )
        val title = (printJob.document?.info?.name ?: info.label ?: "document")
            .replace(Regex("[^\\w .()-]"), "_").take(80).ifBlank { "document" }

        Thread {
            val tmp = File(cacheDir, "job-${System.currentTimeMillis()}.pdf")
            try {
                // the system hands us only the pages the user picked, already laid out for the chosen paper
                ParcelFileDescriptor.AutoCloseInputStream(pfd).use { input ->
                    tmp.outputStream().use { out -> input.copyTo(out) }
                }
                val warning = Api.printFile(server, tmp, "$title.pdf", opts)
                main.post {
                    if (warning != null) Toast.makeText(this, warning, Toast.LENGTH_LONG).show()
                    printJob.complete()
                }
            } catch (e: Exception) {
                main.post { printJob.fail(e.message ?: "Printing failed") }
            } finally {
                tmp.delete()
            }
        }.start()
    }

    private fun paperCode(m: PrintAttributes.MediaSize?): String = when (m?.id) {
        "ISO_A3" -> "a3"
        "ISO_A4" -> "a4"
        "ISO_A5" -> "a5"
        "ISO_A6" -> "a6"
        "NA_LETTER" -> "letter"
        "NA_LEGAL" -> "legal"
        "NA_TABLOID" -> "tabloid"
        else -> ""
    }

    private fun capabilities(id: PrinterId): PrinterCapabilitiesInfo =
        PrinterCapabilitiesInfo.Builder(id)
            .addMediaSize(PrintAttributes.MediaSize.ISO_A4, true)
            .addMediaSize(PrintAttributes.MediaSize.NA_LETTER, false)
            .addMediaSize(PrintAttributes.MediaSize.NA_LEGAL, false)
            .addMediaSize(PrintAttributes.MediaSize.ISO_A5, false)
            .addMediaSize(PrintAttributes.MediaSize.ISO_A3, false)
            .addResolution(PrintAttributes.Resolution("r300", "300 dpi", 300, 300), true)
            .setColorModes(
                PrintAttributes.COLOR_MODE_COLOR or PrintAttributes.COLOR_MODE_MONOCHROME,
                PrintAttributes.COLOR_MODE_COLOR
            )
            .setDuplexModes(
                PrintAttributes.DUPLEX_MODE_NONE or PrintAttributes.DUPLEX_MODE_LONG_EDGE or
                    PrintAttributes.DUPLEX_MODE_SHORT_EDGE,
                PrintAttributes.DUPLEX_MODE_NONE
            )
            .setMinMargins(PrintAttributes.Margins.NO_MARGINS)
            .build()

    private fun printerInfo(server: Server, printer: String): PrinterInfo {
        val id = generatePrinterId("${server.name}||$printer")
        return PrinterInfo.Builder(id, "$printer  ·  ${server.name}", PrinterInfo.STATUS_IDLE)
            .setDescription("TailPrint Time on ${server.name}")
            .setCapabilities(capabilities(id))
            .build()
    }

    private inner class Session : PrinterDiscoverySession() {
        private var destroyed = false

        override fun onStartPrinterDiscovery(priorityList: MutableList<PrinterId>) {
            val servers = Prefs.servers(this@TailPrintService)
            Thread {
                // network on a background thread...
                val found = mutableListOf<Pair<Server, String>>()
                for (s in servers) {
                    try {
                        Api.printers(s).names.forEach { found += s to it }
                    } catch (_: Throwable) {
                        // server offline / Tailscale off: its printers just don't appear
                    }
                }
                // ...but every PrintService call (generatePrinterId, addPrinters) must run on the main thread
                main.post {
                    if (destroyed) return@post
                    try {
                        addPrinters(found.map { (s, name) -> printerInfo(s, name) })
                    } catch (e: Exception) {
                        Log.w("TailPrintService", "addPrinters failed", e)
                    }
                }
            }.start()
        }

        override fun onStopPrinterDiscovery() {}

        override fun onValidatePrinters(printerIds: MutableList<PrinterId>) {}

        override fun onStartPrinterStateTracking(printerId: PrinterId) {
            val local = printerId.localId
            val server = Prefs.servers(this@TailPrintService).firstOrNull { it.name == local.substringBefore("||") }
            if (server != null) {
                addPrinters(listOf(printerInfo(server, local.substringAfter("||", ""))))
            }
        }

        override fun onStopPrinterStateTracking(printerId: PrinterId) {}

        override fun onDestroy() {
            destroyed = true
        }
    }
}
