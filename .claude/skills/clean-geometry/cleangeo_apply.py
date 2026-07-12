# clean-geometry :: APPLY (destructive)  [v1]
# Applies ONE category of the plan stashed by cleangeo_diagnose.py. Set KEY:
#   KEY="simplify"; exec(open(r"...\cleangeo_apply.py").read())   # A: Replace simplified curves
#   KEY="tidy";     exec(open(r"...\cleangeo_apply.py").read())   # C: Replace messy->primitive
#   KEY="join";     exec(open(r"...\cleangeo_apply.py").read())   # B: JoinCurves short clusters
#   KEY="orphan";   exec(open(r"...\cleangeo_apply.py").read())   # B: delete isolated shorts (opt-in)
#   KEY="gap";      exec(open(r"...\cleangeo_apply.py").read())   # E: Fillet r=0 / trim / join corners
# Recommended order: simplify -> tidy -> join -> gap. Re-diagnose between stages for a clean plan.
import scriptcontext as sc, System, Rhino, Rhino.Geometry as rg
try: KEY
except NameError: KEY = "simplify"

SNAP_TOL = None                                   # None -> doc tol (JoinCurves tol, B)
tol  = sc.doc.ModelAbsoluteTolerance
angt = sc.doc.ModelAngleToleranceRadians
ST   = tol if SNAP_TOL is None else SNAP_TOL

plan = sc.sticky.get("cleangeo_plan")
if plan is None:
    raise SystemExit("no plan stashed - run cleangeo_diagnose.py first")

created = deleted = modified = failed = 0

def find(gid):
    return sc.doc.Objects.Find(System.Guid(gid))

if KEY == "simplify":
    geo = sc.sticky.get("cleangeo_geo_simplify", {})
    for gid in plan.get('simplify', []):
        c2 = geo.get(gid)
        if c2 is None: failed += 1; continue
        try:
            if sc.doc.Objects.Replace(System.Guid(gid), c2): modified += 1
            else: failed += 1
        except: failed += 1

elif KEY == "tidy":
    geo = sc.sticky.get("cleangeo_geo_tidy", {})
    for e in plan.get('tidy', []):
        gid = e['id']; c2 = geo.get(gid)
        if c2 is None: failed += 1; continue
        try:
            if sc.doc.Objects.Replace(System.Guid(gid), c2): modified += 1
            else: failed += 1
        except: failed += 1

elif KEY == "join":
    for cluster in plan.get('join', []):
        found = [find(g) for g in cluster]
        found = [r for r in found if r]
        if len(found) < 2: failed += 1; continue
        geos = [r.Geometry for r in found]
        try:
            res = rg.Curve.JoinCurves(geos, ST)
        except:
            res = None
        if not res: failed += 1; continue
        donor = max(found, key=lambda r: r.Geometry.GetLength())
        attr = donor.Attributes.Duplicate()
        for j in res:
            gid2 = sc.doc.Objects.AddCurve(j, attr)
            if gid2 != System.Guid.Empty: created += 1; sc.doc.Objects.Select(gid2)
        for r in found:
            if sc.doc.Objects.Delete(r.Id, True): deleted += 1

elif KEY == "orphan":
    for gid in plan.get('orphan', []):
        try:
            if sc.doc.Objects.Delete(System.Guid(gid), True): deleted += 1
            else: failed += 1
        except: failed += 1

elif KEY == "gap":
    for gp in plan.get('gap', []):
        ids = gp['ids']; pts = gp['pts']; ends = gp['ends']
        if gp.get('mode') == 'fillet' and len(ids) == 2:
            r0 = find(ids[0]); r1 = find(ids[1])
            if not r0 or not r1: failed += 1; continue
            p0 = rg.Point3d(pts[0][0], pts[0][1], pts[0][2])
            p1 = rg.Point3d(pts[1][0], pts[1][1], pts[1][2])
            try:
                res = rg.Curve.CreateFilletCurves(r0.Geometry, p0, r1.Geometry, p1,
                                                  0.0, True, True, True, tol, angt)
            except:
                res = None
            if res and len(res) > 0:
                donor = r0 if r0.Geometry.GetLength() >= r1.Geometry.GetLength() else r1
                attr = donor.Attributes.Duplicate()
                for j in res:
                    gid = sc.doc.Objects.AddCurve(j, attr)
                    if gid != System.Guid.Empty: created += 1; sc.doc.Objects.Select(gid)
                if sc.doc.Objects.Delete(r0.Id, True): deleted += 1
                if sc.doc.Objects.Delete(r1.Id, True): deleted += 1
            else:
                failed += 1
        else:
            # midpoint fallback (parallel/collinear or multi-way corner)
            cx = sum(p[0] for p in pts)/float(len(pts))
            cy = sum(p[1] for p in pts)/float(len(pts))
            cz = sum(p[2] for p in pts)/float(len(pts))
            t = rg.Point3d(cx, cy, cz)
            for k, gid in enumerate(ids):
                r = find(gid)
                if not r: failed += 1; continue
                c = r.Geometry.DuplicateCurve()
                try:
                    ok = c.SetEndPoint(t) if ends[k] == 1 else c.SetStartPoint(t)
                except:
                    ok = False
                if ok and sc.doc.Objects.Replace(System.Guid(gid), c): modified += 1
                else: failed += 1
else:
    raise SystemExit("unknown KEY: " + str(KEY) + " (use simplify|tidy|join|orphan|gap)")

sc.doc.Views.Redraw()
print(KEY, "-> created:", created, "modified:", modified, "deleted:", deleted, "failed:", failed,
      "| remaining selected curves:", len(list(sc.doc.Objects.GetSelectedObjects(False, False))))
