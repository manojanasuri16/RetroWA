#!/bin/sh
# Builds dist/RetroWA.sis (needs Python for S60 1.4.5 on the phone).
# Installs to phone memory (C:) so no memory-card resource fix is needed;
# saved media still go to the memory card. UserEnvironment is for recording
# voice notes and the camera, Location for sending a GPS position (all
# user-grantable, and the Python for S60 1.4.5 DLLs carry them). Depends on S60 3rd Edition as a
# whole (ensymble writes platform UID 0x101F7961, any version), so the N82
# (FP1) and the N79 (FP2) both install it.
set -e
cd "$(dirname "$0")"
TOOLS=tools/ptools
PY=$TOOLS/mamba/py27/bin/python2
ENS=$TOOLS/ensymble/src/ensymble.py
VERSION=$(sed -n 's/^VERSION = u"\([0-9.]*\)".*/\1/p' retrowa.py)
[ -n "$VERSION" ] || { echo "VERSION not found"; exit 1; }
echo "building RetroWA $VERSION"
mkdir -p build dist cert
if [ ! -f cert/retrowa_key.pem ]; then
  openssl req -x509 -newkey rsa:1024 -sha1 -nodes \
    -not_before 20080101000000Z -not_after 20371231000000Z \
    -subj "/CN=RetroWA/O=RetroWA" \
    -keyout cert/retrowa_key.pem -out cert/retrowa_cert.pem
  openssl rsa -in cert/retrowa_key.pem -traditional -out cert/retrowa_key.pem
fi
MODULES="rwproto.py rwemoji.py rwui.py rwmedia.py"
python3 tools/check_py22.py retrowa.py launcher.py $MODULES
python3 tools/check_ints.py retrowa.py launcher.py $MODULES
rm -rf build/app && mkdir -p build/app
cp launcher.py build/app/default.py
cp retrowa.py build/app/rwa_app.py
cp $MODULES build/app/
# emoji sheets (Twemoji, CC-BY 4.0) and their index, next to the modules
cp assets/emoji.txt assets/emoji16_*.png assets/emoji24_*.png assets/TWEMOJI-LICENSE.txt build/app/
$PY $ENS py2sis --uid=0xE7A3D5F2 --appname=RetroWA --version=$VERSION \
  --caption=RetroWA --shortcaption=RetroWA --vendor=RetroWA --icon=icon.svg \
  --caps=NetworkServices+LocalServices+ReadUserData+WriteUserData+UserEnvironment+Location \
  --heapsize=4k,16M --drive=C \
  --cert=cert/retrowa_cert.pem --privkey=cert/retrowa_key.pem \
  build/app dist/RetroWA.sis </dev/null >build/py2sis.log 2>&1 || { cat build/py2sis.log; exit 1; }
grep -i warn build/py2sis.log || true
(cd dist && sha256sum RetroWA.sis > SHA256SUMS.txt)
ls -la dist
