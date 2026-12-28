[app]
title = TubeSaver
package.name = tubesaver
package.domain = org.tubesaver
source.dir = .
source.include_exts = py,png,ttf
version = 1.0
requirements = python3,kivy==2.3.1,yt-dlp,certifi,openssl,pyjnius,android,pillow,androidstorage4kivy,charset-normalizer==3.4.4
icon.filename = %(source.dir)s/icon.png
presplash.filename = %(source.dir)s/icon.png
android.presplash_color = #111114
orientation = portrait
fullscreen = 0
android.permissions = INTERNET,(name=android.permission.WRITE_EXTERNAL_STORAGE;maxSdkVersion=28)
android.api = 34
android.minapi = 24
android.archs = arm64-v8a,armeabi-v7a
android.accept_sdk_license = True

[buildozer]
log_level = 2
