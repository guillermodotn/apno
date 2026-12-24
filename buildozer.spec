[app]

# Title of your application
title = Apno

# Package name
package.name = apno

# Package domain (used with package.name to create the package identifier)
package.domain = io.github.guillermodotn

# Source code directory
source.dir = .

# Source files to include
source.include_exts = py,png,jpg,jpeg,svg,ttf,kv,json,wav

# Source files to exclude
source.exclude_exts = spec
source.exclude_patterns = apno_export_*.json,apno_export_*.csv,TODO.md

# Directories to exclude
source.exclude_dirs = tests,.github,.venv,.venv-screenshots,.vscode,.pytest_cache,build,dist,__pycache__,.git,.ruff_cache,.buildozer,.buildozer-cache,bin,scripts,site,screenshots

# Application versioning
version = 1.0.0

# Application requirements (comma-separated)
requirements = hostpython3==3.14.2,python3==3.14.2,kivy==2.3.1,pillow,charset_normalizer==3.3.2

# Supported orientations (portrait, landscape, all)
orientation = portrait

# Enable fullscreen (hides Android status bar)
fullscreen = 1

# Permissions required by the app.
# VIBRATE powers subtle eyes-closed haptic cues during dry static holds.
# No storage permission is needed: export writes to getExternalFilesDir().
android.permissions = VIBRATE

# Android API to use for the build
android.api = 36

# Minimum Android API level
android.minapi = 24

# Android NDK version
android.ndk = 28c

# Android architectures to build for (arm64 only, 99%+ of active devices)
android.archs = arm64-v8a

# Enable AndroidX support
android.enable_androidx = True

# Android app theme
android.apptheme = @android:style/Theme.NoTitleBar

# Presplash image and background color
presplash.filename = %(source.dir)s/apno/assets/images/presplash.png
android.presplash_color = #FFFFFF

# Icon of the application (512x512 square)
icon.filename = %(source.dir)s/apno/assets/images/icon.png

# Release artifact type (aab for Play Store, apk for direct install)
android.release_artifact = aab

# Accept Android SDK license
android.accept_sdk_license = True

# Logcat filters (useful for debugging)
android.logcat_filters = *:S python:D

# Android keystore for signing release builds
android.keystore = release.keystore
android.keystorealias = apno

[buildozer]

# Buildozer log level (0 = error, 1 = info, 2 = debug)
log_level = 2

# Display warning if buildozer is outdated
warn_on_root = 1

# Build directory
# build_dir = ./.buildozer

# Binary directory
# bin_dir = ./bin
