package com.otomesaj.wa

import android.app.Application
import androidx.appcompat.app.AppCompatDelegate

class WaApp : Application() {
    override fun onCreate() {
        super.onCreate()
        Lisans.init(this)
        CampaignRepo.init(this)
        TemplateRepo.init(this)
        applyTheme(Store(this).theme)
    }

    companion object {
        fun applyTheme(theme: String) {
            AppCompatDelegate.setDefaultNightMode(
                when (theme) {
                    "dark" -> AppCompatDelegate.MODE_NIGHT_YES
                    "light" -> AppCompatDelegate.MODE_NIGHT_NO
                    else -> AppCompatDelegate.MODE_NIGHT_FOLLOW_SYSTEM
                }
            )
        }
    }
}
