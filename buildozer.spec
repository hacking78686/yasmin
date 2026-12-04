[app]
title = Yesmin AI
package.name = yesmin
package.domain = org.yesmin
source.dir = .
source.include_exts = py,png,jpg,kv,json,ttf
source.exclude_dirs = .github,bin,.buildozer,__pycache__
version = 1.0.0
requirements = python3,kivy==2.3.0,kivymd==1.2.0,pillow,requests,urllib3,chardet,idna,certifi,charset-normalizer,cryptography,openssl,pyjnius,android,plyer
orientation = portrait
fullscreen = 0
icon.filename = %(source.dir)s/assets/icon.png
presplash.filename = %(source.dir)s/assets/presplash.png
android.presplash_color = #1a0a2e

services = Scheduler:service/scheduler.py:foreground

android.permissions = INTERNET,RECORD_AUDIO,ACCESS_FINE_LOCATION,SEND_SMS,READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE,POST_NOTIFICATIONS,RECEIVE_BOOT_COMPLETED,SCHEDULE_EXACT_ALARM,VIBRATE,FOREGROUND_SERVICE,QUERY_ALL_PACKAGES,com.android.alarm.permission.SET_ALARM

android.api = 33
android.minapi = 24
android.ndk = 25b
android.archs = arm64-v8a
android.accept_sdk_license = True
android.enable_androidx = True
android.allow_backup = False
android.logcat_filters = *:S python:D

[buildozer]
log_level = 2
warn_on_root = 1
