# RetroWA starter (installed as default.py by build_sis.sh). Kept tiny: it
# imports the real app (rwa_app.py, shipped next to it) so that any error while
# loading is shown on screen and written to the log instead of the app
# silently closing. Python 2.2 compatible.
import sys
import os
import appuifw

UID = "e7a3d5f2"


def _log(msg):
    for d in ["E:\\", "C:\\Data\\", "C:\\"]:
        try:
            f = open(d + "retrowa_log.txt", "a")
            f.write(msg + "\n")
            f.close()
            return
        except:
            pass


_log("")
_log("== RetroWA starter, python " + sys.version.split(" ")[0])

for _drive in ["C", "E"]:
    _p = _drive + ":\\private\\" + UID + "\\"
    if os.path.exists(_p + "rwa_app.py"):
        if _p not in sys.path:
            sys.path.insert(0, _p)


def _fail(where):
    _t = str(sys.exc_info()[1])
    try:
        import traceback
        _t = "".join(apply(traceback.format_exception, sys.exc_info()))
    except:
        pass
    _log("LAUNCH ERROR in " + where + ":\n" + _t)
    try:
        appuifw.note(unicode("RetroWA could not start (" + where + "): " +
                             str(sys.exc_info()[1]), "latin-1"), "error")
        appuifw.query(u"Error details (also in retrowa_log.txt)", "text",
                      unicode(_t, "latin-1"))
    except:
        pass


_ok = 1
try:
    import rwproto
except:
    _fail("rwproto")
    _ok = 0

if _ok:
    try:
        import rwa_app  # runs the app
    except:
        _fail("rwa_app")
