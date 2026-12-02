#!/usr/bin/env python3
"""A page for reviewing changed screens and noting what to change, in a browser.

    python3 devtools/review.py                     # screens changed since the last commit
    python3 devtools/review.py --since 9ad47ea     # ... since that commit
    python3 devtools/review.py --all               # every screen
    python3 devtools/review.py --only a,b          # just these screens, of those

Writes one self-contained page (tests/golden/failures/review.html, or
--out): each screen that differs from the approved screen at `--since`, as
it is now and as it was, with the changed pixels marked, and the words of
its scenario. Boxes come first; screens where only the hint line or the
menu bar changed come after, folded.

Notes are made on the page: a click on a screen puts a numbered pin at that
pixel (given in the 320x180 screen's own coordinates), with a note; each
screen also has a note of its own. The browser keeps them across reloads.
"Copy notes" puts them all on the clipboard as text, to paste back
("Show as text" where the clipboard is refused). It works on a phone too,
and published as an artifact.
"""

from __future__ import annotations

import argparse
import base64
import html
import json
import os
import re
import subprocess
import sys
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from pixeldeck.pixels import png  # noqa: E402
from tests.golden import frames  # noqa: E402

W, H = 320, 180
BOX_SCREENS = ("pick_", "box_", "help_", "ask_", "error_", "export_", "open_deck", "save_as", "slide_list",
               "slide_title", "frame_list", "import_image", "background_image", "preferences", "present_keys",
               "convert_to_bitmap", "jpeg_colors")


def approved_at(rev: str, name: str):
    """The approved frame of `name` at commit `rev`, or None if it had none."""
    try:
        data = subprocess.run(["git", "show", f"{rev}:tests/golden/approved/{name}.rgb.z"], cwd=ROOT,
                              capture_output=True, check=True).stdout
    except subprocess.CalledProcessError:
        return None
    return zlib.decompress(data)


def picture(rgb: bytes) -> str:
    """A frame as a PNG data URL, at 1x (the page enlarges it, pixelated)."""
    return "data:image/png;base64," + base64.b64encode(png.write_rgb(W, H, rgb, 9)).decode()


def changes(before: bytes, after: bytes) -> bytes:
    """`after`, dimmed, with every pixel that differs from `before` in magenta."""
    out = bytearray(after)
    for i in range(0, len(after), 3):
        if before[i:i + 3] != after[i:i + 3]:
            out[i:i + 3] = b"\xff\x00\xff"
        else:
            out[i:i + 3] = bytes(v // 3 for v in after[i:i + 3])
    return bytes(out)


def descriptions() -> dict:
    """Each scenario's opening comment: what the screen shows."""
    with open(os.path.join(ROOT, "tests", "golden", "scenarios.py"), encoding="utf-8") as fp:
        lines = fp.read().splitlines()
    found, name = {}, None
    for line in lines:
        m = re.match(r'@golden\("([^"]+)"\)', line)
        if m:
            name, found[m.group(1)] = m.group(1), []
            continue
        if name is None:
            continue
        stripped = line.strip()
        if stripped.startswith("def "):
            continue
        if stripped.startswith("#"):
            found[name].append(stripped.lstrip("#").strip())
        else:
            name = None
    return {k: " ".join(v) for k, v in found.items()}


NOT_BOXES = ("help_pointer", "pick_from_screen")     # their names say box; they show none


def is_box(name: str) -> bool:
    base = name[len("light_"):] if name.startswith("light_") else name
    return base.startswith(BOX_SCREENS) and base not in NOT_BOXES


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--since", default="HEAD", help="the commit whose approved screens are 'before'")
    ap.add_argument("--all", action="store_true", help="every screen, changed or not")
    ap.add_argument("--only", default="", help="just these screens, comma-separated")
    ap.add_argument("--out", default=os.path.join(ROOT, "tests", "golden", "failures", "review.html"))
    args = ap.parse_args()
    rev = subprocess.run(["git", "rev-parse", "--short", args.since], cwd=ROOT, capture_output=True,
                         text=True, check=True).stdout.strip()
    words = descriptions()
    only = {n for n in args.only.split(",") if n}
    unknown = only - set(frames.order())
    if unknown:
        ap.error(f"no such screen: {', '.join(sorted(unknown))}")
    screens = []
    for n, name in enumerate(frames.order(), start=1):
        now = frames.approved(name)
        if now is None or (only and name not in only):
            continue
        was = approved_at(rev, name)
        if was == now and not args.all:
            continue
        screens.append({
            "name": name, "number": n, "box": is_box(name), "words": words.get(name, ""),
            "now": picture(now), "was": picture(was) if was is not None else None,
            "diff": picture(changes(was, now)) if was is not None and was != now else None,
            "count": sum(1 for i in range(0, len(now), 3) if was is None or was[i:i + 3] != now[i:i + 3]),
        })
    screens.sort(key=lambda s: (not s["box"], s["number"]))
    page = PAGE.replace("__REV__", html.escape(rev)).replace("__DATA__", json.dumps(screens))
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fp:
        fp.write(page)
    boxes = sum(1 for s in screens if s["box"])
    print(f"{len(screens)} screens ({boxes} with boxes) since {rev}: {args.out}")
    return 0


PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Pixel Deck: screens to review (since __REV__)</title>
<style>
:root { --bg:#14141c; --panel:#1c1c26; --line:#34344a; --text:#d4d4de; --dim:#8a8a9c; --hot:#ffd640; --sel:#2858be; }
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--text); font:14px/1.45 system-ui, sans-serif; }
header { position:sticky; top:0; z-index:10; background:#0f0f16; border-bottom:1px solid var(--line);
         padding:8px 16px; display:flex; gap:14px; align-items:center; flex-wrap:wrap; }
header h1 { font-size:16px; margin:0 8px 0 0; }
button, select { background:#2a2a3a; color:var(--text); border:1px solid #474760; border-radius:4px;
                 padding:4px 10px; font:inherit; cursor:pointer; }
button:hover { background:#36364c; }
button.on { background:var(--sel); border-color:#4a78e0; }
#count { color:var(--dim); }
#layout { display:flex; }
nav { width:230px; flex:none; position:sticky; top:49px; height:calc(100vh - 49px); overflow:auto;
      border-right:1px solid var(--line); padding:8px 0; font-size:13px; }
nav a { display:flex; justify-content:space-between; padding:2px 14px; color:var(--text); text-decoration:none; }
nav a:hover { background:#232332; }
nav a .n { color:var(--hot); }
nav h3 { font-size:12px; color:var(--dim); margin:12px 14px 4px; text-transform:uppercase; letter-spacing:.05em; }
main { flex:1; padding:16px 24px 120px; min-width:0; }
section.screen { background:var(--panel); border:1px solid var(--line); border-radius:6px; padding:14px 16px;
                 margin:0 0 22px; }
section.screen h2 { font-size:15px; margin:0 0 4px; display:flex; gap:10px; align-items:baseline; }
section.screen h2 .num { color:var(--dim); font-weight:normal; font-size:13px; }
section.screen h2 .px { color:var(--dim); font-weight:normal; font-size:12px; margin-left:auto; }
.words { color:var(--dim); margin:0 0 10px; max-width:980px; }
.views { margin:0 0 8px; display:flex; gap:6px; }
.scroller { overflow-x:auto; max-width:100%; }
.stage { position:relative; display:block; cursor:crosshair; line-height:0; border:1px solid var(--line);
         width:calc(320px * var(--z, 3)); }
.fit .stage { width:auto; max-width:calc(320px * 3); }
.stage img { image-rendering:pixelated; display:block; width:100%; height:auto; }
.pin { position:absolute; width:18px; height:18px; margin:-9px 0 0 -9px; border-radius:50%; background:var(--hot);
       color:#000; font:bold 11px/18px system-ui; text-align:center; box-shadow:0 0 0 2px #000; pointer-events:none; }
.pin.focus { background:#ff4fd8; }
.coords { color:var(--dim); font-size:12px; height:16px; margin-top:4px; }
.notes { margin-top:10px; max-width:980px; }
.note { display:flex; gap:8px; align-items:flex-start; margin:0 0 6px; }
.note .tag { flex:none; width:96px; color:var(--hot); font-size:12px; padding-top:5px; }
.note textarea { flex:1; }
textarea { width:100%; min-height:34px; background:#101018; color:var(--text); border:1px solid #3a3a52;
           border-radius:4px; padding:5px 8px; font:inherit; resize:vertical; }
textarea:focus { outline:1px solid var(--sel); }
.note button { flex:none; }
details.rest > summary { cursor:pointer; color:var(--dim); margin:24px 0 14px; font-size:15px; }
.hint { color:var(--dim); font-size:12px; }
#jump { display:none; max-width:46vw; }
#panel { position:fixed; inset:0; background:rgba(0,0,0,.7); display:none; z-index:20; padding:16px; }
#panel.open { display:flex; flex-direction:column; gap:10px; }
#panel textarea { flex:1; font:13px/1.4 ui-monospace, monospace; }
@media (max-width: 820px) {
  nav { display:none; }
  main { padding:10px 10px 100px; }
  header { padding:8px 10px; gap:8px; }
  header h1, .hint, .zoomword { display:none; }
  #jump { display:inline-block; }
  button, select { padding:8px 12px; }
  section.screen { padding:10px; }
  .note { flex-wrap:wrap; }
  .note .tag { width:100%; padding:0; }
}
#toast { position:fixed; bottom:18px; right:18px; background:var(--sel); color:#fff; padding:8px 14px;
         border-radius:5px; opacity:0; transition:opacity .3s; }
</style></head><body>
<header>
  <h1>Screens to review</h1>
  <span id="count"></span>
  <select id="jump" aria-label="Go to a screen"></select>
  <label><span class="zoomword">Size </span><select id="zoom" aria-label="Size"><option value="fit">Fit</option><option value="2">2x</option><option value="3">3x</option><option value="4">4x</option><option value="5">5x</option></select></label>
  <button id="copy">Copy notes</button>
  <button id="show">Show as text</button>
  <button id="clear">Clear notes</button>
  <span class="hint">Click (or tap) a screen to pin a note to that pixel. B flips before/after for the screen under the pointer.</span>
</header>
<div id="panel"><div><button id="close">Close</button> <span class="hint">Select all and copy, then paste it wherever you keep your notes.</span></div><textarea id="paneltext" readonly></textarea></div>
<div id="layout"><nav id="nav"></nav><main id="main"></main></div>
<div id="toast"></div>
<script>
const SINCE = "__REV__";
const SCREENS = __DATA__;
const KEY = "pixeldeck-review-" + SINCE;
function load() { try { return JSON.parse(localStorage.getItem(KEY) || "{}"); } catch { return {}; } }
let notes = load();                                            // name -> {general, pins:[{x,y,text}]}
const views = {};                                              // name -> "now" | "was" | "diff"

function save() { try { localStorage.setItem(KEY, JSON.stringify(notes)); } catch {} updateCounts(); }
function entry(name) { return notes[name] || (notes[name] = {general: "", pins: []}); }
function noteCount(name) {
  const e = notes[name]; if (!e) return 0;
  return e.pins.filter(p => p.text.trim()).length + (e.general.trim() ? 1 : 0);
}
function el(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") e.className = v; else if (k.startsWith("on")) e[k] = v; else e.setAttribute(k, v);
  }
  for (const k of kids) e.append(k);
  return e;
}

function render() {
  const main = document.getElementById("main"), nav = document.getElementById("nav");
  main.innerHTML = ""; nav.innerHTML = "";
  const jump = document.getElementById("jump");
  jump.innerHTML = "";
  jump.append(el("option", {value: ""}, "Go to a screen..."));
  SCREENS.forEach(s => jump.append(el("option", {value: s.name}, (s.box ? "" : "(hints) ") + s.name)));
  const boxes = SCREENS.filter(s => s.box), rest = SCREENS.filter(s => !s.box);
  nav.append(el("h3", {}, `Boxes (${boxes.length})`));
  boxes.forEach(s => { nav.append(navLink(s)); main.append(screen(s)); });
  if (rest.length) {
    nav.append(el("h3", {}, `Hints, menus (${rest.length})`));
    const det = el("details", {class: "rest"}, el("summary", {}, `${rest.length} screens where only the hint line, the menu bar or a menu changed`));
    det.open = !boxes.length;                                    // nothing else to look at: open
    rest.forEach(s => { nav.append(navLink(s)); det.append(screen(s)); });
    main.append(det);
  }
  updateCounts();
}

function navLink(s) {
  const a = el("a", {href: "#" + s.name, id: "nav-" + s.name}, el("span", {}, s.name), el("span", {class: "n"}));
  a.onclick = () => { const d = document.getElementById(s.name).closest("details"); if (d) d.open = true; };
  return a;
}

function screen(s) {
  views[s.name] = views[s.name] || "now";
  const sec = el("section", {class: "screen", id: s.name});
  sec.append(el("h2", {}, el("span", {class: "num"}, String(s.number).padStart(2, "0")), s.name,
                el("span", {class: "px"}, s.was ? `${s.count} pixels changed` : "new screen")));
  if (s.words) sec.append(el("p", {class: "words"}, s.words));
  const bar = el("div", {class: "views"});
  const stage = el("div", {class: "stage"});
  const img = el("img", {width: 320, height: 180, alt: s.name});
  stage.append(img);
  const coords = el("div", {class: "coords"});
  const kinds = [["now", "After"], ["was", "Before"], ["diff", "Changes"]].filter(([k]) => s[k]);
  const buttons = {};
  function show(k) {
    views[s.name] = k; img.src = s[k];
    for (const [kk, b] of Object.entries(buttons)) b.classList.toggle("on", kk === k);
  }
  for (const [k, label] of kinds) {
    buttons[k] = el("button", {onclick: () => show(k)}, label);
    bar.append(buttons[k]);
  }
  show(views[s.name]);
  stage.onmousemove = ev => { const [x, y] = at(ev, img); coords.textContent = `x ${x}, y ${y}`; };
  stage.onmouseleave = () => { coords.textContent = ""; };
  stage.onclick = ev => {
    const [x, y] = at(ev, img);
    entry(s.name).pins.push({x, y, text: ""});
    save(); drawNotes(s, stage, list, true);
  };
  stage.dataset.name = s.name;
  stage.flip = () => show(views[s.name] === "now" && s.was ? "was" : "now");
  const list = el("div", {class: "notes"});
  sec.append(bar, el("div", {class: "scroller"}, stage), coords, list);
  drawNotes(s, stage, list, false);
  return sec;
}

function at(ev, img) {                                       // the pixel of the 320x180 screen under the pointer
  const r = img.getBoundingClientRect(), k = r.width / 320;
  return [Math.max(0, Math.min(319, Math.floor((ev.clientX - r.left) / k))),
          Math.max(0, Math.min(179, Math.floor((ev.clientY - r.top) / k)))];
}

function drawNotes(s, stage, list, focusLast) {
  stage.querySelectorAll(".pin").forEach(p => p.remove());
  list.innerHTML = "";
  const e = entry(s.name);
  e.pins.forEach((p, i) => {
    const pin = el("div", {class: "pin"}, String(i + 1));
    pin.style.left = (p.x + 0.5) / 3.2 + "%"; pin.style.top = (p.y + 0.5) / 1.8 + "%";
    stage.append(pin);
    const ta = el("textarea", {placeholder: "What should change here?"});
    ta.value = p.text;
    ta.oninput = () => { p.text = ta.value; save(); };
    ta.onfocus = () => pin.classList.add("focus");
    ta.onblur = () => pin.classList.remove("focus");
    const del = el("button", {onclick: () => { e.pins.splice(i, 1); save(); drawNotes(s, stage, list, false); }}, "Remove");
    list.append(el("div", {class: "note"}, el("span", {class: "tag"}, `${i + 1}  (${p.x}, ${p.y})`), ta, del));
    if (focusLast && i === e.pins.length - 1) setTimeout(() => ta.focus(), 0);
  });
  const g = el("textarea", {placeholder: "A note about the whole screen"});
  g.value = e.general;
  g.oninput = () => { e.general = g.value; save(); };
  list.append(el("div", {class: "note"}, el("span", {class: "tag"}, "Whole screen"), g));
}

function updateCounts() {
  let total = 0;
  for (const s of SCREENS) {
    const n = noteCount(s.name); total += n;
    const a = document.querySelector(`#nav-${s.name} .n`);
    if (a) a.textContent = n ? n : "";
  }
  const boxes = SCREENS.filter(s => s.box).length;
  document.getElementById("count").textContent =
    `${SCREENS.length} screens changed since ${SINCE} (${boxes} with boxes), ${total} notes`;
}

function asText() {
  const out = [`Notes on the screens changed since ${SINCE} (coordinates are pixels of the 320x180 screen)`, ""];
  for (const s of SCREENS) {
    const e = notes[s.name]; if (!e || !noteCount(s.name)) continue;
    out.push(`## ${s.name}`);
    if (e.general.trim()) out.push(`- whole screen: ${e.general.trim()}`);
    e.pins.forEach((p, i) => { if (p.text.trim()) out.push(`- pin ${i + 1} at (${p.x}, ${p.y}): ${p.text.trim()}`); });
    out.push("");
  }
  return out.join("\n");
}

function toast(text) {
  const t = document.getElementById("toast"); t.textContent = text; t.style.opacity = 1;
  setTimeout(() => t.style.opacity = 0, 1800);
}

function showText() {
  const ta = document.getElementById("paneltext");
  ta.value = asText();
  document.getElementById("panel").classList.add("open");
  ta.focus(); ta.select();
}
document.getElementById("copy").onclick = async () => {
  try { await navigator.clipboard.writeText(asText()); toast("Notes copied"); }
  catch { showText(); }                                      // the clipboard refused: copy them by hand
};
document.getElementById("show").onclick = showText;
document.getElementById("close").onclick = () => document.getElementById("panel").classList.remove("open");
let clearArmed = false;
document.getElementById("clear").onclick = ev => {             // twice to be sure: no confirm box in every viewer
  if (!clearArmed) {
    clearArmed = true; ev.target.textContent = "Tap again to clear";
    setTimeout(() => { clearArmed = false; ev.target.textContent = "Clear notes"; }, 3000);
    return;
  }
  clearArmed = false; ev.target.textContent = "Clear notes";
  notes = {}; save(); render();
};
function setZoom(v) {
  document.getElementById("zoom").value = v;
  document.body.classList.toggle("fit", v === "fit");
  if (v !== "fit") document.documentElement.style.setProperty("--z", v);
}
document.getElementById("zoom").onchange = ev => setZoom(ev.target.value);
setZoom(window.innerWidth < 820 ? "fit" : "3");          // a phone: the width of the screen; else 3x
document.getElementById("jump").onchange = ev => {
  const s = document.getElementById(ev.target.value);
  if (!s) return;
  const d = s.closest("details"); if (d) d.open = true;
  s.scrollIntoView({block: "start"}); ev.target.value = "";
};
document.addEventListener("keydown", ev => {
  if ((ev.key === "b" || ev.key === "B") && !(ev.target instanceof HTMLTextAreaElement)) {
    const under = document.querySelectorAll(".stage:hover")[0];
    if (under) under.flip();
  }
});
render();
</script></body></html>
"""

if __name__ == "__main__":
    sys.exit(main())
