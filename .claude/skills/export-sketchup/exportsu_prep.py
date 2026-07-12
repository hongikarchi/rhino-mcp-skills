# export-sketchup :: PREP (closed-check + one-block-per-object)  [v1]
# (1) reports which selected solids are OPEN (SketchUp has no true solids — open surfaces become loose
#     faces, so the user should fix them first); (2) optionally turns each selected object into its own
#     block, which Rhino exports as a SketchUp *component*.
# Dry-run by default (report). Set SU_APPLY=True to make the blocks. Strip block/point/curve/hatch/dim
# first with the shared export-common/strip_prep.py. Export .skp is a separate run_command step (SKILL.md).
import scriptcontext as sc, System, Rhino, Rhino.Geometry as rg
import rhinoscriptsyntax as rs
try: SU_APPLY
except NameError: SU_APPLY = False

objs = list(sc.doc.Objects.GetSelectedObjects(False, False))
open_objs = []; closed = 0; other = 0
for o in objs:
    g = o.Geometry
    if isinstance(g, rg.Extrusion):
        try: solid = g.IsSolid
        except: solid = True
        if solid: closed += 1
        else: open_objs.append(str(o.Id))
    elif isinstance(g, rg.Brep):
        if g.IsSolid: closed += 1
        else: open_objs.append(str(o.Id))
    elif isinstance(g, rg.Mesh):
        if g.IsClosed: closed += 1
        else: open_objs.append(str(o.Id))
    else:
        other += 1

print("=== export-sketchup PREP", "(dry-run)" if not SU_APPLY else "(APPLY blocks)", "===")
print("selected:", len(objs), "| closed solids:", closed,
      "| OPEN (fix before SKP):", len(open_objs), "| other (curves/etc):", other)
if open_objs: print("  open e.g.:", open_objs[:5])

if SU_APPLY:
    made = failed = 0
    for o in objs:
        try:
            bb = rs.BoundingBox(o.Id)
            bp = bb[0] if bb else rg.Point3d(0, 0, 0)
            name = "su_" + str(o.Id)[:8]
            if rs.AddBlock([o.Id], bp, name, True) and rs.InsertBlock(name, bp):
                made += 1
            else:
                failed += 1
        except: failed += 1
    sc.doc.Views.Redraw()
    print("made blocks (SU components):", made, "| failed:", failed)
else:
    print("DRY-RUN. set SU_APPLY=True to turn each object into its own block (SU component).")
