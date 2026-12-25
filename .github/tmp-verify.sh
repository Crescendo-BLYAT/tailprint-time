set -u
N=0
P=com.crescendo.tailprinttime
S=$P/$P.TailPrintService
adb install -r android/app/build/outputs/apk/debug/*.apk
state() {
  sleep 4
  for i in 1 2 3 4 5 6; do
    adb shell uiautomator dump /sdcard/u.xml >/dev/null; adb shell cat /sdcard/u.xml > u.xml
    grep -q "$P:id/printSwitch" u.xml && break
    adb shell input swipe 500 1800 500 700 400; sleep 2
  done
  grep -q "$P:id/printSwitch" u.xml || { echo "card not found"; grep -oE '(text|resource-id)="[^"]+"' u.xml; }
  N=$((N+1)); adb exec-out screencap -p > card$N.png
  python3 - <<'P'
import xml.etree.ElementTree as E
for n in E.parse('u.xml').iter('node'):
    i=n.get('resource-id','')
    if i.endswith(('printState','printSwitch')): print('  ',i.split('/')[-1],repr(n.get('text')),'checked='+n.get('checked'))
P
}
open() { adb shell am start -W -n $P/.MainActivity >/dev/null; }
away() { adb shell am start -W -a android.settings.ACTION_PRINT_SETTINGS >/dev/null; sleep 3; }
back() { adb shell input keyevent BACK; }
echo "== fresh install"; open; state
adb exec-out screencap -p > top.png
echo "menu buttons: $(grep -c "More options" u.xml)"
echo "== system print settings screen"; away; adb shell uiautomator dump /sdcard/s.xml >/dev/null; adb shell cat /sdcard/s.xml | grep -oE 'text="[^"]+"'
echo "== turned off while away, then return"; adb shell settings put secure disabled_print_services $S; back; state
echo "== enabled list / disabled list"; adb shell settings get secure enabled_print_services; adb shell settings get secure disabled_print_services
echo "== turned on while away, then return"; away; adb shell settings delete secure disabled_print_services; back; state
echo "== crashes"; adb logcat -d | grep -E "FATAL EXCEPTION|SecurityException.*print_services" || echo none
