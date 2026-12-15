# Sans + mono font pairing

`./fonts.py` (needs [uv](https://docs.astral.sh/uv/)) downloads variable fonts into `.cache/`, then prints:

- Unicode coverage per font (Turkish, Nordic, Polish, Cyrillic, Vietnamese, Greek, math symbols)
- every sans × mono pair, with the sans at 400: font-size factor for the mono so x-heights match,
  `wght` so stem widths match, the remaining cap height / ascender / descender / advance deviation,
  and the charsets the pair falls short on. Shown as the overall top 40 and the best 3 monos per sans.

It also writes `pairs.html`, a specimen of the top 40 pairs (prose with inline code, a code block, a multilingual line)
rendered with the cached fonts at the matched size and weight. Open it from this directory, it loads fonts from `.cache/`.

The sans list covers sans + mono superfamilies (Geist, Source, Roboto, Red Hat, Noto, Spline, Google Sans, Ubuntu, Mona)
and popular standalone variable sans (Inter, IBM Plex Sans, Public Sans, Figtree, Atkinson Hyperlegible Next, …).
Recursive is one file whose `MONO` axis switches between sans and mono, so it only appears paired with itself.

## Considered but not variable

- **OpenMono**: 1.002 ships only static weights/widths (Iosevka-based), <https://openmono.com/>
- **Nordwand Mono**: 2.0.0 ships only static TTF/OTF, <https://tywr.github.io/Nordwand-Mono/>
- **Hack**: 3.003 ships only 4 static styles
- **Iosevka**: static only by design: OpenType variations can’t express its algebraic curves and boolean ops,
  <https://github.com/be5invis/Iosevka/issues/300>
- **Agave**: release 39 ships only Regular/Bold, <https://b.agaric.net/page/agave>
- **IBM Plex Mono**: static only (IBM Plex Sans is variable, the mono isn’t)
- **DM Mono / Space Mono / Fira Mono**: static only
