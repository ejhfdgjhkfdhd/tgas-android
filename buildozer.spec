
[app]

title = TGAS Auto Sender

package.name = tgas
package.domain = org.example

source.dir = .
source.include_exts = py,png,jpg,kv,atlas,json

version = 0.1

requirements = python3,kivy,telethon,pyaes,rsa,async-generator,idna,urllib3,certifi,charset-normalizer

orientation = portrait
fullscreen = 0

android.permissions = INTERNET,ACCESS_NETWORK_STATE,WAKE_LOCK

android.api = 33
android.minapi = 21
android.ndk = 25b
android.build_tools = 33.0.2

android.skip_update = True
android.accept_sdk_license = True

android.private_storage = True
android.archs = arm64-v8a
android.allow_backup = True

[buildozer]

log_level = 2
warn_on_root = 1
