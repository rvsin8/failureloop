"""Optional font regeneration: Python fonttools[woff] and brotli.
Pin only axes already fixed at zero throughout the UI; preserve every glyph,
weight, monospace and casual axis. The original OFL font remains beside it.
"""
from pathlib import Path
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
root = Path(__file__).resolve().parent.parent
font = TTFont(root / 'app/fonts/Recursive.woff2')
font = instantiateVariableFont(font, {'slnt': 0, 'CRSV': 0}, inplace=True)
font.flavor = 'woff2'
font.save(root / 'app/fonts/Recursive-Web.woff2')

# These are the three exact MONO/CASL settings already used by the CSS.
# Keep every glyph and the full weight range; preload only the text instance.
for name, mono, casual in [('Text', 0, .15), ('Display', 0, .7), ('Mono', 1, 0)]:
    instance = instantiateVariableFont(TTFont(root / 'app/fonts/Recursive-Web.woff2'),
        {'MONO': mono, 'CASL': casual}, inplace=True)
    instance.flavor = 'woff2'
    assert instance.getBestCmap() == font.getBestCmap(), 'Every original glyph remains available'
    instance.save(root / f'app/fonts/Recursive-{name}.woff2')
