# Sans + mono font pairing

`./fonts.py` (needs [uv](https://docs.astral.sh/uv/)) downloads variable fonts into `.cache/`, then prints:

- Unicode coverage per font (Turkish, Nordic, Polish, Cyrillic, Vietnamese, Greek, basic and advanced math symbols).
  A sans with a math companion font (IBM Plex Math, Noto Sans Math) gets that font’s glyphs counted for math.
- every standalone sans × standalone mono pair, with the sans at 400: font-size factor for the mono so x-heights match,
  `wght` so stem widths match, the remaining cap height / ascender / descender / advance deviation,
  and the charsets the pair falls short on. Shown as the overall top 40 and the best 3 monos per sans.
- the same numbers for sans + mono families designed together (Geist, Source, Roboto, Red Hat, Noto, Spline,
  Google Sans, Ubuntu, Mona, Recursive, IBM Plex, Atkinson Hyperlegible, Reddit, Chivo, Overpass, M PLUS 1, Sono).
  These are only paired within their family, not in the comparison above.
  Recursive and Sono are one file each whose `MONO` axis switches between sans and mono.

It also writes `index.html`, a specimen of the top 40 pairs and the families (prose with inline code, a code block,
a multilingual line) rendered with the cached fonts at the matched size and weight; missing glyphs show as boxes.
Open it from this directory, it loads fonts from `.cache/`.

## Considered but not variable

- **OpenMono**: 1.002 ships only static weights/widths (Iosevka-based), <https://openmono.com/>
- **Nordwand Mono**: 2.0.0 ships only static TTF/OTF, <https://tywr.github.io/Nordwand-Mono/>
- **Hack**: 3.003 ships only 4 static styles
- **Iosevka**: static only by design: OpenType variations can’t express its algebraic curves and boolean ops,
  <https://github.com/be5invis/Iosevka/issues/300>
- **Agave**: release 39 ships only Regular/Bold, <https://b.agaric.net/page/agave>
- **DM Mono / Space Mono / Fira Mono**: static only
- **Fira Sans** (and FiraGO): static only, so there’s no Fira family with a math companion (Fira Math 0.3.4);
  Fira Code is variable and in the standalone monos
