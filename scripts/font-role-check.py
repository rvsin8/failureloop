"""Optional verification with fonttools[woff]/brotli; no application dependency."""
import json
from pathlib import Path
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
root=Path(__file__).resolve().parent.parent
base=TTFont(root/'app/fonts/Recursive-Web.woff2')
rows=[]
for name,mono,casual in [('Text',0,.15),('Display',0,.7),('Mono',1,0)]:
    path=root/f'app/fonts/Recursive-{name}.woff2'
    role=TTFont(path)
    assert role.getBestCmap()==base.getBestCmap()
    assert [(a.axisTag,a.minValue,a.maxValue) for a in role['fvar'].axes]==[('wght',300.0,1000.0)]
    expected=instantiateVariableFont(TTFont(root/'app/fonts/Recursive-Web.woff2'),{'MONO':mono,'CASL':casual,'wght':400},inplace=True)
    actual=instantiateVariableFont(role,{'wght':400},inplace=True)
    delta=max(abs(expected['hmtx'][g][0]-actual['hmtx'][g][0]) for g in expected.getGlyphOrder())
    assert delta<=1,delta
    rows.append({'role':name,'bytes':path.stat().st_size,'unicode_count':len(role.getBestCmap()),'weight_range':[300,1000],'max_advance_difference_font_units':delta,'MONO':mono,'CASL':casual})
report={'status':'passed','method':'Same preset-axis positions as existing CSS; all glyphs/weights retained. At most one font-unit instancing rounding.','roles':rows}
out=root/'docs/next-phase/checks/startup/fonts.json';out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))
