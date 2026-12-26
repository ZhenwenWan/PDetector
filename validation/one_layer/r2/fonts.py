"""Local CJK font support; fonts are embedded/subset, never committed as assets."""
from pathlib import Path
from copy import deepcopy
import os
import matplotlib
from fontTools.ttLib import TTFont
from ..run import ROOT

def cjk_fonts():
    cache=ROOT/'tmp/validation-r2/fonts';cache.mkdir(parents=True,exist_ok=True)
    pairs=[('Deng.ttf','DejaVuSans.ttf','Regular'),('Dengb.ttf','DejaVuSans-Bold.ttf','Bold')]
    for file,latinfile,suffix in pairs:
        target=cache/file
        scientific=(0x2212,0x207b,0x2074,0x2076,0x1d40)
        if target.exists():
            existing=TTFont(target);existing_map=existing.getBestCmap()
            ready=all(cp in existing_map for cp in scientific);existing.close()
            if ready:continue
        base=Path(os.environ.get('PDETECTOR_CJK_FONT_DIR','C:/Windows/Fonts'))/file
        if not base.exists():raise RuntimeError('Set PDETECTOR_CJK_FONT_DIR to a directory containing licensed Deng.ttf and Dengb.ttf, or adapt this font loader to installed CJK TrueType faces.')
        font=TTFont(base);latin=TTFont(Path(matplotlib.get_data_path())/'fonts/ttf'/latinfile)
        assert font['head'].unitsPerEm==latin['head'].unitsPerEm
        order=list(font.getGlyphOrder());cmap=font.getBestCmap();other=latin.getBestCmap();copied={}
        def copy_glyph(old):
            if old in copied:return copied[old]
            name='science_'+old;copied[old]=name;glyph=deepcopy(latin['glyf'][old])
            if glyph.isComposite():
                for part in glyph.components:part.glyphName=copy_glyph(part.glyphName)
            font['glyf'][name]=glyph;font['hmtx'][name]=latin['hmtx'][old];order.append(name);return name
        for cp in scientific:
            if cp in cmap:continue
            name=copy_glyph(other[cp])
            for table in font['cmap'].tables:
                if table.isUnicode():table.cmap[cp]=name
        font.setGlyphOrder(order)
        for record in font['name'].names:
            value={1:'PDetector CJK',2:suffix,4:'PDetector CJK '+suffix,6:'PDetectorCJK-'+suffix}.get(record.nameID)
            if value:record.string=value.encode(record.getEncoding())
        font.save(target)
    return cache
