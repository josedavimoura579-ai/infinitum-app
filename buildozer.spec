[app]
title = Infinitum
package.name = infinitum
package.domain = org.infinitumnetwork
source.dir = .
source.include_exts = py,png
source.exclude_dirs = .github,bin,sites,certs,certs-registro
source.exclude_patterns = inf_server.py,inf_registry.py,inf_reg.py,inf_get.py,inf_browser.py
version = 0.2.0
requirements = python3,kivy==2.3.0,openssl
icon.filename = %(source.dir)s/icone.png
presplash.filename = %(source.dir)s/presplash.png
android.presplash_color = #0d1117
orientation = portrait, landscape
fullscreen = 0
android.permissions = INTERNET
android.api = 34
android.minapi = 24
android.ndk = 25b
android.archs = arm64-v8a
android.accept_sdk_license = True
p4a.branch = v2024.01.21

[buildozer]
log_level = 2
warn_on_root = 0
