"""The drawn icons (docs/design/README.md, "Drawn icons"): marks/*.svg -> Android vector drawables.

Run from anywhere: python app/packaging/icons/marks.py
The desktop PNGs in app/tailprint/assets/marks/ are the same SVGs rendered at 192 px.
"""
import re
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
DRAWABLE = HERE.parents[2] / "android/app/src/main/res/drawable"


def colour(value):
    return "#" + "".join(c * 2 for c in value[1:]) if len(value) == 4 else value


def circle(e):
    x, y, r = (float(e.get(k)) for k in ("cx", "cy", "r"))
    return f"M{x - r:g},{y:g}a{r:g},{r:g} 0 1,0 {2 * r:g},0a{r:g},{r:g} 0 1,0 {-2 * r:g},0z"


def vector(svg):
    root = ET.parse(svg).getroot()
    x, y, w, h = (float(v) for v in root.get("viewBox").split())
    out = ['<?xml version="1.0" encoding="utf-8"?>',
           f"<!-- made by app/packaging/icons/marks.py from marks/{svg.name} -->",
           '<vector xmlns:android="http://schemas.android.com/apk/res/android"',
           '    android:width="28dp" android:height="28dp"',
           f'    android:viewportWidth="{w:g}" android:viewportHeight="{h:g}">',
           f'    <group android:translateX="{-x:g}" android:translateY="{-y:g}">']
    for e in root.iter():
        tag = e.tag.split("}")[-1]
        if tag not in ("path", "circle"):
            continue
        d = e.get("d") if tag == "path" else circle(e)
        d = re.sub(r"\s+", " ", d)
        a = [f'android:pathData="{d}"']
        if e.get("fill", "#000") != "none":
            a.append(f'android:fillColor="{colour(e.get("fill", "#000"))}"')
        if e.get("stroke", "none") != "none":
            a += [f'android:strokeColor="{colour(e.get("stroke"))}"',
                  f'android:strokeWidth="{e.get("stroke-width", "1")}"',
                  'android:strokeLineCap="round"', 'android:strokeLineJoin="round"']
        out.append(f"        <path {' '.join(a)} />")
    return "\n".join(out + ["    </group>", "</vector>", ""])


if __name__ == "__main__":
    for svg in sorted((HERE / "marks").glob("*.svg")):
        (DRAWABLE / f"ic_mark_{svg.stem}.xml").write_text(vector(svg), encoding="utf-8", newline="\n")
