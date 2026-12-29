package com.crescendotime.tailprinttime

import android.app.Application

class TailPrintApp : Application() {
    override fun onCreate() {
        super.onCreate()
        Api.app = this      // runs before any screen, the print service or background work
    }
}
