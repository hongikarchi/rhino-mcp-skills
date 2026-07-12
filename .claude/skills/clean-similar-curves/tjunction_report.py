# clean-similar-curves :: T-JUNCTION report (REPORT-ONLY; v2 apply deferred)
# Finds "ㅗ" T-junctions on the current selection: an ENDPOINT of one curve landing on the INTERIOR
# of another curve (not at that other curve's own endpoints), within tolerance. This is the case the
# spec asks to "split at the meeting point": v2 will split the through-curve there and re-join.
# Separate from dedup_dryrun.py (which handles COLLINEAR overlaps) — this file is additive and does
# NOT modify the validated dedup path. Changes nothing; stashes sc.sticky["tjunction_report"].
import scriptcontext as sc, Rhino, Rhino.Geometry as rg

tol = sc.doc.ModelAbsoluteTolerance
objs = list(sc.doc.Objects.GetSelectedObjects(False, False))
C = [o for o in objs if isinstance(o.Geometry, rg.Curve)]

data = []
for o in C:
    g = o.Geometry
    data.append({'id':str(o.Id), 'g':g, 's':g.PointAtStart, 'e':g.PointAtEnd, 'bb':g.GetBoundingBox(False)})

def bbnear(a, b, m):
    return (a.Min.X-m<=b.Max.X and b.Min.X-m<=a.Max.X and
            a.Min.Y-m<=b.Max.Y and b.Min.Y-m<=a.Max.Y and
            a.Min.Z-m<=b.Max.Z and b.Min.Z-m<=a.Max.Z)

M = tol * 10.0
tjuncs = []
for i, a in enumerate(data):
    for endpt in (a['s'], a['e']):
        for j, b in enumerate(data):
            if i == j: continue
            if not bbnear(a['bb'], b['bb'], M): continue     # cheap reject (O(n^2) otherwise)
            rc = b['g'].ClosestPoint(endpt)
            if not rc[0]: continue
            cp = b['g'].PointAt(rc[1])
            if endpt.DistanceTo(cp) > tol: continue          # endpoint not actually on b
            # interior only: cp must NOT be at b's own start/end
            if b['g'].PointAtStart.DistanceTo(cp) <= tol: continue
            if b['g'].PointAtEnd.DistanceTo(cp) <= tol: continue
            tjuncs.append((a['id'], b['id'], round(rc[1], 4)))

sc.sticky["tjunction_report"] = tjuncs
print("=== clean-similar-curves T-JUNCTION report (report-only) ===")
print("selected curves:", len(C))
print("T-junctions (an endpoint sitting on another curve's interior):", len(tjuncs))
for e in tjuncs[:8]:
    print("   endpoint-of:", e[0][:8], "on-interior-of:", e[1][:8], "@ param", e[2])
print("REPORT ONLY - nothing changed. v2 will split the through-curve at these points (Curve.Split)")
print("and re-join. NOTE: O(n^2) with a bbox prefilter — run on a subset if the selection is huge.")
