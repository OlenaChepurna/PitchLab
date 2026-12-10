#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
mkdir -p out
case "${1:-}" in windows|android) ;; *) echo "Використання: bash build.sh windows|android" >&2; exit 2;; esac
if [ "$1" = windows ];then
 cp web/index.html windows/index.html
 trap 'rm -f windows/index.html' EXIT
 (cd windows && if command -v llvm-windres >/dev/null 2>&1 || command -v llvm-windres-18 >/dev/null 2>&1; then $(command -v llvm-windres || command -v llvm-windres-18) --target=x86_64-w64-mingw32 -O coff -i pitchlab.rc -o rsrc_windows_amd64.syso; fi; go test ./... && GOOS=windows GOARCH=amd64 go vet . && GOOS=windows GOARCH=amd64 CGO_ENABLED=0 go build -trimpath -buildvcs=false -ldflags="-H windowsgui -s -w" -o ../out/PitchLab-Windows-x64.exe .)
 exit
fi
: "${ANDROID_HOME:?Вкажіть ANDROID_HOME (Android SDK 35)}"
BT="$ANDROID_HOME/build-tools/35.0.0"
J="$ANDROID_HOME/platforms/android-35/android.jar"
T=$(mktemp -d);trap 'rm -rf "$T"' EXIT
mkdir "$T/classes"
if [ -n "${ECJ:-}" ];then
 java -jar "$ECJ" -8 -proc:none -classpath "$J" -d "$T/classes" android/Main.java
else
 javac -source 8 -target 8 -classpath "$J" -d "$T/classes" android/Main.java
fi
"$BT/d8" --lib "$J" --min-api 26 --output "$T" "$T"/classes/education/pitchlab/f5/*.class
"$BT/aapt" package -f -M android/AndroidManifest.xml -S android/res -A web -I "$J" -F "$T/raw.apk"
(cd "$T"; zip -q raw.apk classes.dex)
"$BT/zipalign" -f 4 "$T/raw.apk" out/unsigned.apk
if [ -n "${KEYSTORE:-}" ];then
 "$BT/apksigner" sign --ks "$KEYSTORE" --ks-pass env:KS_PASS --out out/PitchLab-Android.apk out/unsigned.apk
 "$BT/apksigner" verify --verbose --print-certs out/PitchLab-Android.apk
fi
