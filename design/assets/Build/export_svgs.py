#!/usr/bin/env python3
"""Export the Regency Lavender profile images as standalone, animated SVG files.

Each image is drawn by components/bundle.js (window.Regency) in headless Chromium,
then made safe for a GitHub README: CSS variables are replaced by the theme's hex
values, and the fonts it uses are subset to its own characters and embedded, so the
SVG needs nothing from the network (an <img> SVG cannot load web fonts).

  pip install playwright fonttools brotli && python -m playwright install chromium
  python export_svgs.py --ds path/to/project --out profile-assets [--data data.json] [--only 05-numbers,06-garden]

--ds   the design system's project/ folder (tokens.css, fonts/, components/bundle.js)
--data optional JSON from fetch_contributions.py: {"numbers": {...}, "days": [...]}
"""
import argparse, asyncio, base64, io, json, os, re
from fontTools import subset
from fontTools.ttLib import TTFont
from playwright.async_api import async_playwright

IMAGES = [  # file stem, JS call, quill-writing (text id, path id, quill id, begin, dur)
    ("01-header", "Regency.header()", ("hname", "hnmpath", "hquill", 2, 3)),
    ("02-intro", "Regency.intro()", None),
    ("03-projects", "Regency.projects()", None),
    ("04-toolkit", "Regency.toolkit()", None),
    ("05-numbers", "Regency.numbers(DATA.numbers)", None),
    ("06-garden", "Regency.garden(DATA.days)", None),
    ("07-email-button", "Regency.button('email')", None),
    ("07-linkedin-button", "Regency.button('linkedin')", None),
    ("08-signoff", "Regency.signoff()", ("ssig", "ssgpath", "squill", 0.8, 2.2)),
]
FAMILY_KEYS = ["display", "script", "text", "fell", "fellsc", "masthead"]


def font_table(ds):
    tokens = json.load(open(os.path.join(ds, "tokens.json")))
    return tokens["type"]["fonts"], tokens


def subset_font(path, chars):
    f = TTFont(path)
    opts = subset.Options()
    opts.flavor = "woff"
    opts.layout_features = ["*"]
    s = subset.Subsetter(opts)
    s.populate(text=chars)
    s.subset(f)
    buf = io.BytesIO()
    f.flavor = "woff"
    f.save(buf)
    return base64.b64encode(buf.getvalue()).decode()


async def main(a):
    ds = os.path.abspath(a.ds)
    fonts, tokens = font_table(ds)
    color_names = [t["name"] for t in tokens["color"]["tokens"]] + [t["name"] for t in tokens.get("shadow", {}).get("tokens", [])]
    data = json.load(open(a.data)) if a.data else {}
    css = open(os.path.join(ds, "tokens.css")).read()
    class_rules = "\n".join(l for l in css.splitlines() if l.startswith("."))
    only = set(a.only.split(",")) if a.only else None
    os.makedirs(a.out, exist_ok=True)
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=a.chrome) if a.chrome else await p.chromium.launch()
        for theme in ("light", "dark"):
            for stem, call, quill in IMAGES:
                if only and stem not in only:
                    continue
                html = (f'<!doctype html><html data-theme="{theme}"><head><meta charset="utf-8">'
                        f'<link rel="stylesheet" href="file://{ds}/tokens.css">'
                        f'<script src="file://{ds}/components/bundle.js"></script></head>'
                        f'<body><div id="root"></div></body></html>')
                tmp = f"/tmp/regency_{stem}_{theme}.html"
                open(tmp, "w").write(html)
                pg = await b.new_page(viewport={"width": 900, "height": 900})
                await pg.goto("file://" + tmp)
                await pg.evaluate("document.fonts.ready")
                js = ("(D)=>{window.DATA=D;var root=document.getElementById('root');root.innerHTML=" + call + ";"
                      + (f"Regency.writeOn(root,'{quill[0]}','{quill[1]}','{quill[2]}',{{begin:{quill[3]},dur:{quill[4]}}});" if quill else "")
                      + "var cs=getComputedStyle(document.documentElement),v={};"
                      + "NAMES.forEach(function(n){v[n]=cs.getPropertyValue('--'+n).trim();});"
                      + "return {svg:root.querySelector('svg').outerHTML,vars:v,text:root.textContent};}").replace(
                    "NAMES", json.dumps(color_names + ["font-" + k for k in FAMILY_KEYS]))
                await pg.evaluate("document.fonts.ready")
                res = await pg.evaluate(js, {"numbers": data.get("numbers"), "days": data.get("days")})
                await pg.close()
                svg, vars_ = res["svg"], res["vars"]
                # resolve every token variable to its value for this theme (custom props like --q1 stay)
                for n in sorted(vars_, key=len, reverse=True):
                    # values land inside style="" attributes: font stacks must use single quotes
                    svg = svg.replace(f"var(--{n})", vars_[n].replace('"', "'"))
                css_here = class_rules
                for k in FAMILY_KEYS:
                    css_here = css_here.replace(f"var(--font-{k})", vars_["font-" + k])
                # fonts: embed the faces this image names, subset to its characters
                chars = "".join(sorted(set(res["text"] + "0123456789,.·–— ")))
                faces = []
                for f in fonts:
                    if f"'{f['family']}'" in svg or f'"{f["family"]}"' in css_here and needs(f, svg, css_here):
                        b64 = subset_font(os.path.join(ds, f["file"]), chars)
                        faces.append(f'@font-face{{font-family:"{f["family"]}";src:url(data:font/woff;base64,{b64}) format("woff");'
                                     f'font-weight:{f["weight"]};font-style:{f["style"]}}}')
                vb = re.search(r'viewBox="0 0 (\d+) (\d+)"', svg)
                w, h = vb.group(1), vb.group(2)
                svg = re.sub(r'width="100%"', f'width="{w}" height="{h}"', svg, count=1)
                svg = re.sub(r' style="display:block;max-width:\d+px;margin:0 auto"', "", svg, count=1)
                svg = svg.replace("<style>", "<style>" + "".join(faces) + css_here, 1)
                out = os.path.join(a.out, f"{stem}-{theme}.svg")
                open(out, "w").write(svg)
                print(f"{out}  {os.path.getsize(out)/1024:.0f} KB")
        await b.close()


def needs(face, svg, css_here):
    """A class-based family is needed only if the SVG uses a class whose rule names it."""
    for m in re.finditer(r"\.([a-z-]+) \{[^}]*font-family: ([^;]+);", css_here):
        if f'"{face["family"]}"' in m.group(2).split(",")[0] and f'class="{m.group(1)}"' in svg:
            return True
    return False


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--ds", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--data")
    ap.add_argument("--only")
    ap.add_argument("--chrome")
    asyncio.run(main(ap.parse_args()))
