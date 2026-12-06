[app]
title = TGAS Auto Sender
package.name = tgas
package.domain = org.example
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,json
version = 0.1
requirements = python3,kivy,telethon,pyaes,rsa,async-generator,idna,urllib3,certifi,charset-normalizer
android.permissions = INTERNET,ACCESS_NETWORK_STATE,WAKE_LOCK
android.archs = arm64-v8a
android.api = 33
android.minapi = 21
android.sdk = 33
android.build_tools_version = 33.0.2
android.accept_sdk_license = True
orientation = portrait
fullscreen = 0

[buildozer]
log_level = 2
warn_on_root = 1
