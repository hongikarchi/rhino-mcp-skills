# clean-similar-curves :: APPLY (destructive)  [v2 - overlap-safe]
# Applies the plan stashed by dedup_dryrun.py in sc.sticky["clean_plan"]. Set KEY:
#   KEY="exact"; exec(open(r"...\dedup_delete.py").read())   # Tier A: safe deletes only
#   KEY="split"; exec(open(r"...\dedup_delete.py").read())   # Tier B: trim overlaps (create+delete)
# Run "exact" then "split" for full resolution. "split" CREATES trimmed segments that
# inherit the donor curve's layer/color, then deletes the absorbed/trimmed originals.
import scriptcontext as sc, System, Rhino.Geometry as rg
try:
    KEY
except NameError:
    KEY = "exact"

plan = sc.sticky.get("clean_plan")
if plan is None:
    raise SystemExit("no plan stashed - run dedup_dryrun.py first")

created = deleted = failed = 0

if KEY == "split":
    # create trimmed segments first (read donor attrs BEFORE any delete)
    for cr in plan.get("create", []):
        try:
            src = sc.doc.Objects.Find(System.Guid(cr["src"]))
            attr = src.Attributes.Duplicate() if src else None
            p0 = rg.Point3d(cr["p0"][0], cr["p0"][1], cr["p0"][2])
            p1 = rg.Point3d(cr["p1"][0], cr["p1"][1], cr["p1"][2])
            ln = rg.LineCurve(p0, p1)
            gid = sc.doc.Objects.AddCurve(ln, attr) if attr else sc.doc.Objects.AddCurve(ln)
            if gid != System.Guid.Empty:
                created += 1
                sc.doc.Objects.Select(gid)   # keep new segments in the selection
        except: failed += 1
    ids = plan.get("delete_split", [])
else:
    ids = plan.get("delete_safe", [])

for s in ids:
    try:
        if sc.doc.Objects.Delete(System.Guid(s), True): deleted += 1
        else: failed += 1
    except: failed += 1

sc.doc.Views.Redraw()
print(KEY, "-> created:", created, "deleted:", deleted, "failed:", failed,
      "| remaining selected curves:", len(list(sc.doc.Objects.GetSelectedObjects(False, False))))
