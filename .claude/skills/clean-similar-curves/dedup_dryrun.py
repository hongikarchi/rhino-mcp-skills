# clean-similar-curves :: DRY RUN (non-destructive)  [v2 - overlap-safe]
# Operates on the current Rhino selection. Builds a resolution PLAN and stashes it
# in sc.sticky["clean_plan"]. Deletes NOTHING, creates NOTHING.
#
# Why v2: GetDistancesBetweenCurves returns maxDist==0 for GENUINE partial overlaps
# (two curves that share a middle but each stick out), not just for full containment.
# The old "shorter-of-any-md<=tol-pair" rule deleted those sticking-out curves -> holes.
# v2 replaces that with a real containment test (ClosestPoint sampling, which DOES see
# stick-out) plus an interval-cover that trims overlaps instead of deleting whole curves.
#
# Tiers produced:
#   delete_safe  : originals fully covered by a KEPT-WHOLE survivor -> deleting loses nothing.
#   delete_split : trimmed sources + fragments that rely on a newly-created trim segment.
#   create       : trimmed line segments (with donor id for attribute inheritance).
#   keep         : originals kept whole (informational).
import scriptcontext as sc, Rhino, Rhino.Geometry as rg
from collections import Counter

# ---- params (edit here to override) ----
TOL_DIST = None    # None -> doc ModelAbsoluteTolerance (perp coincidence tolerance)
TOL_LEN  = None    # None -> doc ModelAbsoluteTolerance (length-equality guard, non-linear exact dups)
MARGIN   = 50.0    # bbox candidate margin (model units)
ANG_TOL  = 1e-3    # radians; collinearity test for straight curves
SAMPLES  = 24      # points sampled along a curve for the containment test
KEEP_PRIORITY = {"LineCurve":0,"ArcCurve":1,"PolylineCurve":2,"PolyCurve":3,"NurbsCurve":4}

tol = sc.doc.ModelAbsoluteTolerance
TD  = tol if TOL_DIST is None else TOL_DIST
TL  = tol if TOL_LEN  is None else TOL_LEN

objs = list(sc.doc.Objects.GetSelectedObjects(False, False))
C = []   # per curve: dict
for o in objs:
    g = o.Geometry
    if isinstance(g, rg.Curve):
        C.append({'id':str(o.Id),'g':g,'bb':g.GetBoundingBox(True),'len':g.GetLength(),
                  'type':g.GetType().Name,'lin':g.IsLinear(TD),
                  's':g.PointAtStart,'e':g.PointAtEnd})
n = len(C)
print("doc tol:", tol, "units:", sc.doc.ModelUnitSystem, "| TOL_DIST:", TD, "TOL_LEN:", TL)
print("selected curves:", n)
if n == 0:
    raise SystemExit("no curves selected")

# ---------- helpers ----------
def bbnear(a, b, m):
    return (a.Min.X-m<=b.Max.X and b.Min.X-m<=a.Max.X and
            a.Min.Y-m<=b.Max.Y and b.Min.Y-m<=a.Max.Y and
            a.Min.Z-m<=b.Max.Z and b.Min.Z-m<=a.Max.Z)

def unit(v):
    l = v.Length
    return rg.Vector3d(v.X/l, v.Y/l, v.Z/l) if l > 0 else rg.Vector3d(0,0,0)

def covered(short, long, tol, k):
    # True iff EVERY sampled point of `short` lies within tol of `long`.
    # ClosestPoint clamps to long's domain, so a point of `short` beyond long's
    # extent maps to long's endpoint -> distance = overhang > tol -> returns False.
    ps = short.DivideByCount(k, True)
    if not ps:
        ps = [short.Domain.ParameterAt(i/float(k)) for i in range(k+1)]
    for t in ps:
        p = short.PointAt(t)
        rc = long.ClosestPoint(p)
        ok = rc[0]; tp = rc[1]
        if not ok or p.DistanceTo(long.PointAt(tp)) > tol:
            return False
    return True

def arrange_plan(iv, tol):
    # iv: (lo,hi,idx). Arrangement on the shared line. Policy:
    #  - fully-contained fragments (shorter, inside another) -> DELETED, do NOT split
    #    their container (keep long whole).  [user: "짧은거 삭제, 긴선 통짜"]
    #  - genuine partial overlaps -> split at EVERY overlap boundary; keep ONE copy of
    #    the shared piece. [0-10]+[5-15] -> [0-5]+[5-10]+[10-15] (3 chunks).
    #  - abutting / standalone actives -> kept whole (no interior breakpoint).
    # Returns (keep_ids set, whole_spans merged, creates [(s0,s1,donor_idx)], del_idx list).
    m = len(iv)
    contained = [False]*m
    for a in range(m):                                   # exact-equal -> keep lowest, drop rest
        if contained[a]: continue
        for b in range(a+1, m):
            if contained[b]: continue
            if abs(iv[a][0]-iv[b][0]) <= tol and abs(iv[a][1]-iv[b][1]) <= tol:
                contained[b] = True
    for a in range(m):                                   # strict subset -> drop the shorter
        if contained[a]: continue
        la, ha = iv[a][0], iv[a][1]
        for b in range(m):
            if b == a or contained[b]: continue
            lb, hb = iv[b][0], iv[b][1]
            if la >= lb-tol and ha <= hb+tol and (ha-la) < (hb-lb)-tol:
                contained[a] = True; break
    active = [k for k in range(m) if not contained[k]]
    bps = []
    for k in active: bps += [iv[k][0], iv[k][1]]
    bps = sorted(bps); ubp = []
    for x in bps:
        if not ubp or x > ubp[-1]+tol: ubp.append(x)
    keep_ids = set(); whole_spans = []
    for k in active:
        lo, hi = iv[k][0], iv[k][1]
        if not [x for x in ubp if x > lo+tol and x < hi-tol]:   # no interior breakpoint
            keep_ids.add(iv[k][2]); whole_spans.append((lo, hi))
    whole_spans = merge_spans(whole_spans, tol)
    creates = []
    for k in range(len(ubp)-1):
        a, b = ubp[k], ubp[k+1]
        if within(a, b, whole_spans, tol): continue        # already covered by a kept-whole
        mid = (a+b)/2.0
        donor = None
        for ak in active:
            if iv[ak][0] <= mid <= iv[ak][1]: donor = iv[ak][2]; break
        if donor is None: continue                         # gap in coverage
        creates.append((a, b, donor))
    del_idx = [iv[k][2] for k in range(m) if iv[k][2] not in keep_ids]
    return keep_ids, whole_spans, creates, del_idx

def merge_spans(spans, tol):
    s = sorted(spans); m = []
    for lo, hi in s:
        if m and lo <= m[-1][1]+tol: m[-1] = (m[-1][0], max(m[-1][1], hi))
        else: m.append((lo, hi))
    return m

def within(lo, hi, spans, tol):
    for a, b in spans:
        if lo >= a-tol and hi <= b+tol: return True
    return False

# ---------- diagnosis histogram (unchanged, for tolerance sanity) ----------
gd = rg.Curve.GetDistancesBetweenCurves
best_nn = [None]*n
for i in range(n):
    for j in range(i+1, n):
        if not bbnear(C[i]['bb'], C[j]['bb'], MARGIN): continue
        try: res = gd(C[i]['g'], C[j]['g'], tol)
        except: continue
        if not res[0]: continue
        md = res[1]
        if best_nn[i] is None or md < best_nn[i]: best_nn[i] = md
        if best_nn[j] is None or md < best_nn[j]: best_nn[j] = md
def bucket(d):
    for lim, lab in [(1e-6,"0"),(1e-3,"<1e-3"),(1e-2,"<1e-2"),(1.0,"<1"),(1e2,"<100")]:
        if d < lim: return lab
    return ">=100"
nn_hist = Counter(bucket(d) for d in best_nn if d is not None)

# ---------- cluster straight collinear curves that actually OVERLAP ----------
lin_idx = [i for i in range(n) if C[i]['lin'] and C[i]['len'] > TD]
parent = {i:i for i in lin_idx}
def find(x):
    while parent[x] != x:
        parent[x] = parent[parent[x]]; x = parent[x]
    return x
def union(a, b):
    ra, rb = find(a), find(b)
    if ra != rb: parent[ra] = rb

def perp_dist(P, base, dir):
    w = P - base
    return (w - rg.Vector3d(dir.X*(w*dir), dir.Y*(w*dir), dir.Z*(w*dir))).Length

for a in range(len(lin_idx)):
    i = lin_idx[a]
    di = unit(C[i]['e'] - C[i]['s'])
    for b in range(a+1, len(lin_idx)):
        j = lin_idx[b]
        if not bbnear(C[i]['bb'], C[j]['bb'], MARGIN): continue
        dj = unit(C[j]['e'] - C[j]['s'])
        if rg.Vector3d.CrossProduct(di, dj).Length > ANG_TOL: continue          # not parallel
        if perp_dist(C[j]['s'], C[i]['s'], di) > TD: continue                    # not same line
        # projected-interval overlap on i's direction
        ti0 = 0.0; ti1 = (C[i]['e']-C[i]['s'])*di
        tj0 = (C[j]['s']-C[i]['s'])*di; tj1 = (C[j]['e']-C[i]['s'])*di
        ilo, ihi = min(ti0,ti1), max(ti0,ti1)
        jlo, jhi = min(tj0,tj1), max(tj0,tj1)
        if min(ihi,jhi) - max(ilo,jlo) > TD:                                     # real overlap
            union(i, j)

clusters = {}
for i in lin_idx:
    clusters.setdefault(find(i), []).append(i)

delete_safe = []; delete_split = []; create = []; keep = []
trimmed = 0; clusters_touched = 0
for root, members in clusters.items():
    if len(members) < 2: continue
    clusters_touched += 1
    ref = max(members, key=lambda x: C[x]['len'])
    base = C[ref]['s']; dirv = unit(C[ref]['e'] - C[ref]['s'])
    ivs = []
    for mi in members:
        t0 = (C[mi]['s']-base)*dirv; t1 = (C[mi]['e']-base)*dirv
        ivs.append((min(t0,t1), max(t0,t1), mi))
    keep_ids, kept_spans, creates, del_idx = arrange_plan(ivs, TD)
    for idx in keep_ids:
        keep.append(C[idx]['id'])
    for s0, s1, donor in creates:
        p0 = base + rg.Vector3d(dirv.X*s0, dirv.Y*s0, dirv.Z*s0)
        p1 = base + rg.Vector3d(dirv.X*s1, dirv.Y*s1, dirv.Z*s1)
        create.append({'p0':[p0.X,p0.Y,p0.Z],'p1':[p1.X,p1.Y,p1.Z],'src':C[donor]['id']})
        trimmed += 1
    interval_of = {mi:(min((C[mi]['s']-base)*dirv,(C[mi]['e']-base)*dirv),
                       max((C[mi]['s']-base)*dirv,(C[mi]['e']-base)*dirv)) for mi in members}
    for idx in del_idx:
        lo, hi = interval_of[idx]
        if within(lo, hi, kept_spans, TD): delete_safe.append(C[idx]['id'])
        else: delete_split.append(C[idx]['id'])

# ---------- non-linear exact duplicates (safe: mutual containment + equal length) ----------
nonlin = [i for i in range(n) if not (C[i]['lin'] and C[i]['len'] > TD)]
gone = set(delete_safe) | set(delete_split) | set(keep)
nl_parent = {i:i for i in nonlin}
def nlfind(x):
    while nl_parent[x] != x:
        nl_parent[x] = nl_parent[nl_parent[x]]; x = nl_parent[x]
    return x
def nlunion(a,b):
    ra,rb=nlfind(a),nlfind(b)
    if ra!=rb: nl_parent[ra]=rb
nl_partials = 0
for a in range(len(nonlin)):
    i = nonlin[a]
    for b in range(a+1, len(nonlin)):
        j = nonlin[b]
        if not bbnear(C[i]['bb'], C[j]['bb'], MARGIN): continue
        eqlen = abs(C[i]['len']-C[j]['len']) <= TL
        if eqlen and covered(C[i]['g'], C[j]['g'], TD, SAMPLES) and covered(C[j]['g'], C[i]['g'], TD, SAMPLES):
            nlunion(i, j)
        elif covered(C[i]['g'], C[j]['g'], TD, SAMPLES) or covered(C[j]['g'], C[i]['g'], TD, SAMPLES):
            nl_partials += 1   # curved partial/containment -> left untouched (not split)
nl_clusters = {}
for i in nonlin: nl_clusters.setdefault(nlfind(i), []).append(i)
for c in nl_clusters.values():
    if len(c) < 2: continue
    cs = sorted(c, key=lambda x: KEEP_PRIORITY.get(C[x]['type'], 9))
    keep.append(C[cs[0]]['id'])
    for x in cs[1:]: delete_safe.append(C[x]['id'])

# ---------- stash + report ----------
delete_safe = list(set(delete_safe)); delete_split = list(set(delete_split))
plan = {'delete_safe':delete_safe, 'delete_split':delete_split, 'create':create, 'keep':list(set(keep))}
sc.sticky["clean_plan"] = plan
sc.sticky["clean_similar_exact"]   = delete_safe          # back-compat aliases
sc.sticky["clean_similar_partial"] = delete_split

surv_safe  = n - len(delete_safe)
surv_full  = n - len(delete_safe) - len(delete_split) + len(create)
print("--- DIAGNOSIS ---")
print("nearest-neighbor maxdist histogram:", dict(nn_hist))
print("straight-collinear clusters with overlap:", clusters_touched)
print("--- TIER A: SAFE DELETES (fully covered by a kept survivor; no geometry created) ---")
print("delete_safe:", len(delete_safe))
print("--- TIER B: SPLIT (trim overlaps: delete sources + create trimmed segments) ---")
print("delete_split:", len(delete_split), "| new trimmed segments to create:", len(create))
print("curved partial/contained pairs LEFT UNTOUCHED (not split):", nl_partials)
print("--- RESULT ---")
print("survivors after Tier A only:", surv_safe)
print("survivors after Tier A+B:", surv_full, "(=", n, "-", len(delete_safe), "-", len(delete_split), "+", len(create), "created)")
print("NOTHING CHANGED YET. Stashed plan in sc.sticky['clean_plan'].")
