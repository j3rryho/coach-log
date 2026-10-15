"""完整版 → 精簡版：只留指定的投影片（預設是 deck04 → deck05 的 Day 2 精簡版）。
    python3 make_deck05.py <full.pptx> <short.pptx> [slide ids, comma-separated] [--in-this-order]
"""
import re, sys, zipfile, posixpath
src, dst = sys.argv[1], sys.argv[2]
# default: deck05 (cover, feedback, tech, deploy, flow, code review, score, scope, Azure, thanks); or pass slide ids
KEEP = sys.argv[3].split(",") if len(sys.argv) > 3 else ["256", "271", "275", "276", "277", "278", "272", "273", "274", "270"]
z = zipfile.ZipFile(src)
files = {n: z.read(n) for n in z.namelist()}
pres = files['ppt/presentation.xml'].decode()
rels = files['ppt/_rels/presentation.xml.rels'].decode()
rid_target = {m.group(1): m.group(2) for m in re.finditer(r'<Relationship Id="(rId\d+)"[^>]*Target="(slides/slide\d+\.xml)"', rels)}
rid_target.update({m.group(2): m.group(1) for m in re.finditer(r'<Relationship [^>]*Target="(slides/slide\d+\.xml)"[^>]*Id="(rId\d+)"', rels)})
drop_parts = set()
for sid, rid in re.findall(r'<p:sldId id="(\d+)" r:id="(rId\d+)"/>', pres):
    if sid in KEEP:
        continue
    pres = pres.replace(f'<p:sldId id="{sid}" r:id="{rid}"/>', '').replace(f'<p14:sldId id="{sid}"/>', '')
    rels = re.sub(rf'<Relationship [^>]*Id="{rid}"[^>]*/>', '', rels)
    slide = 'ppt/' + rid_target[rid]
    drop_parts.add(slide)
    srels = slide.replace('slides/', 'slides/_rels/') + '.rels'
    if srels in files:
        drop_parts.add(srels)
        for target in re.findall(r'Target="([^"]+notesSlide\d+\.xml)"', files[srels].decode()):
            notes = posixpath.normpath(posixpath.join('ppt/slides', target))
            drop_parts.update({notes, notes.replace('notesSlides/', 'notesSlides/_rels/') + '.rels'})
pres = re.sub(r'<p14:section name="[^"]*" id="[^"]*"><p14:sldIdLst></p14:sldIdLst></p14:section>', '', pres)
if "--in-this-order" in sys.argv[4:]:
    # put the kept slides in the order given (e.g. demo first, then the slides); the sections no longer match, so drop them
    rid_of = dict(re.findall(r'<p:sldId id="(\d+)" r:id="(rId\d+)"/>', pres))
    order = ''.join(f'<p:sldId id="{sid}" r:id="{rid_of[sid]}"/>' for sid in KEEP)
    pres = re.sub(r'<p:sldIdLst>.*?</p:sldIdLst>', f'<p:sldIdLst>{order}</p:sldIdLst>', pres, flags=re.S)
    pres = re.sub(r'<p:ext uri="\{521415D9-36F7-43E2-AB2F-B90AF26B5E84\}">.*?</p:ext>', '', pres, flags=re.S)
pres = re.sub(r'<p14:section name="[^"]*" id="[^"]*"><p14:sldIdLst/></p14:section>', '', pres)
files['ppt/presentation.xml'] = pres.encode()
files['ppt/_rels/presentation.xml.rels'] = rels.encode()
for part in drop_parts:
    files.pop(part, None)
# media no remaining relationship points at
used = set()
for name, data in files.items():
    if name.endswith('.rels'):
        base = posixpath.dirname(posixpath.dirname(name))
        for target in re.findall(r'Target="([^"]+)"', data.decode()):
            used.add(posixpath.normpath(posixpath.join(base, target)))
for name in [n for n in files if n.startswith('ppt/media/') and n not in used]:
    files.pop(name)
ct = files['[Content_Types].xml'].decode()
ct = re.sub(r'<Override PartName="/([^"]+)"[^>]*/>', lambda m: m.group(0) if m.group(1) in files else '', ct)
files['[Content_Types].xml'] = ct.encode()
if 'docProps/app.xml' in files:
    files['docProps/app.xml'] = re.sub(r'<Slides>\d+</Slides>', f'<Slides>{len(KEEP)}</Slides>', files['docProps/app.xml'].decode()).encode()
with zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED) as out:
    out.writestr('[Content_Types].xml', files.pop('[Content_Types].xml'))
    for n, b in files.items():
        out.writestr(n, b)
print('wrote', dst, 'slides', len(re.findall(r'<p:sldId ', pres)), 'dropped parts', len(drop_parts))
