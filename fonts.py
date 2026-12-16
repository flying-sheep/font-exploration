#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["fonttools", "jinja2", "rich"]
# ///
"""Rate Unicode coverage of variable sans and mono fonts and rank sans + mono pairs.

Downloads are cached in .cache/ next to this script.
Matching: the mono is scaled so its x-height equals the sans', then its wght axis is
searched for the value whose (scaled) stem width equals the sans' stem at SANS_WGHT.
Remaining mismatch is in the other vertical proportions (cap height, ascender, descender).
"""
import io
import math
import re
import shutil
import statistics
import sys
import urllib.parse
import urllib.request
import zipfile
from collections.abc import Iterator, Mapping
from pathlib import Path
from types import MappingProxyType
from typing import cast

import jinja2
from fontTools.pens.basePen import BasePen
from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont, newTable
from fontTools.ttLib.tables import otTables as ot
from fontTools.varLib.builder import (
    buildVarData,
    buildVarRegion,
    buildVarRegionList,
    buildVarStore,
)
from fontTools.varLib.models import VariationModel, normalizeValue, piecewiseLinearMap
from fontTools.varLib.varStore import VarStoreInstancer
from markupsafe import Markup, escape
from rich.console import Console
from rich.markdown import Markdown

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
    "Public Sans": gf("publicsans/PublicSans[wght].ttf"),
    "Figtree": gf("figtree/Figtree[wght].ttf"),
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
SONO = gf("sono/Sono[MONO,wght].ttf")
PLEX = f"{RAW}/IBM/plex/HEAD/packages"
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
    "IBM Plex Sans": gf("ibmplexsans/IBMPlexSans[wdth,wght].ttf"),
    "Atkinson Hyperlegible Next": gf("atkinsonhyperlegiblenext/AtkinsonHyperlegibleNext[wght].ttf"),
    "Reddit Sans": gf("redditsans/RedditSans[wght].ttf"),
    "Chivo": gf("chivo/Chivo[wght].ttf"),
    "Overpass": gf("overpass/Overpass[wght].ttf"),
    "M PLUS 1": gf("mplus1/MPLUS1[wght].ttf"),
    "Sono Sans": SONO,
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
    "IBM Plex Mono": (f"{PLEX}/plex-mono-variable/fonts/complete/ttf/IBM%20Plex%20Mono%20Var-Roman.ttf", None),
    "Atkinson Hyperlegible Mono": gf("atkinsonhyperlegiblemono/AtkinsonHyperlegibleMono[wght].ttf"),
    "Reddit Mono": gf("redditmono/RedditMono[wght].ttf"),
    "Chivo Mono": gf("chivomono/ChivoMono[wght].ttf"),
    "Overpass Mono": gf("overpassmono/OverpassMono[wght].ttf"),
    "M PLUS 1 Code": gf("mplus1code/MPLUS1Code[wght].ttf"),
    "Sono Mono": SONO,
}
FAMILIES = dict(zip(FAMILY_SANSES, FAMILY_MONOS))
# same file, sans or mono picked by axis
LOCATIONS = {
    "Recursive Sans": {"MONO": 0}, "Recursive Mono": {"MONO": 1}, "Sono Sans": {"MONO": 0}, "Sono Mono": {"MONO": 1}
}
# math companions of a sans (static, coverage only): their cmap counts towards the sans’ Math charsets
MATH_FONTS = {
    "IBM Plex Math": (f"{PLEX}/plex-math/fonts/complete/ttf/IBMPlexMath-Regular.ttf", None),
    "Noto Sans Math": gf("notosansmath/NotoSansMath-Regular.ttf"),
}
MATH = {"IBM Plex Sans": "IBM Plex Math", "Noto Sans": "Noto Sans Math"}
# HTML fallback: draws every char as a .notdef box, so missing glyphs are obvious
NOTDEF = "Adobe NotDef"
NOTDEF_SRC = (f"{RAW}/adobe-fonts/adobe-notdef/HEAD/AND-Regular.ttf", None)
TOP = 40  # pairs shown in the overall ranking
# x-height measured on a sibling: Radon is handwritten, with flicks on every flat top (~5 % above the perceptual
# x-height); Monaspace fonts share metrics, and Radon’s round letters top out where Neon’s do
XH_FROM = {"Monaspace Radon": "Monaspace Neon"}
XH_OFF_MARK = 0.01  # sxHeight deviation marked in the HTML (smaller ones are rounding)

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
    # what a math font has beyond the basics (text fonts rarely do); not counted as a gap
    "Math+": "∮∬∭∓∖∝∠∥⊥⊕⊗⊙⊢⊨⊤∴∵≅≃≪≫≺≻⊊⊈⟨⟩⌈⌉⌊⌋↦⟹⟸⟺ℕℤℚℝℂℵℏ𝔼𝒪𝟙",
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


def norm_wght(font: TTFont, wght: float) -> float:
    """wght in the normalized (post-avar) coordinates MVAR regions use."""
    ax = next(a for a in font["fvar"].axes if a.axisTag == "wght")
    v = normalizeValue(wght, (ax.minValue, ax.defaultValue, ax.maxValue))
    return piecewiseLinearMap(v, font["avar"].segments.get("wght", {})) if "avar" in font else v


def declared_xheight(font: TTFont, wght: float) -> float:
    """The x-height browsers use for font-size-adjust: OS/2 sxHeight + MVAR xhgt delta (checked in Firefox, Chromium)."""
    base = font["OS/2"].sxHeight  # ty: ignore[missing-attribute]
    if "MVAR" not in font or not (rec := next((r for r in font["MVAR"].table.ValueRecord if r.ValueTag == "xhgt"), None)):
        return base
    inst = VarStoreInstancer(font["MVAR"].table.VarStore, font["fvar"].axes, {"wght": norm_wght(font, wght)})
    return base + inst[rec.VarIdx]


def set_mvar_xhgt(font: TTFont, values: dict[float, int]):
    """Point MVAR’s xhgt record at new deltas for values (normalized wght → units), keeping the other records."""
    tags = [a.axisTag for a in font["fvar"].axes]
    if "MVAR" not in font:
        font["MVAR"] = newTable("MVAR")
        font["MVAR"].table = mvar = ot.MVAR()
        mvar.Version, mvar.Reserved, mvar.ValueRecordSize, mvar.ValueRecord = 0x00010000, 0, 8, []
        mvar.VarStore = buildVarStore(buildVarRegionList([], tags), [])
    mvar, store = font["MVAR"].table, font["MVAR"].table.VarStore
    model = VariationModel([{"wght": v} if v else {} for v in values], axisOrder=tags)
    deltas = model.getDeltas(list(values.values()), round=round)  # [0] is the default, i.e. sxHeight
    regions = store.VarRegionList.Region
    first = len(regions)
    regions += [buildVarRegion(s, tags) for s in model.supports[1:]]
    store.VarData.append(buildVarData(range(first, len(regions)), [deltas[1:]]))
    store.VarRegionList.RegionCount, store.VarDataCount = len(regions), len(store.VarData)
    rec = ot.MetricsValueRecord()
    rec.ValueTag, rec.VarIdx = "xhgt", (len(store.VarData) - 1) << 16  # an old xhgt VarData stays, unreferenced
    mvar.ValueRecord = sorted([*(r for r in mvar.ValueRecord if r.ValueTag != "xhgt"), rec], key=lambda r: r.ValueTag)
    mvar.ValueRecordCount = len(mvar.ValueRecord)


def fix_xheight(font: TTFont, path: Path, xh_font: TTFont | None = None) -> tuple[Path, float]:
    """Copy of the font whose sxHeight + MVAR xhgt match the drawn x-height along wght, for CSS font-size-adjust.

    Returns the path to serve and how far the original declared x-height was off (relative) at SANS_WGHT.
    shortcut: only the wght axis (others at default); add other axes if a font’s x-height varies with them.
    """
    upm = cast("int", font["head"].unitsPerEm)  # ty: ignore[missing-attribute]
    ax = next(a for a in font["fvar"].axes if a.axisTag == "wght")
    at = min(max(SANS_WGHT, ax.minValue), ax.maxValue)
    # outlines interpolate linearly between masters, so steps of 100 capture the curve well enough
    hundreds = range(math.ceil(ax.minValue / 100) * 100, int(ax.maxValue) + 1, 100)
    wghts = sorted({ax.minValue, ax.defaultValue, ax.maxValue, at, *hundreds})
    drawn = {w: round(measure(font, w, xh_font=xh_font)["xh"] * upm) for w in wghts}
    declared = {w: declared_xheight(font, w) for w in wghts}
    patched = path.with_stem(f"{path.stem}-xh")
    if all(round(declared[w]) == drawn[w] for w in wghts):
        patched.unlink(missing_ok=True)  # left over from a run whose measurement disagreed
        return path, 0.0
    font["OS/2"].sxHeight = drawn[ax.defaultValue]  # ty: ignore[missing-attribute]
    set_mvar_xhgt(font, {norm_wght(font, w): drawn[w] for w in wghts})
    buf = io.BytesIO()
    font.save(buf)
    write_atomic(patched, buf.getvalue())  # keep the download pristine
    return patched, declared[at] / drawn[at] - 1


class Crossings(BasePen):
    """X positions where the outline crosses the horizontal line at y."""

    def __init__(self, glyphset, y):
        super().__init__(glyphset)
        self.y, self.xs = y, []

    def _moveTo(self, pt):
        self.start = self.cur = pt

    def _lineTo(self, pt):
        (x0, y0), (x1, y1) = self.cur, pt
        if (y0 <= self.y) != (y1 <= self.y):
            self.xs.append(x0 + (self.y - y0) * (x1 - x0) / (y1 - y0))
        self.cur = pt

    def _curveToOne(self, pt1, pt2, pt3):
        p0 = self.cur
        for i in range(1, 33):
            t = i / 32
            self._lineTo(tuple(
                (1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * b + 3 * (1 - t) * t**2 * c + t**3 * d
                for a, b, c, d in zip(p0, pt1, pt2, pt3)
            ))

    def _qCurveToOne(self, pt1, pt2):
        p0 = self.cur
        for i in range(1, 33):
            t = i / 32
            self._lineTo(tuple((1 - t) ** 2 * a + 2 * (1 - t) * t * b + t**2 * c for a, b, c in zip(p0, pt1, pt2)))

    def _closePath(self):
        if self.cur != self.start:
            self._lineTo(self.start)

    _endPath = _closePath


NO_AXES: Mapping[str, float] = MappingProxyType({})


def measure(
    font: TTFont, wght: float, axes: Mapping[str, float] = NO_AXES, *, xh_font: TTFont | None = None
) -> dict[str, float]:
    """Vertical metrics and “l” stem as fractions of the em, at a wght (+ other axes) location.

    xh_font: measure the x-height on this font instead (at the same location), see XH_FROM.
    """
    loc = {a.axisTag: a.defaultValue for a in font["fvar"].axes} | dict(axes) | {"wght": wght}
    gs = font.getGlyphSet(location=loc)
    cmap = font.getBestCmap() or {}
    upm = cast("int", font["head"].unitsPerEm)  # ty: ignore[missing-attribute]

    def bounds(c: str) -> tuple[int, int, int, int]:
        pen = BoundsPen(gs)
        gs[cmap[ord(c)]].draw(pen)
        return cast("tuple[int, int, int, int]", pen.bounds)

    if xh_font:
        xh = measure(xh_font, wght, axes)["xh"] * upm
    else:  # median of flat-topped letters, robust against one odd glyph (e.g. a short “z” in Maple Mono, Sono)
        xh = statistics.median(bounds(c)[3] for c in "xzvw")
    # stem of “l” at half x-height (not “n”: Monaspace Radon’s n starts with a thin tapered stroke)
    pen = Crossings(gs, xh / 2)
    gs[cmap[ord("l")]].draw(pen)
    xs = sorted(pen.xs)
    assert len(xs) == 2, f"unexpected 'l' outline: {xs}"
    m = dict(xh=xh, cap=bounds("H")[3], asc=bounds("d")[3], desc=-bounds("p")[1], stem=xs[1] - xs[0])
    m = {k: v / upm for k, v in m.items()}
    m["adv"] = sum(gs[cmap[ord(c)]].width for c in "abcdefghijklmnopqrstuvwxyz") / 26 / upm
    assert 0 < m["stem"] < m["xh"] < m["cap"], m
    return m


def match(
    sans: dict[str, float], font: TTFont, axes: Mapping[str, float] = NO_AXES, *, xh_font: TTFont | None = None
) -> dict[str, float]:
    """Find mono scale and wght so x-height and stem match the sans."""
    lo, hi = next((a.minValue, a.maxValue) for a in font["fvar"].axes if a.axisTag == "wght")
    # stem/x-height is scale-free; x-height itself can change with wght (e.g. Monaspace)
    target = sans["stem"] / sans["xh"]

    def ratio(w):
        m = measure(font, w, axes, xh_font=xh_font)
        return m["stem"] / m["xh"]

    if (clamped := ratio(lo) > target) or ratio(hi) < target:
        w = lo if clamped else hi
    else:
        a, b = lo, hi
        for _ in range(20):  # stem grows monotonically with wght
            w = (a + b) / 2
            a, b = (w, b) if ratio(w) < target else (a, w)
    m = measure(font, w, axes, xh_font=xh_font)
    scale = sans["xh"] / m["xh"]
    diffs = {k: m[k] * scale / sans[k] - 1 for k in ("cap", "asc", "desc", "stem", "adv")}
    return dict(scale=scale, wght=w, **diffs, score=sum(abs(diffs[k]) for k in ("cap", "asc", "desc", "stem")))


def gaps(cov: dict[str, list[float]], s: str, m: str) -> str:
    """Charsets the pair covers < 90 %: “no X” if absent, else “X n%”. Math per font (sans matters more)."""
    worst = {}
    for cs, a, b in zip(CHARSETS, cov[s], cov[m]):
        if cs == "Math+":
            continue
        worst |= {f"{cs} (sans)": a, f"{cs} (mono)": b} if cs == "Math" else {cs: min(a, b)}
    return ", ".join(f"no {cs}" if p == 0 else f"{cs} {p:.0f}%" for cs, p in worst.items() if p < 90)


MATCH_HEADER = ["Sans", "Mono", "size ×", "wght", "cap", "asc", "desc", "stem", "adv", "gaps"]


def match_rows(rows: list[tuple[str, str, dict[str, float]]], cov: dict[str, list[float]]) -> list[list[str]]:
    return [
        [*(f"**{n}**" if r.get("cut") == n else n for n in (s, m)), f"{r['scale']:.3f}", f"{r['wght']:.0f}", *(f"{r[k]:+.1%}" for k in MATCH_HEADER[4:9]), gaps(cov, s, m)]
        for s, m, r in rows
    ]


TEMPLATE = jinja2.Environment(
    loader=jinja2.FileSystemLoader(Path(__file__).parent), autoescape=True, trim_blocks=True, lstrip_blocks=True
).get_template("index.html.j2")
CODE = 'def f(x: int = 0) -> dict[str, list[float]]:\n    return {"Ωμέγα": [x ** 2, x != 0, x <= 1e-3]}  # ≤ ≠ → ∑'
INTL = "Ağrı Dağı · Ærø Øresund Þingvellir · Łódź źdźbło · Съешь же ещё · Tiếng Việt · αβγ ∑∫√∞ ≤≥≠"


def fvs(name: str) -> str:
    """Non-wght axes (wght is set via font-weight, so bold etc. keep working)."""
    return ", ".join(f"'{k}' {v:.0f}" for k, v in LOCATIONS.get(name, {}).items()) or "normal"


def md_inline(text: str) -> Markup:
    """The bit of markdown section descriptions use: `code` and **bold**."""
    html = re.sub(r"`(.+?)`", r"<code>\1</code>", str(escape(text)))
    return Markup(re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html))


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower().replace("’", "")).strip("-")


def write_html(
    sections: dict[str, list[tuple[str, str, dict[str, float]]]],
    descs: dict[str, str],
    cov: dict[str, list[float]],
    paths: dict[str, Path],
    xh_off: dict[str, float],
):
    out = Path(__file__).parent / "index.html"
    used = dict.fromkeys([*(n for rows in sections.values() for s, m, _ in rows for n in (s, m, MATH.get(s)) if n), NOTDEF])
    # exactly the fonts the page uses, so a deployment of index.html + static/ ships nothing else
    static = out.parent / "static"
    shutil.rmtree(static, ignore_errors=True)
    static.mkdir()
    for n in used:
        shutil.copy(paths[n], static / paths[n].name)
    faces = {n: urllib.parse.quote(f"static/{paths[n].name}") for n in used}
    out.write_text(TEMPLATE.render(
        sections=sections, descs={k: md_inline(v) for k, v in descs.items()}, cov=cov, faces=faces, notdef=NOTDEF, sans_wght=SANS_WGHT,
        xh_off=xh_off, code=CODE, intl=INTL, fvs=fvs, math=MATH, gaps=gaps, slug=slug,
    ))
    print(f"\nwrote {out}", file=sys.stderr)


def report() -> Iterator[tuple[str, str | None, list[str], list[list[str]]]]:
    """Yield (title, description, header, rows) sections as they are ready, then write the HTML."""
    paths = {name: fetch(*src) for name, src in (SANSES | MONOS | FAMILY_SANSES | FAMILY_MONOS | MATH_FONTS).items()}
    fonts = {name: TTFont(p) for name, p in paths.items()}
    xh_off = {}
    for name in SANSES | MONOS | FAMILY_SANSES | FAMILY_MONOS:
        paths[name], off = fix_xheight(fonts[name], paths[name], fonts.get(XH_FROM.get(name, "")))
        if abs(off) >= XH_OFF_MARK:
            xh_off[name] = off

    cov, cov_rows = {}, []
    for name, font in fonts.items():
        cmap = font.getBestCmap() or {}
        math_cmap = cmap | (fonts[MATH[name]].getBestCmap() or {}) if name in MATH else cmap
        cov[name], cells = [], [f"{name} + {MATH[name]}" if name in MATH else name]
        for cs, chars in CHARSETS.items():
            missing = "".join(c for c in dict.fromkeys(chars) if ord(c) not in (math_cmap if cs.startswith("Math") else cmap))
            cov[name].append(pct := 100 * (1 - len(missing) / len(set(chars))))
            cells.append(f"{pct:.0f}" + (f" (−{missing})" if 0 < len(missing) <= 10 else ""))
        cov_rows.append(cells)
    yield "Unicode coverage (% of chars in cmap; missing listed if ≤ 10)", None, ["Font", *CHARSETS], cov_rows

    rows = []
    for s in SANSES:
        sans = measure(fonts[s], SANS_WGHT)
        rows += [(s, m, match(sans, fonts[m], xh_font=fonts.get(XH_FROM.get(m, "")))) for m in MONOS]
    rows.sort(key=lambda r: r[2]["score"])
    top_desc = (
        "Mono scaled (size ×) to equal x-height, wght chosen to equal stem (`stem` ≠ 0 means the wght axis ran out);\n"
        "other columns are the remaining relative deviation. `adv` = avg lowercase advance (wider mono is normal).\n"
        "`gaps` = charsets below 90 % coverage in the weaker font of the pair, Math per font (empty: all ≥ 90 %). "
        "Sorted by |cap|+|asc|+|desc|+|stem|."
    )
    yield (
        f"Top {TOP} pairs (sans at {SANS_WGHT})",
        top_desc,
        MATCH_HEADER,
        match_rows(rows[:TOP], cov),
    )
    best3 = [r for s in dict.fromkeys(s for s, *_ in rows) for r in [r for r in rows if r[0] == s][:3]]
    yield "Best 3 monos per sans", None, MATCH_HEADER, match_rows(best3, cov)
    listed = {n for s, m, _ in [*rows[:TOP], *best3] for n in (s, m)}
    cut = [
        (s, m, r | {"cut": name})
        for name in [*SANSES, *MONOS]
        if name not in listed
        for s, m, r in [next(row for row in rows if name in row[:2])]
    ]
    cut_desc = "Best pair of each font that is in none of the lists above; that font in **bold**."
    yield (
        "Didn’t make the cut",
        cut_desc,
        MATCH_HEADER,
        match_rows(cut, cov),
    )

    family_rows = sorted(
        (
            (s, m, match(measure(fonts[s], SANS_WGHT, LOCATIONS.get(s, {})), fonts[m], LOCATIONS.get(m, {})))
            for s, m in FAMILIES.items()
        ),
        key=lambda r: r[2]["score"],
    )
    yield (
        "Sans + mono families (designed together, not in the comparison above)",
        None,
        MATCH_HEADER,
        match_rows(family_rows, cov),
    )

    write_html(
        {f"Top {TOP} pairs": rows[:TOP], "Sans + mono families": family_rows, "Didn’t make the cut": cut},
        {f"Top {TOP} pairs": top_desc, "Didn’t make the cut": cut_desc},
        cov,
        paths | {NOTDEF: fetch(*NOTDEF_SRC)},
        xh_off,
    )


def emit(title: str, desc: str | None, header: list[str], rows: list[list[str]], *, con: Console):
    """Print a markdown section, rendered with rich on a terminal."""
    md = "\n".join([
        f"## {title}\n",
        *([f"{desc}\n"] if desc else []),
        "| " + " | ".join(header) + " |",
        "|---" * len(header) + "|",
        *("| " + " | ".join(r) + " |" for r in rows),
    ])
    if sys.stdout.isatty():
        con.print(Markdown(md))
    else:
        con.print(md + "\n", markup=False)


if __name__ == "__main__":
    con = Console()
    for section in report():
        emit(*section, con=con)
