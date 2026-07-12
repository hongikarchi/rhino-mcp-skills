# export-cad :: PREP (flatten z=0 + arcs/lines)  [v1]
# Prepares the selected curves for a clean DWG/DXF export: (1) flatten every curve to z=0 (world XY),
# (2) convert to arcs + lines so CAD doesn't get NURBS with hundreds of control points.
# Dry-run by default (reports). Set CAD_APPLY=True to modify. DESTRUCTIVE when applied — work on a
# SaveAs copy or the current doc per the run-time choice (see SKILL.md). The DWG/DXF export itself is
# a separate run_command step (see SKILL.md).
import scriptcontext as sc, System, Rhino, Rhino.Geometry as rg
try: CAD_APPLY
except NameError: CAD_APPLY = False

tol = sc.doc.ModelAbsoluteTolerance
ang = sc.doc.ModelAngleToleranceRadians
objs = list(sc.doc.Objects.GetSelectedObjects(False, False))
curves = [o for o in objs if isinstance(o.Geometry, rg.Curve)]

nonflat = 0
for o in curves:
    bb = o.Geometry.GetBoundingBox(False)
    if abs(bb.Min.Z) > tol or abs(bb.Max.Z) > tol: nonflat += 1

print("=== export-cad PREP", "(dry-run)" if not CAD_APPLY else "(APPLY)", "===")
print("selected curves:", len(curves), "| not on z=0:", nonflat,
      "| non-curve selected (ignored):", len(objs) - len(curves))

if CAD_APPLY:
    xf = rg.Transform.PlanarProjection(rg.Plane.WorldXY)
    flattened = converted = failed = 0
    for o in curves:
        try:
            c = o.Geometry.DuplicateCurve()
            c.Transform(xf)                                   # flatten to z=0
            pc = c.ToArcsAndLines(tol, ang, 0.0, 0.0)         # arcs+lines (lines stay lines)
            newc = pc if pc else c
            if sc.doc.Objects.Replace(o.Id, newc):
                flattened += 1
                if pc: converted += 1
            else: failed += 1
        except: failed += 1
    sc.doc.Views.Redraw()
    print("flattened:", flattened, "| arc/line-converted:", converted, "| failed:", failed)
else:
    print("DRY-RUN. set CAD_APPLY=True to flatten z=0 + convert to arcs/lines.")
    print("then export via run_command, e.g.  _-Export \"C:\\out\\plan.dwg\"  with an")
    print("'R12 Lines & Arcs' or a FromIni scheme (verify the scheme-name token against the live prompt).")
