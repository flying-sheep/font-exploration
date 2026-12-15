#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["fonttools"]
# ///
"""Rate Unicode coverage of variable sans and mono fonts and rank sans + mono pairs.

Downloads are cached in .cache/ next to this script.
Matching: the mono is scaled so its x-height equals the sans', then its wght axis is
searched for the value whose (scaled) stem width equals the sans' stem at SANS_WGHT.
Remaining mismatch is in the other vertical proportions (cap height, ascender, descender).
"""

import html
import sys
import urllib.parse
import urllib.request
import zipfile
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType

from fontTools.pens.basePen import BasePen
from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont

CACHE = Path(__file__).parent / ".cache"
SANS_WGHT = 400
GF = "https://raw.githubusercontent.com/google/fonts/main/ofl"
GH = "https://github.com"
MONASPACE = f"{GH}/githubnext/monaspace/releases/download/v1.400/monaspace-variable-v1.400.zip"

RAW = "https://raw.githubusercontent.com"


def gf(path: str) -> tuple[str, None]:
    return f"{GF}/{path.replace('[', '%5B').replace(']', '%5D')}", None


# name: (url, member in zip or None)
MONOS = {
    "JetBrains Mono": gf("jetbrainsmono/JetBrainsMono[wght].ttf"),
    "Fira Code": gf("firacode/FiraCode[wght].ttf"),
    "Victor Mono": gf("victormono/VictorMono[wght].ttf"),
    "Maple Mono": (f"{GH}/subframe7536/maple-font/releases/download/v7.9/MapleMono-Variable.zip", "MapleMono[wght].ttf"),
    "Commit Mono": (f"{RAW}/eigilnikolajsen/commit-mono/main/src/fonts/fontlab/CommitMonoV143-VF.ttf", None),
    **{
        f"Monaspace {n}": (MONASPACE, f"Variable Fonts/Monaspace {n}/Monaspace {n} Var.ttf")
        for n in ["Neon", "Argon", "Xenon", "Radon", "Krypton"]
    },
    # additional variable monos
    "Cascadia Code": gf("cascadiacode/CascadiaCode[wght].ttf"),
    "Intel One Mono": gf("intelonemono/IntelOneMono[wght].ttf"),
    "Martian Mono": gf("martianmono/MartianMono[wdth,wght].ttf"),
    "Azeret Mono": gf("azeretmono/AzeretMono[wght].ttf"),
    "Sometype Mono": gf("sometypemono/SometypeMono[wght].ttf"),
}
SANSES = {
    "Inter": (f"{GH}/rsms/inter/releases/download/v4.1/Inter-4.1.zip", "InterVariable.ttf"),
    "IBM Plex Sans": gf("ibmplexsans/IBMPlexSans[wdth,wght].ttf"),
    "Public Sans": gf("publicsans/PublicSans[wght].ttf"),
    "Figtree": gf("figtree/Figtree[wght].ttf"),
    "Atkinson Hyperlegible Next": gf("atkinsonhyperlegiblenext/AtkinsonHyperlegibleNext[wght].ttf"),
    "DM Sans": gf("dmsans/DMSans[opsz,wght].ttf"),
    "Instrument Sans": gf("instrumentsans/InstrumentSans[wdth,wght].ttf"),
    "Work Sans": gf("worksans/WorkSans[wght].ttf"),
    "Hanken Grotesk": gf("hankengrotesk/HankenGrotesk[wght].ttf"),
    "Onest": gf("onest/Onest[wght].ttf"),
    "Golos Text": gf("golostext/GolosText[wght].ttf"),
    "Manrope": gf("manrope/Manrope[wght].ttf"),
    "Libre Franklin": gf("librefranklin/LibreFranklin[wght].ttf"),
}
# sans + mono designed together: shown only paired with each other, not in the cross comparison
UBUNTU, MONA = f"{RAW}/canonical/Ubuntu-Sans", f"{RAW}/github/mona-sans/HEAD/fonts/variable"
RECURSIVE = gf("recursive/Recursive[CASL,CRSV,MONO,slnt,wght].ttf")
FAMILY_SANSES = {
    "Geist": gf("geist/Geist[wght].ttf"),
    "Source Sans 3": gf("sourcesans3/SourceSans3[wght].ttf"),
    "Roboto": gf("roboto/Roboto[wdth,wght].ttf"),
    "Red Hat Text": gf("redhattext/RedHatText[wght].ttf"),
    "Noto Sans": gf("notosans/NotoSans[wdth,wght].ttf"),
    "Spline Sans": gf("splinesans/SplineSans[wght].ttf"),
    "Google Sans": gf("googlesans/GoogleSans[GRAD,opsz,wght].ttf"),
    "Ubuntu Sans": (f"{UBUNTU}-fonts/HEAD/fonts/variable/UbuntuSans%5Bwdth,wght%5D.ttf", None),
    "Mona Sans": (f"{MONA}/MonaSansVF%5Bwdth,opsz,wght%5D.ttf", None),
    "Recursive Sans": RECURSIVE,
}
FAMILY_MONOS = {
    "Geist Mono": gf("geistmono/GeistMono[wght].ttf"),
    "Source Code Pro": gf("sourcecodepro/SourceCodePro[wght].ttf"),
    "Roboto Mono": gf("robotomono/RobotoMono[wght].ttf"),
    "Red Hat Mono": gf("redhatmono/RedHatMono[wght].ttf"),
    "Noto Sans Mono": gf("notosansmono/NotoSansMono[wdth,wght].ttf"),
    "Spline Sans Mono": gf("splinesansmono/SplineSansMono[wght].ttf"),
    "Google Sans Code": gf("googlesanscode/GoogleSansCode[wght].ttf"),
    "Ubuntu Sans Mono": (f"{UBUNTU}-Mono-fonts/HEAD/fonts/variable/UbuntuSansMono%5Bwght%5D.ttf", None),
    "Mona Sans Mono": (f"{MONA}/MonaSansMonoVF%5Bwght%5D.ttf", None),
    "Recursive Mono": RECURSIVE,
}
FAMILIES = dict(zip(FAMILY_SANSES, FAMILY_MONOS))
# same file, sans or mono picked by axis
LOCATIONS = {"Recursive Sans": {"MONO": 0}, "Recursive Mono": {"MONO": 1}}
# HTML fallback: draws every char as a .notdef box, so missing glyphs are obvious
NOTDEF = "Adobe NotDef"
NOTDEF_SRC = (f"{RAW}/adobe-fonts/adobe-notdef/HEAD/AND-Regular.ttf", None)
TOP = 40  # pairs shown in the overall ranking

CHARSETS = {
    "Turkish": "ÇçĞğİıÖöŞşÜüÂâÎîÛû",
    "Nordic": "ÆæØøÅåÄäÖöÐðÞþÁáÉéÍíÓóÚúÝý",
    "Polish": "ĄąĆćĘęŁłŃńÓóŚśŹźŻż",
    "Cyrillic": "АБВГДЕЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯабвгдежзийклмнопрстуфхцчшщъыьэюя"
    "ЁёЄєІіЇїҐґЂђЈјЉљЊњЋћЏџЎў",
    "Vietnamese": "ĂăÂâÊêÔôƠơƯưĐđÀÁÃÈÉÌÍÒÓÕÙÚÝàáãèéìíòóõùúýĨĩŨũ"
    + "".join(map(chr, range(0x1EA0, 0x1EFA))),
    "Greek": "ΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩαβγδεζηθικλμνξοπρσςτυφχψω",
    "Math": "±×÷−≠≈≡≤≥∞∑∏√∫∂∆∇∈∉∩∪⊂⊃⊆⊇∧∨¬∀∃∅→←↔⇒⇐⇔·°′″‰∘⋅…",
}


def write_atomic(path: Path, data: bytes):
    path.with_suffix(".part").write_bytes(data)
    path.with_suffix(".part").rename(path)  # no half-written cache entries


def fetch(url: str, member: str | None) -> Path:
    """Download (and unzip) a font into the cache, return its path."""
    raw = CACHE / urllib.parse.unquote(url.rsplit("/", 1)[1])
    if not raw.exists():
        print(f"downloading {url}", file=sys.stderr)
        CACHE.mkdir(exist_ok=True)
        with urllib.request.urlopen(url) as r:
            write_atomic(raw, r.read())
    if not member:
        return raw
    if not (path := CACHE / Path(member).name).exists():  # browsers need the bare font file
        write_atomic(path, zipfile.ZipFile(raw).read(member))
    return path


class Crossings(BasePen):
    """X positions where the outline crosses the horizontal line at y."""

    def __init__(self, glyphset, y):
        super().__init__(glyphset)
        self.y, self.xs = y, []

    def _moveTo(self, p):
        self.start = self.cur = p

    def _lineTo(self, p):
        (x0, y0), (x1, y1) = self.cur, p
        if (y0 <= self.y) != (y1 <= self.y):
            self.xs.append(x0 + (self.y - y0) * (x1 - x0) / (y1 - y0))
        self.cur = p

    def _curveToOne(self, p1, p2, p3):
        p0 = self.cur
        for i in range(1, 33):
            t = i / 32
            self._lineTo(tuple(
                (1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * b + 3 * (1 - t) * t**2 * c + t**3 * d
                for a, b, c, d in zip(p0, p1, p2, p3)
            ))

    def _qCurveToOne(self, p1, p2):
        p0 = self.cur
        for i in range(1, 33):
            t = i / 32
            self._lineTo(tuple((1 - t) ** 2 * a + 2 * (1 - t) * t * b + t**2 * c for a, b, c in zip(p0, p1, p2)))

    def _closePath(self):
        if self.cur != self.start:
            self._lineTo(self.start)

    _endPath = _closePath


NO_AXES: Mapping[str, float] = MappingProxyType({})


def measure(font: TTFont, wght: float, axes: Mapping[str, float] = NO_AXES) -> dict[str, float]:
    """Vertical metrics and lowercase stem as fractions of the em, at a wght (+ other axes) location."""
    loc = {a.axisTag: a.defaultValue for a in font["fvar"].axes} | dict(axes) | {"wght": wght}
    gs = font.getGlyphSet(location=loc)
    cmap = font.getBestCmap()
    upm = font["head"].unitsPerEm

    def bounds(c):
        pen = BoundsPen(gs)
        gs[cmap[ord(c)]].draw(pen)
        return pen.bounds

    xh = bounds("x")[3]
    pen = Crossings(gs, xh / 2)  # left stem of “n” at half x-height
    gs[cmap[ord("n")]].draw(pen)
    xs = sorted(pen.xs)
    assert len(xs) >= 4 and len(xs) % 2 == 0, f"unexpected 'n' outline: {xs}"
    m = dict(xh=xh, cap=bounds("H")[3], asc=bounds("d")[3], desc=-bounds("p")[1], stem=xs[1] - xs[0])
    m = {k: v / upm for k, v in m.items()}
    m["adv"] = sum(gs[cmap[ord(c)]].width for c in "abcdefghijklmnopqrstuvwxyz") / 26 / upm
    assert 0 < m["stem"] < m["xh"] < m["cap"], m
    return m


def match(sans: dict[str, float], font: TTFont, axes: Mapping[str, float] = NO_AXES) -> dict[str, float]:
    """Find mono scale and wght so x-height and stem match the sans."""
    lo, hi = next((a.minValue, a.maxValue) for a in font["fvar"].axes if a.axisTag == "wght")
    # stem/x-height is scale-free; x-height itself can change with wght (e.g. Monaspace)
    target = sans["stem"] / sans["xh"]

    def ratio(w):
        m = measure(font, w, axes)
        return m["stem"] / m["xh"]

    if (clamped := ratio(lo) > target) or ratio(hi) < target:
        w = lo if clamped else hi
    else:
        a, b = lo, hi
        for _ in range(20):  # stem grows monotonically with wght
            w = (a + b) / 2
            a, b = (w, b) if ratio(w) < target else (a, w)
    m = measure(font, w, axes)
    scale = sans["xh"] / m["xh"]
    diffs = {k: m[k] * scale / sans[k] - 1 for k in ("cap", "asc", "desc", "stem", "adv")}
    return dict(scale=scale, wght=w, **diffs, score=sum(abs(diffs[k]) for k in ("cap", "asc", "desc", "stem")))


def gaps(cov: dict[str, list[float]], s: str, m: str) -> str:
    """Charsets the pair covers < 90 %: “no X” if absent, else “X n%”."""
    worst = {cs: min(a, b) for cs, a, b in zip(CHARSETS, cov[s], cov[m])}
    return ", ".join(f"no {cs}" if p == 0 else f"{cs} {p:.0f}%" for cs, p in worst.items() if p < 90)


def match_table(rows: list[tuple[str, str, dict[str, float]]], cov: dict[str, list[float]]):
    print("| Sans | Mono | size × | wght | cap | asc | desc | stem | adv | gaps |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for s, m, r in rows:
        pct = " | ".join(f"{r[k]:+.1%}" for k in ("cap", "asc", "desc", "stem", "adv"))
        print(f"| {s} | {m} | {r['scale']:.3f} | {r['wght']:.0f} | {pct} | {gaps(cov, s, m)} |")


SAMPLE = (
    "Call <code>adata.obs_names_make_unique()</code> before <code>sc.pp.neighbors(adata, n_pcs=50)</code>; "
    "the result lands in <code>adata.obsp[\"distances\"]</code>. Quick hamburgefonstiv HAMBURGEFONSTIV 0123456789."
)
CODE = 'def f(x: int = 0) -> dict[str, list[float]]:\n    return {"Ωμέγα": [x ** 2, x != 0, x <= 1e-3]}  # ≤ ≠ → ∑'
INTL = "Ağrı Dağı · Ærø Øresund Þingvellir · Łódź źdźbło · Съешь же ещё · Tiếng Việt · αβγ ∑∫√∞ ≤≥≠"


def fvs(name: str, wght: float) -> str:
    return ", ".join(f"'{k}' {v:.0f}" for k, v in (LOCATIONS.get(name, {}) | {"wght": wght}).items())


def write_html(
    sections: dict[str, list[tuple[str, str, dict[str, float]]]], cov: dict[str, list[float]], paths: dict[str, Path]
):
    out = Path(__file__).parent / "pairs.html"
    used = dict.fromkeys([*(n for rows in sections.values() for s, m, _ in rows for n in (s, m)), NOTDEF])
    faces = "\n".join(
        f'@font-face {{ font-family: "{n}"; src: url("{urllib.parse.quote(paths[n].relative_to(out.parent).as_posix())}"); }}' for n in used
    )
    cards, nav = [], []
    for j, (title, rows) in enumerate(sections.items()):
        cards.append(f'\n<h2 id="g{j}" style="font-family: system-ui">{html.escape(title)}</h2>')
        nav.append(f'<a class="group" href="#g{j}">{html.escape(title)}</a>')
        for i, (s, m, r) in enumerate(rows, 1):
            cards.append(card(f"g{j}-{i}", i, s, m, r, cov))
            label = f"{html.escape(s)} + {html.escape(m)}"
            nav.append(f'<a href="#g{j}-{i}" title="{label}">{i}. {label}</a>')
    out.write_text(f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="color-scheme" content="dark light">
<title>Sans + mono pairs</title>
<style>
{faces}
body {{ max-width: 52rem; margin: 2rem auto 2rem max(15rem, calc(50vw - 26rem)); padding: 0 1rem; font-size: 18px; line-height: 1.5; }}
nav {{ position: fixed; inset: 0 auto 0 0; width: 13rem; overflow-y: auto; padding: 1rem 0.5rem;
  font: 12px/1.4 system-ui; border-right: 1px solid #ccc; }}
nav a {{ display: block; padding: 0.1rem 0.3rem; color: inherit; text-decoration: none; white-space: nowrap;
  overflow: hidden; text-overflow: ellipsis; }}
nav a:hover {{ background: light-dark(#eee, #222); }}
nav a.group {{ font-weight: bold; margin-top: 0.8rem; }}
section {{ border-top: 1px solid #ccc; padding: 1rem 0; }}
h3 {{ font-size: 1.2em; margin: 0; }}
.meta {{ font-family: system-ui; font-size: 0.75em; color: #555; margin: 0; }}
pre {{ background: light-dark(#f4f4f4, #0b0b0b); padding: 0.5em; overflow-x: auto; }}
</style></head><body>
<nav>{"".join(nav)}</nav>
<h1 style="font-family: system-ui">Sans + mono pairs</h1>
<p style="font-family: system-ui">Sans at wght {SANS_WGHT}; mono scaled to equal x-height and weighted to equal stem width.
Missing glyphs show as empty boxes (Adobe NotDef fallback).</p>
{"".join(cards)}
</body></html>
""")
    print(f"\nwrote {out}", file=sys.stderr)


def card(id_: str, i: int, s: str, m: str, r: dict[str, float], cov: dict[str, list[float]]) -> str:
    mono = f"font-family: '{m}', '{NOTDEF}'; font-size: {r['scale']:.3f}em; font-variation-settings: {fvs(m, r['wght'])};"
    stats = ", ".join(f"{k} {r[k]:+.1%}" for k in ("cap", "asc", "desc", "adv"))
    return f"""
<section id="{id_}" style="font-family: '{s}', '{NOTDEF}'; font-variation-settings: {fvs(s, SANS_WGHT)};">
  <h3>{i}. {html.escape(s)} + {html.escape(m)}</h3>
  <p class="meta">mono: size × {r['scale']:.3f}, wght {r['wght']:.0f} · {stats} · gaps: {gaps(cov, s, m) or "none"}</p>
  <p>{SAMPLE.replace("<code>", f'<code style="{mono}">')}</p>
  <pre style="{mono}">{html.escape(CODE)}</pre>
  <p>{INTL}</p>
  <p style="{mono}">{INTL}</p>
</section>"""


def main():
    paths = {name: fetch(*src) for name, src in (SANSES | MONOS | FAMILY_SANSES | FAMILY_MONOS).items()}
    fonts = {name: TTFont(p) for name, p in paths.items()}

    print("## Unicode coverage (% of chars in cmap; missing listed if ≤ 10)\n")
    print("| Font | " + " | ".join(CHARSETS) + " |")
    print("|---" * (len(CHARSETS) + 1) + "|")
    cov = {}
    for name, font in fonts.items():
        cmap = font.getBestCmap()
        cov[name], cells = [], []
        for chars in CHARSETS.values():
            missing = "".join(c for c in dict.fromkeys(chars) if ord(c) not in cmap)
            cov[name].append(pct := 100 * (1 - len(missing) / len(set(chars))))
            cells.append(f"{pct:.0f}" + (f" (−{missing})" if 0 < len(missing) <= 10 else ""))
        print(f"| {name} | " + " | ".join(cells) + " |")

    rows = []
    for s in SANSES:
        sans = measure(fonts[s], SANS_WGHT)
        rows += [(s, m, match(sans, fonts[m])) for m in MONOS]
    rows.sort(key=lambda r: r[2]["score"])
    family_rows = sorted(
        (
            (s, m, match(measure(fonts[s], SANS_WGHT, LOCATIONS.get(s, {})), fonts[m], LOCATIONS.get(m, {})))
            for s, m in FAMILIES.items()
        ),
        key=lambda r: r[2]["score"],
    )

    print(f"\n## Top {TOP} pairs (sans at {SANS_WGHT})\n")
    print("Mono scaled (size ×) to equal x-height, wght chosen to equal stem (`stem` ≠ 0 means the wght axis ran out);")
    print("other columns are the remaining relative deviation. `adv` = avg lowercase advance (wider mono is normal).")
    print("`gaps` = charsets below 90 % coverage in the weaker font of the pair (empty: all ≥ 90 %). Sorted by |cap|+|asc|+|desc|+|stem|.\n")
    match_table(rows[:TOP], cov)

    print("\n## Best 3 monos per sans\n")
    match_table([r for s in dict.fromkeys(s for s, *_ in rows) for r in [r for r in rows if r[0] == s][:3]], cov)

    print("\n## Sans + mono families (designed together, not in the comparison above)\n")
    match_table(family_rows, cov)

    write_html(
        {f"Top {TOP} pairs": rows[:TOP], "Sans + mono families": family_rows},
        cov,
        paths | {NOTDEF: fetch(*NOTDEF_SRC)},
    )


if __name__ == "__main__":
    main()
