package ar.foros.android.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import ar.foros.android.data.model.ThemeMode

// Paleta Nord Light (Snow Storm) y Nord Dark (Polar Night + Frost) según DESIGN.md
private val Nord0 = Color(0xFF2E3440)
private val Nord1 = Color(0xFF3B4252)
private val Nord2 = Color(0xFF434C5E)
private val Nord3 = Color(0xFF4C566A)
private val Nord4 = Color(0xFFD8DEE9)
private val Nord5 = Color(0xFFE5E9F0)
private val Nord6 = Color(0xFFECEFF4)
private val Nord8 = Color(0xFF88C0D0)
private val Nord10 = Color(0xFF5E81AC)
private val PrimaryLight = Color(0xFF4C6D96)
private val NavbarDarkMode = Color(0xFF242933)
private val MutedDark = Color(0xFFB8C3D6)
private val BorderControlDark = Color(0xFF6E7D99)
private val DangerLight = Color(0xFFA8424C)
private val DangerDark = Color(0xFFD06F79)

data class SemanticPalette(
    val background: Color,
    val content: Color,
    val border: Color,
    val dot: Color,
)

data class ForosExtendedColors(
    val navbarBackground: Color,
    val navbarBorder: Color,
    val navbarContent: Color,
    val pending: SemanticPalette,
    val done: SemanticPalette,
    val waiting: SemanticPalette,
    val archived: SemanticPalette,
    val warningBg: Color,
    val warningText: Color,
    val warningBorder: Color,
    val borderDefault: Color,
    val surfaceSubtle: Color,
    val textMuted: Color,
    val isDark: Boolean,
) {
    fun forColorCode(code: String): SemanticPalette = when (code) {
        "rojo" -> pending
        "verde" -> done
        "azul" -> waiting
        "gris" -> archived
        else -> archived
    }
}

private val LightExtendedColors = ForosExtendedColors(
    navbarBackground = Nord0,
    navbarBorder = Nord10,
    navbarContent = Nord6,
    pending = SemanticPalette(
        background = Color(0xFFFDF2F3),
        content = Color(0xFF58151C),
        border = Color(0xFFE8B8BD),
        dot = Color(0xFFBF616A),
    ),
    done = SemanticPalette(
        background = Color(0xFFF3F8EF),
        content = Color(0xFF0F5132),
        border = Color(0xFFC5D9B6),
        dot = Color(0xFF4F7742),
    ),
    waiting = SemanticPalette(
        background = Color(0xFFEFF4F9),
        content = Color(0xFF084298),
        border = Color(0xFFBFD1E5),
        dot = Nord10,
    ),
    archived = SemanticPalette(
        background = Nord5,
        content = Color(0xFF41464B),
        border = Nord4,
        dot = Nord3,
    ),
    warningBg = Color(0xFFFDF3D7),
    warningText = Color(0xFF5C4510),
    warningBorder = Color(0xFFDEC37A),
    borderDefault = Nord4,
    surfaceSubtle = Nord5,
    textMuted = Nord3,
    isDark = false,
)

private val DarkExtendedColors = ForosExtendedColors(
    navbarBackground = NavbarDarkMode,
    navbarBorder = Nord8,
    navbarContent = Nord6,
    pending = SemanticPalette(
        background = Color(0xFF432D35),
        content = Color(0xFFF6D0D4),
        border = Color(0xFF9E545C),
        dot = DangerDark,
    ),
    done = SemanticPalette(
        background = Color(0xFF2F3E34),
        content = Color(0xFFDCEBD1),
        border = Color(0xFF6F8C60),
        dot = Color(0xFFA3BE8C),
    ),
    waiting = SemanticPalette(
        background = Color(0xFF2C3A4C),
        content = Color(0xFFD3E5F6),
        border = Nord10,
        dot = Nord8,
    ),
    archived = SemanticPalette(
        background = Color(0xFF3F4758),
        content = Nord4,
        border = Color(0xFF5C677D),
        dot = Color(0xFF8B96AB),
    ),
    warningBg = Color(0xFF463D2D),
    warningText = Color(0xFFF4E2B8),
    warningBorder = Color(0xFF9E8453),
    borderDefault = Nord3,
    surfaceSubtle = Nord2,
    textMuted = MutedDark,
    isDark = true,
)

val LocalForosColors = staticCompositionLocalOf { LightExtendedColors }

private val NordLightColorScheme = lightColorScheme(
    primary = PrimaryLight,
    onPrimary = Color.White,
    primaryContainer = Color(0xFFEFF4F9),
    onPrimaryContainer = Nord0,
    secondary = Nord10,
    onSecondary = Color.White,
    secondaryContainer = Nord5,
    onSecondaryContainer = Nord0,
    background = Nord6,
    onBackground = Nord0,
    surface = Color.White,
    onSurface = Nord0,
    surfaceVariant = Nord5,
    onSurfaceVariant = Nord3,
    outline = Nord4,
    outlineVariant = Color(0xFFCBD2DC),
    error = DangerLight,
    onError = Color.White,
    errorContainer = Color(0xFFFDF2F3),
    onErrorContainer = Color(0xFF58151C),
)

private val NordDarkColorScheme = darkColorScheme(
    primary = Nord8,
    onPrimary = Nord0,
    primaryContainer = Color(0xFF2C3A4C),
    onPrimaryContainer = Nord6,
    secondary = Nord10,
    onSecondary = Nord6,
    secondaryContainer = Nord2,
    onSecondaryContainer = Nord6,
    background = Nord0,
    onBackground = Nord6,
    surface = Nord1,
    onSurface = Nord6,
    surfaceVariant = Nord2,
    onSurfaceVariant = MutedDark,
    outline = BorderControlDark,
    outlineVariant = Nord3,
    error = DangerDark,
    onError = Nord0,
    errorContainer = Color(0xFF432D35),
    onErrorContainer = Color(0xFFF6D0D4),
)

private val ForosTypography = Typography(
    headlineSmall = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.SemiBold,
        fontSize = 22.sp,
        lineHeight = 28.sp,
        letterSpacing = (-0.2).sp,
    ),
    titleLarge = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.SemiBold,
        fontSize = 18.sp,
        lineHeight = 24.sp,
        letterSpacing = (-0.15).sp,
    ),
    titleMedium = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.SemiBold,
        fontSize = 15.sp,
        lineHeight = 21.sp,
    ),
    bodyLarge = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.Normal,
        fontSize = 15.sp,
        lineHeight = 22.sp,
    ),
    bodyMedium = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.Normal,
        fontSize = 14.sp,
        lineHeight = 20.sp,
    ),
    bodySmall = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.Normal,
        fontSize = 12.sp,
        lineHeight = 16.sp,
    ),
    labelLarge = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.Medium,
        fontSize = 13.sp,
        lineHeight = 18.sp,
    ),
    labelMedium = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.Medium,
        fontSize = 12.sp,
        lineHeight = 16.sp,
    ),
    labelSmall = TextStyle(
        fontFamily = FontFamily.Monospace,
        fontWeight = FontWeight.Medium,
        fontSize = 11.sp,
        lineHeight = 14.sp,
        fontFeatureSettings = "tnum",
    ),
)

@Composable
fun ForosTheme(
    themeMode: ThemeMode = ThemeMode.SISTEMA,
    content: @Composable () -> Unit,
) {
    val dark = when (themeMode) {
        ThemeMode.SISTEMA -> isSystemInDarkTheme()
        ThemeMode.CLARO -> false
        ThemeMode.OSCURO -> true
    }
    val colorScheme = if (dark) NordDarkColorScheme else NordLightColorScheme
    val extended = if (dark) DarkExtendedColors else LightExtendedColors

    CompositionLocalProvider(LocalForosColors provides extended) {
        MaterialTheme(
            colorScheme = colorScheme,
            typography = ForosTypography,
            content = content,
        )
    }
}
