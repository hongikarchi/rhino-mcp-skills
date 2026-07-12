# clean-similar-objects :: DIAGNOSE (non-destructive, REPORT-ONLY v1)
# Finds duplicate / near-identical NON-CURVE objects in the current selection: Breps,
# Extrusions, Meshes, and block instances (InstanceReference). Type-agnostic — a Brep and an
# Extrusion of the same shape are matched (an Extrusion is compared via .ToBrep()).
# REPORT ONLY: deletes/creates nothing. Stashes a plan in sc.sticky["simobj_plan"] for a
# future v2 apply (delete coincident dups; boolean-split partial overlaps — see plan).
import scriptcontext as sc, Rhino, Rhino.Geometry as rg
from collections import defaultdict

# ---- params ----
REL = 1.0e-4          # relative tolerance for volume / area / bbox-extent equality
tol = sc.doc.ModelAbsoluteTolerance
CEN_TOL = max(tol, 10.0*tol)   # centroid coincidence band (paste-in-place)

objs = list(sc.doc.Objects.GetSelectedObjects(False, False))

def approx(a, b):
    if a is None or b is None: return False
    m = max(abs(a), abs(b), 1e-12)
    return abs(a-b) <= REL*m

def brep_of(g):
    if isinstance(g, rg.Brep): return g
    if isinstance(g, rg.Extrusion):
        try: return g.ToBrep()
        except: return None
    return None

def bbfp(bb):
    ext = tuple(sorted([bb.Max.X-bb.Min.X, bb.Max.Y-bb.Min.Y, bb.Max.Z-bb.Min.Z]))
    cen = rg.Point3d((bb.Min.X+bb.Max.X)*0.5, (bb.Min.Y+bb.Max.Y)*0.5, (bb.Min.Z+bb.Max.Z)*0.5)
    return ext, cen

breps = []; meshes = []; blocks = []; skipped = 0
for o in objs:
    g = o.Geometry
    b = brep_of(g)
    if b is not None:
        # cheap fingerprint only (no mass properties — too slow at scale): topology counts +
        # bbox extents (shape/size) + bbox center (place). Coincident dups share all three.
        counts = (b.Faces.Count, b.Edges.Count, b.Vertices.Count, b.Loops.Count)
        ext, cen = bbfp(b.GetBoundingBox(False))
        breps.append({'id':str(o.Id),'counts':counts,'ext':ext,'cen':cen})
    elif isinstance(g, rg.Mesh):
        ext, cen = bbfp(g.GetBoundingBox(False))
        meshes.append({'id':str(o.Id),'vc':g.Vertices.Count,'fc':g.Faces.Count,'ext':ext,'cen':cen})
    elif isinstance(g, rg.InstanceReferenceGeometry):
        try: di = o.InstanceDefinition.Index
        except: di = -1
        try: xf = o.InstanceXform
        except: xf = None
        blocks.append({'id':str(o.Id),'def':di,'xf':xf})
    else:
        skipped += 1

def cen_near(a, b):
    if a is None or b is None: return False
    return a.DistanceTo(b) <= CEN_TOL

def cluster(items, match):
    n = len(items); parent = list(range(n))
    def find(x):
        while parent[x] != x: parent[x] = parent[parent[x]]; x = parent[x]
        return x
    for i in range(n):
        for j in range(i+1, n):
            if match(items[i], items[j]):
                ri, rj = find(i), find(j)
                if ri != rj: parent[ri] = rj
    groups = defaultdict(list)
    for i in range(n): groups[find(i)].append(i)
    return [g for g in groups.values() if len(g) > 1]

def _fp_equal(a, b):
    if a['counts'] != b['counts']: return False
    return all(approx(x, y) for x, y in zip(a['ext'], b['ext']))

brep_coinc = cluster(breps, lambda a, b: _fp_equal(a, b) and cen_near(a['cen'], b['cen']))
brep_congr = cluster(breps, lambda a, b: _fp_equal(a, b) and not cen_near(a['cen'], b['cen']))

def _mesh_equal(a, b):
    if a['vc'] != b['vc'] or a['fc'] != b['fc']: return False
    return all(approx(x, y) for x, y in zip(a['ext'], b['ext']))
mesh_coinc = cluster(meshes, lambda a, b: _mesh_equal(a, b) and cen_near(a['cen'], b['cen']))

# blocks: same definition + same instance transform (stacked / paste-in-place). Prefilter by def.
block_coinc = []
byd = defaultdict(list)
for i, bk in enumerate(blocks):
    if bk['def'] >= 0 and bk['xf'] is not None: byd[bk['def']].append(i)
for di, idxs in byd.items():
    if len(idxs) < 2: continue
    sub = [blocks[i] for i in idxs]
    for c in cluster(sub, lambda a, b: a['xf'].Equals(b['xf'])):
        block_coinc.append([idxs[k] for k in c])

def removable(clusters):
    return sum(len(c) - 1 for c in clusters)   # keep 1 per cluster

plan = {
    'brep_coincident':  [[breps[i]['id']  for i in c] for c in brep_coinc],
    'mesh_coincident':  [[meshes[i]['id'] for i in c] for c in mesh_coinc],
    'block_coincident': [[blocks[i]['id'] for i in c] for c in block_coinc],
    'brep_congruent':   [[breps[i]['id']  for i in c] for c in brep_congr],
}
sc.sticky["simobj_plan"] = plan

print("=== clean-similar-objects DIAGNOSE (report-only v1) ===")
print("selected -> breps/extrusions:", len(breps), "meshes:", len(meshes),
      "blocks:", len(blocks), "| skipped(other):", skipped)
print("--- COINCIDENT duplicates (same shape + same place -> keep 1) ---")
print("  brep  groups:", len(brep_coinc),  "removable:", removable(brep_coinc))
print("  mesh  groups:", len(mesh_coinc),  "removable:", removable(mesh_coinc))
print("  block groups:", len(block_coinc), "removable:", removable(block_coinc))
print("--- CONGRUENT (same shape/size, DIFFERENT place -> review; may be intentional copies) ---")
print("  brep groups:", len(brep_congr), "| objects involved:", sum(len(c) for c in brep_congr))
print("REPORT ONLY - nothing changed. v2 will offer to delete coincident dups after confirm,")
print("and to boolean-split partial-overlap solids into 3 chunks (see plan).")
