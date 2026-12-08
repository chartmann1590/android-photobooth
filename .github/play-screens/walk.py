#!/usr/bin/env python3
"""Launch an app on the CI emulator and screenshot its screens by tapping through visible buttons.
Skips anything that could buy, send, delete or post. Usage: walk.py <package> <outdir>"""
import re, subprocess, sys, time, xml.etree.ElementTree as ET
pkg, out = sys.argv[1], sys.argv[2]
SKIP = re.compile(r"https?:|gclid|test ad|adchoices|buy|purchase|subscri|upgrade|remove ads|donat|send|delete|erase|clear|post|report|share|rate|review|privacy choices|policy|website|github|email|call|sign|uninstall|download", re.I)
FORWARD = re.compile(r"^(next|continue|get started|start|skip|ok|got it|done|agree|accept|allow|close|not now|later|dismiss)$", re.I)
def adb(*a, **k): return subprocess.run(["adb", *a], capture_output=True, text=k.get("text", True), timeout=60)
n = [0]
def shot(label):
    n[0] += 1
    name = f"{out}/{n[0]:02d}-{re.sub(r'[^A-Za-z0-9]+', '_', label)[:40]}.png"
    with open(name, "wb") as f:
        f.write(subprocess.run(["adb", "exec-out", "screencap", "-p"], capture_output=True, timeout=60).stdout)
    print("shot", name, flush=True)
def nodes():
    adb("shell", "uiautomator", "dump", "/sdcard/ui.xml")
    xml = adb("shell", "cat", "/sdcard/ui.xml").stdout
    try: root = ET.fromstring(xml[xml.find("<"):])
    except Exception: return [], ""
    res, top = [], ""
    for e in root.iter("node"):
        top = top or e.get("package", "")
        label = (e.get("text") or e.get("content-desc") or "").strip()
        if not label:  # Compose and many views keep the words on a child of the clickable node
            label = next(((c.get("text") or c.get("content-desc") or "").strip() for c in e.iter("node")
                          if (c.get("text") or c.get("content-desc") or "").strip()), "")
        if e.get("clickable") == "true" and label and e.get("package") == pkg:
            m = re.findall(r"\d+", e.get("bounds", ""))
            if len(m) == 4:
                x1, y1, x2, y2 = map(int, m); res.append((label, (x1 + x2) // 2, (y1 + y2) // 2))
    return res, top
def foreground():
    # The resumed activity is reliable; mCurrentFocus can name the launcher during transitions.
    o = adb("shell", "dumpsys", "activity", "activities").stdout
    m = re.search(r"(?:topResumedActivity|mResumedActivity|ResumedActivity)[:=].*?\{[^ ]+ [^ ]+ ([^/ ]+)/", o)
    return m.group(1) if m else ""
def relaunch():
    adb("shell", "monkey", "-p", pkg, "-c", "android.intent.category.LAUNCHER", "1"); time.sleep(8)
def clear_system_dialogs():
    # A system dialog (default-app chooser, permission prompt) sits over the app: decline it.
    for _ in range(3):
        adb("shell", "uiautomator", "dump", "/sdcard/ui.xml")
        xml = adb("shell", "cat", "/sdcard/ui.xml").stdout
        try: root = ET.fromstring(xml[xml.find("<"):])
        except Exception: return
        pkgs = {e.get("package") for e in root.iter("node") if "inputmethod" not in (e.get("package") or "")}
        if pkgs <= {pkg, "com.android.systemui", None}: return
        if pkg not in pkgs and all("launcher" in (p or "") or p in ("com.android.systemui", None) for p in pkgs): return  # nothing over the app; never press Back on the home screen
        for e in root.iter("node"):
            t = (e.get("text") or "").strip()
            if e.get("package") != pkg and re.match(r"^(cancel|not now|deny|don.t allow|no thanks|wait)$", t, re.I):
                m = list(map(int, re.findall(r"\d+", e.get("bounds", ""))))
                adb("shell", "input", "tap", str((m[0] + m[2]) // 2), str((m[1] + m[3]) // 2)); time.sleep(3); break
        else:
            print("pressing Back over", sorted(p for p in pkgs if p), flush=True)
            adb("shell", "input", "keyevent", "4"); time.sleep(3)
# A slow CI emulator makes the launcher "not respond"; hide those dialogs so they do not cover the app.
adb("shell", "settings", "put", "global", "hide_error_dialogs", "1")
adb("shell", "input", "keyevent", "3"); time.sleep(20)
relaunch()
for _ in range(12):  # a cold start on the CI emulator can take a minute
    if foreground() == pkg: break
    time.sleep(5)
shot("launch")
print("foreground after launch:", foreground(), flush=True)
crash = adb("logcat", "-d", "-b", "crash").stdout
if crash.strip(): print("CRASH LOG\n" + crash[-6000:], flush=True)
clear_system_dialogs(); shot("app")
# Config changes (rotate, dark mode) recreate the activity: check that the app survives them.
if foreground() == pkg:
    adb("logcat", "-c", "-b", "crash")
    adb("shell", "settings", "put", "system", "accelerometer_rotation", "0")
    adb("shell", "settings", "put", "system", "user_rotation", "1"); time.sleep(8); shot("rotated")
    adb("shell", "settings", "put", "system", "user_rotation", "0"); time.sleep(8)
    adb("shell", "cmd", "uimode", "night", "yes"); time.sleep(8); shot("dark_mode")
    adb("shell", "cmd", "uimode", "night", "no"); time.sleep(8)
    c = adb("logcat", "-d", "-b", "crash").stdout
    print("CONFIG CHANGE CHECK:", "CRASHED\n" + c[-4000:] if pkg in c else "survived", "foreground", foreground(), flush=True)
    if foreground() != pkg: relaunch()
# Walk forward through onboarding-style buttons first.
for _ in range(20):
    ns, _ = nodes(); fwd = [x for x in ns if FORWARD.match(x[0])]
    if not fwd: break
    label, x, y = fwd[0]; adb("shell", "input", "tap", str(x), str(y)); time.sleep(5); clear_system_dialogs(); shot("after_" + label)
    if foreground() != pkg:
        print("left the app after", label, "->", foreground(), flush=True); relaunch(); clear_system_dialogs(); shot("relaunched")
home, _ = nodes(); seen = set()
for label, x, y in home[:14]:
    if label in seen or SKIP.search(label): continue
    seen.add(label)
    if foreground() != pkg: relaunch(); clear_system_dialogs()
    adb("shell", "input", "tap", str(x), str(y)); time.sleep(5); shot(label)
    adb("shell", "input", "keyevent", "4"); time.sleep(3)
for i in range(2):
    adb("shell", "input", "swipe", "540", "1600", "540", "500"); time.sleep(2); shot(f"scroll_{i}")

print("CRASH LOG AT END\n" + adb("logcat", "-d", "-b", "crash").stdout[-6000:], flush=True)
