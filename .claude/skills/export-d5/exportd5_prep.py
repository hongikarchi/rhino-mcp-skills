# export-d5 :: PREP (match texture mapping)  [v1]
# Finds selected objects with NO texture mapping and (D5_APPLY=True) gives them one so D5 renders
# them consistently. PRIMARY = copy the mapping from an already-mapped exemplar (set EXEMPLAR_ID);
# FALLBACK = a box BOX_SIZE^3 mapping on a shared world origin (spec default 1000). Dry-run by default.
# NOTE: D5 itself has NO scriptable command — after this, the USER clicks Sync/LiveSync in the D5 panel.
# Strip block/point/curve/hatch/dim first with the shared export-common/strip_prep.py if wanted.
import scriptcontext as sc, System, Rhino, Rhino.Geometry as rg
from Rhino.Geometry import Plane, Interval
try: D5_APPLY
except NameError: D5_APPLY = False
try: EXEMPLAR_ID
except NameError: EXEMPLAR_ID = None      # guid string of an already-mapped object to copy from
try: BOX_SIZE
except NameError: BOX_SIZE = 1000.0
CH = 1

objs = list(sc.doc.Objects.GetSelectedObjects(False, False))

def has_mapping(o):
    try:
        chs = o.GetTextureChannels()
        return chs is not None and len(chs) > 0
    except: return False

mapped = []; unmapped = []
for o in objs:
    (mapped if has_mapping(o) else unmapped).append(o)

print("=== export-d5 PREP (match mapping)", "(dry-run)" if not D5_APPLY else "(APPLY)", "===")
print("selected:", len(objs), "| already mapped:", len(mapped), "| UNmapped:", len(unmapped))

if D5_APPLY:
    tm = None; src = None
    if EXEMPLAR_ID:
        ex = sc.doc.Objects.Find(System.Guid(EXEMPLAR_ID))
        if ex:
            tm = ex.GetTextureMapping(CH)
            if tm is not None: src = "exemplar " + EXEMPLAR_ID
    if tm is None:
        h = BOX_SIZE / 2.0
        tm = Rhino.Render.TextureMapping.CreateBoxMapping(
            Plane.WorldXY, Interval(-h, h), Interval(-h, h), Interval(-h, h), True)
        src = "box %g^3 @ world origin" % BOX_SIZE
    applied = failed = 0
    for o in unmapped:
        try:
            if o.SetTextureMapping(CH, tm) >= 0:
                o.CommitChanges(); applied += 1
            else: failed += 1
        except: failed += 1
    sc.doc.Views.Redraw()
    print("applied mapping (%s) to" % src, applied, "objects | failed:", failed)
    print("NOW click Sync / LiveSync in the D5 panel — D5 has no scriptable command, this can't be automated.")
else:
    print("DRY-RUN. set D5_APPLY=True. Optional EXEMPLAR_ID='<guid>' to copy a mapped object's mapping")
    print("(primary path); else a box %g^3 mapping on the world origin is applied. Then click D5 Sync." % BOX_SIZE)
