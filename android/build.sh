#!/bin/bash
# 打安卓包：bash android/build.sh（加 --full 是带本机行情和公式的自用包，不要发布）
# 要先设好 JAVA_HOME（JDK 17 以上）和 ANDROID_HOME，本机装有 gradle 8.13 和 Python 3.12；也可以写在 android/env.sh 里
set -eo pipefail
cd "$(dirname "$0")"; [ -f env.sh ] && . ./env.sh
python -X utf8 pack.py "$@"
${GRADLE:-gradle} assembleRelease --console=plain 2>&1 | tail -8
ls -la app/build/outputs/apk/release/*.apk
