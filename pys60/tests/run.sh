#!/bin/sh
# Python 2.2 checks, then the PC tests (Python 2.7 + fake S60 modules + fake relay).
#   sh tests/run.sh
set -e
cd "$(dirname "$0")/.."
PY2=tools/ptools/mamba/py27/bin/python2
python3 tools/check_py22.py retrowa.py rwproto.py rwemoji.py rwui.py rwmedia.py launcher.py
python3 tools/check_ints.py retrowa.py rwproto.py rwemoji.py rwui.py rwmedia.py launcher.py
"$PY2" tests/test_wa.py
"$PY2" tests/test_nav.py
