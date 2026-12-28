package ar.foros.android.data.local

import android.content.Context
import ar.foros.android.BuildConfig
import ar.foros.android.data.model.ThemeMode

interface SessionStorage {
    var serverUrl: String
    var authToken: String?
    var username: String?
    var themeMode: ThemeMode
    fun clearAuth()
}

class SharedPreferencesSessionStore(context: Context) : SessionStorage {
    private val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    override var serverUrl: String
        get() = prefs.getString(KEY_SERVER_URL, null)
            ?.takeIf { it.isNotBlank() }
            ?: BuildConfig.DEFAULT_API_BASE_URL
        set(value) {
            prefs.edit().putString(KEY_SERVER_URL, value).apply()
        }

    override var authToken: String?
        get() = prefs.getString(KEY_AUTH_TOKEN, null)?.takeIf { it.isNotBlank() }
        set(value) {
            prefs.edit().putString(KEY_AUTH_TOKEN, value).apply()
        }

    override var username: String?
        get() = prefs.getString(KEY_USERNAME, null)?.takeIf { it.isNotBlank() }
        set(value) {
            prefs.edit().putString(KEY_USERNAME, value).apply()
        }

    override var themeMode: ThemeMode
        get() = ThemeMode.fromStored(prefs.getString(KEY_THEME_MODE, null))
        set(value) {
            prefs.edit().putString(KEY_THEME_MODE, value.storedValue).apply()
        }

    override fun clearAuth() {
        prefs.edit()
            .remove(KEY_AUTH_TOKEN)
            .remove(KEY_USERNAME)
            .apply()
    }

    private companion object {
        const val PREFS_NAME = "foros_android_session"
        const val KEY_SERVER_URL = "server_url"
        const val KEY_AUTH_TOKEN = "auth_token"
        const val KEY_USERNAME = "username"
        const val KEY_THEME_MODE = "theme_mode"
    }
}
