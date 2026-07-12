# export shared :: STRIP objects by type (dry-run default)  [v1]
# Shared by export-sketchup and export-d5. Deletes objects of chosen types before export
# (block / point / curve / hatch / dim). Ask the user which types at run time (spec: "옵션으로 물어보기").
# Set the per-type flags + STRIP_APPLY before exec; STRIP_WHOLE_DOC=True to act on the whole doc
# (default: current selection).
#   # dry-run report on selection, all types:
#   exec(open(r"...\strip_prep.py").read())
#   # apply, only blocks + dims, whole doc:
#   STRIP_BLOCK=True; STRIP_DIM=True; STRIP_POINT=False; STRIP_CURVE=False; STRIP_HATCH=False
#   STRIP_WHOLE_DOC=True; STRIP_APPLY=True; exec(open(r"...\strip_prep.py").read())
import scriptcontext as sc, Rhino, Rhino.Geometry as rg
try: STRIP_BLOCK
except NameError: STRIP_BLOCK = True
try: STRIP_POINT
except NameError: STRIP_POINT = True
try: STRIP_CURVE
except NameError: STRIP_CURVE = True
try: STRIP_HATCH
except NameError: STRIP_HATCH = True
try: STRIP_DIM
except NameError: STRIP_DIM = True
try: STRIP_APPLY
except NameError: STRIP_APPLY = False
try: STRIP_WHOLE_DOC
except NameError: STRIP_WHOLE_DOC = False

if STRIP_WHOLE_DOC:
    objs = [o for o in sc.doc.Objects if not o.IsDeleted]
else:
    objs = list(sc.doc.Objects.GetSelectedObjects(False, False))

targets = {'block':[], 'point':[], 'curve':[], 'hatch':[], 'dim':[]}
for o in objs:
    g = o.Geometry
    if isinstance(g, rg.InstanceReferenceGeometry): k = 'block'
    elif isinstance(g, rg.Point): k = 'point'
    elif isinstance(g, rg.Hatch): k = 'hatch'
    elif isinstance(g, rg.AnnotationBase): k = 'dim'   # dims, text, leaders (check before Curve)
    elif isinstance(g, rg.Curve): k = 'curve'
    else: continue
    targets[k].append(o.Id)

enabled = {'block':STRIP_BLOCK, 'point':STRIP_POINT, 'curve':STRIP_CURVE,
           'hatch':STRIP_HATCH, 'dim':STRIP_DIM}

print("=== STRIP by type", "(dry-run)" if not STRIP_APPLY else "(APPLY)",
      "| scope:", "whole doc" if STRIP_WHOLE_DOC else "selection", "===")
for k in ('block','point','curve','hatch','dim'):
    print("  %-6s count: %-6d enabled: %s" % (k, len(targets[k]), enabled[k]))

if STRIP_APPLY:
    deleted = failed = 0
    for k in ('block','point','curve','hatch','dim'):
        if not enabled[k]: continue
        for gid in targets[k]:
            try:
                if sc.doc.Objects.Delete(gid, True): deleted += 1
                else: failed += 1
            except: failed += 1
    sc.doc.Views.Redraw()
    print("deleted:", deleted, "| failed:", failed)
else:
    print("DRY-RUN. set the per-type flags + STRIP_APPLY=True to delete.")
