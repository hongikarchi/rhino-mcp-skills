# clean-geometry :: DIAGNOSE (non-destructive)  [v1]
# Operates on the current Rhino selection. Runs 5 checks, stashes a PLAN in
# sc.sticky["cleangeo_plan"] (+ live tidied/simplified curves in sc.sticky), prints a
# report. Deletes/creates/changes NOTHING.
#
# Checks:  A simplify  B short->join/orphan  C messy->tidy  D near-ortho(report-only)
#          E snap-gap/burst-corner
# Apply is done separately by cleangeo_apply.py with KEY in
#   simplify | tidy | join | orphan | gap        (D "ortho" is report-only in v1)
import scriptcontext as sc, Rhino, Rhino.Geometry as rg, math
from collections import Counter

# ---- params (edit here to override, or set before exec like: SHORT_LEN=2.0; exec(...)) ----
try: SHORT_LEN
except NameError: SHORT_LEN = None   # length below which a curve is "too short". None -> B skipped, histogram only. TUNE from histogram.
SIMPLIFY_DIST = None    # None -> doc ModelAbsoluteTolerance
SIMPLIFY_ANG  = None    # None -> doc ModelAngleToleranceRadians  (RADIANS!)
SNAP_TOL      = None    # None -> doc tol. endpoint coincidence + JoinCurves tol (B)
CP_MAX        = 30      # control-point count above which a curve is "messy" (C gate)
FIT_TOL       = None    # None -> doc tol. max residual when replacing messy->primitive (C)
ORTHO_ANG     = None    # None -> 2 deg. flag lines within this of an axis but not exact (D)
GAP_TOL       = None    # None -> 20*tol. endpoint near-miss upper band (E). must be > SNAP_TOL

tol  = sc.doc.ModelAbsoluteTolerance
angt = sc.doc.ModelAngleToleranceRadians
SD = tol  if SIMPLIFY_DIST is None else SIMPLIFY_DIST
SA = angt if SIMPLIFY_ANG  is None else SIMPLIFY_ANG
ST = tol  if SNAP_TOL      is None else SNAP_TOL
FT = tol  if FIT_TOL       is None else FIT_TOL
OA = math.radians(2.0) if ORTHO_ANG is None else ORTHO_ANG
GT = 20.0*tol if GAP_TOL  is None else GAP_TOL

objs = list(sc.doc.Objects.GetSelectedObjects(False, False))
C = []; skipped = 0
for o in objs:
    g = o.Geometry
    if isinstance(g, rg.Curve):
        C.append({'id':str(o.Id),'g':g,'len':g.GetLength(),'closed':g.IsClosed,
                  's':g.PointAtStart,'e':g.PointAtEnd,'lin':g.IsLinear(tol),'bb':g.GetBoundingBox(True)})
    else:
        skipped += 1
n = len(C)
print("doc tol:", tol, "angtol(rad):", round(angt,5), "units:", sc.doc.ModelUnitSystem)
print("params | SHORT_LEN:", SHORT_LEN, "CP_MAX:", CP_MAX, "SNAP_TOL:", ST, "FIT_TOL:", FT,
      "ORTHO_ANG(deg):", round(math.degrees(OA),3), "GAP_TOL:", GT)
print("selected curves:", n, "| skipped non-curve:", skipped)
if n == 0:
    raise SystemExit("no curves selected")

def unit(v):
    l = v.Length
    return rg.Vector3d(v.X/l, v.Y/l, v.Z/l) if l > 0 else rg.Vector3d(0,0,0)
def dist(a, b):
    return a.DistanceTo(b)
def max_dev(a, b, k=48):
    # max deviation of curve a from curve b, via ClosestPoint sampling.
    # Robust for CLOSED/rational curves where GetDistancesBetweenCurves returns ok=False.
    ps = a.DivideByCount(k, True)
    if not ps: return 1e18
    md = 0.0
    for t in ps:
        p = a.PointAt(t); rc = b.ClosestPoint(p)
        if not rc[0]: return 1e18
        d = p.DistanceTo(b.PointAt(rc[1]))
        if d > md: md = d
    return md

plan = {'simplify':[], 'tidy':[], 'join':[], 'orphan':[], 'gap':[], 'ortho':[], 'skipped_noncurve':skipped}
geo_simplify = {}   # guid -> simplified rg.Curve
geo_tidy     = {}   # guid -> tidied rg.Curve

# ---------- A simplify  +  C tidy (C evaluated on the simplified curve) ----------
tidy_methods = Counter()
for d in C:
    c = d['g']
    base = c
    try:
        cs = c.Simplify(rg.CurveSimplifyOptions.All, SD, SA)
    except:
        cs = None
    if cs is not None:
        plan['simplify'].append(d['id']); geo_simplify[d['id']] = cs; base = cs
    # C tidy on base
    try:
        nc = base.ToNurbsCurve(); cp = nc.Points.Count if nc else 0
    except:
        cp = 0
    if cp > CP_MAX:
        cand = None; method = None
        try:
            if base.IsLinear(FT):
                cand = rg.LineCurve(base.PointAtStart, base.PointAtEnd); method = 'line'
            elif d['closed']:
                rcC = base.TryGetCircle(FT)
                if rcC[0]:
                    cand = rg.ArcCurve(rcC[1]); method = 'circle'
                else:
                    rcE = base.TryGetEllipse(FT)
                    if rcE[0]:
                        cand = rg.NurbsCurve.CreateFromEllipse(rcE[1]); method = 'ellipse'
            if cand is None:
                rcA = base.TryGetArc(FT)
                if rcA[0]:
                    cand = rg.ArcCurve(rcA[1]); method = 'arc'
        except:
            cand = None
        if cand is not None:
            try:
                resid = max_dev(base, cand)
                ncp = cand.ToNurbsCurve().Points.Count
                if resid <= FT and ncp < cp:
                    plan['tidy'].append({'id':d['id'], 'method':method, 'resid':round(resid,6)})
                    geo_tidy[d['id']] = cand; tidy_methods[method] += 1
            except:
                pass

# ---------- length histogram (for SHORT_LEN tuning) ----------
def lbucket(L):
    for lim, lab in [(0.1,"<0.1"),(1,"<1"),(10,"<10"),(100,"<100"),(1000,"<1000")]:
        if L < lim: return lab
    return ">=1000"
len_hist = Counter(lbucket(d['len']) for d in C)

# ---------- endpoint coincidence helpers (B, D, E) ----------
def bbnear(a, b, m):
    return (a.Min.X-m<=b.Max.X and b.Min.X-m<=a.Max.X and
            a.Min.Y-m<=b.Max.Y and b.Min.Y-m<=a.Max.Y and
            a.Min.Z-m<=b.Max.Z and b.Min.Z-m<=a.Max.Z)
# endpoint list: (curve_index, end 0/1, point)
EP = []
for i, d in enumerate(C):
    EP.append((i, 0, d['s'])); EP.append((i, 1, d['e']))
def end_connected(i, pt, within):
    # True if pt coincides (within) with an endpoint of a DIFFERENT curve
    for (j, ej, p) in EP:
        if j == i: continue
        if dist(pt, p) <= within: return True
    return False

# ---------- B short -> join / orphan ----------
if SHORT_LEN is not None:
    parent = list(range(n))
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb: parent[ra] = rb
    shorts = [i for i in range(n) if C[i]['len'] < SHORT_LEN and not C[i]['closed']]
    short_set = set(shorts)
    # union edges incident to a short curve (short<->neighbor endpoint coincidence)
    for i in shorts:
        for endpt in (C[i]['s'], C[i]['e']):
            for j in range(n):
                if j == i: continue
                if not bbnear(C[i]['bb'], C[j]['bb'], ST + tol): continue
                if dist(endpt, C[j]['s']) <= ST or dist(endpt, C[j]['e']) <= ST:
                    union(i, j)
    clusters = {}
    for i in range(n):
        r = find(i)
        # only keep clusters that contain a short
        clusters.setdefault(r, []).append(i)
    for r, members in clusters.items():
        if not any(m in short_set for m in members): continue
        if len(members) >= 2:
            plan['join'].append([C[m]['id'] for m in members])
        else:
            plan['orphan'].append(C[members[0]]['id'])

# ---------- D near-orthogonal (REPORT-ONLY v1) ----------
axes = [('X', rg.Vector3d(1,0,0)), ('Y', rg.Vector3d(0,1,0))]
for i, d in enumerate(C):
    if not d['lin'] or d['closed']: continue
    dv = unit(d['e'] - d['s'])
    if dv.Length == 0: continue
    best = None
    for name, ax in axes:
        a = rg.Vector3d.VectorAngle(dv, ax)
        a = min(a, math.pi - a)
        if best is None or a < best[1]: best = (name, a)
    name, a = best
    if angt < a <= OA:
        c0 = end_connected(i, d['s'], ST); c1 = end_connected(i, d['e'], ST)
        if c0 and c1: continue                      # both ends in a network -> skip (report nothing to move)
        pin = 0 if c0 else 1                          # pin connected end; if neither, pin start
        ps, pe = d['s'], d['e']
        if pin == 0:  # move end to align with start
            pe = rg.Point3d(pe.X, ps.Y, ps.Z) if name == 'X' else rg.Point3d(ps.X, pe.Y, ps.Z)
        else:         # move start to align with end
            ps = rg.Point3d(ps.X, pe.Y, pe.Z) if name == 'X' else rg.Point3d(pe.X, ps.Y, ps.Z)
        plan['ortho'].append({'id':d['id'], 'axis':name, 'dev_deg':round(math.degrees(a),3),
                              'newp0':[ps.X,ps.Y,ps.Z], 'newp1':[pe.X,pe.Y,pe.Z], 'pin':pin})

# ---------- E snap-gap / burst corner ----------
# settled = endpoint coincident (within tol) with another endpoint -> already joined, skip
settled = [False]*len(EP)
for a in range(len(EP)):
    ia, ea, pa = EP[a]
    for b in range(len(EP)):
        if b == a: continue
        ib, eb, pb = EP[b]
        if ib == ia: continue
        if dist(pa, pb) <= tol: settled[a] = True; break
# gap pairs: MUTUAL-nearest unsettled endpoints of DIFFERENT curves, tol < dist <= GAP_TOL.
# Mutual-nearest (not all-pairs-within-band) so the FAR end of an L-corner — which is no
# endpoint's nearest neighbor — is never dragged into a false gap, at any geometry scale.
nn = {}   # a -> (b, dist)  nearest qualifying partner
for a in range(len(EP)):
    if settled[a]: continue
    ia, ea, pa = EP[a]
    best = None
    for b in range(len(EP)):
        if b == a or settled[b]: continue
        ib, eb, pb = EP[b]
        if ib == ia: continue
        dd = dist(pa, pb)
        if tol < dd <= GT and (best is None or dd < best[1]):
            best = (b, dd)
    if best is not None: nn[a] = best
paired = set()
for a, (b, dd) in nn.items():
    if a in paired or b in paired: continue
    if b in nn and nn[b][0] == a:                     # mutual nearest -> a genuine 2-curve corner
        paired.add(a); paired.add(b)
        ia = EP[a]; ib = EP[b]
        plan['gap'].append({'ids':[C[ia[0]]['id'], C[ib[0]]['id']], 'ends':[ia[1], ib[1]],
                            'pts':[[ia[2].X,ia[2].Y,ia[2].Z], [ib[2].X,ib[2].Y,ib[2].Z]],
                            'mode':'fillet', 'maxd':round(dd,6)})

# ---------- stash + report ----------
sc.sticky["cleangeo_plan"]         = plan
sc.sticky["cleangeo_geo_simplify"] = geo_simplify
sc.sticky["cleangeo_geo_tidy"]     = geo_tidy

print("--- A SIMPLIFY (Replace, lossless-ish) ---")
print("curves that simplify:", len(plan['simplify']))
print("--- C TIDY messy->primitive (Replace, <= FIT_TOL; conservative) ---")
print("tidy candidates:", len(plan['tidy']), "| by method:", dict(tidy_methods))
print("--- B SHORT curves ---")
print("length histogram (pick SHORT_LEN from the gap):", dict(len_hist))
if SHORT_LEN is None:
    print("SHORT_LEN not set -> B skipped. Re-run with e.g.  SHORT_LEN=2.0; exec(open(r'...cleangeo_diagnose.py').read())")
else:
    njoin = sum(len(g) for g in plan['join'])
    print("join clusters:", len(plan['join']), "( curves involved:", njoin, ") | orphans:", len(plan['orphan']))
print("--- D NEAR-ORTHOGONAL (report-only v1; no apply) ---")
print("flagged near-axis lines:", len(plan['ortho']),
      "| e.g.:", [(o['axis'], o['dev_deg']) for o in plan['ortho'][:5]])
print("--- E SNAP-GAP / BURST CORNER (fix via Fillet r=0 / trim / join) ---")
print("gap corners:", len(plan['gap']), "| modes:", dict(Counter(gp['mode'] for gp in plan['gap'])))
print("--- RESULT ---")
print("NOTHING CHANGED YET. Stashed plan in sc.sticky['cleangeo_plan'].")
print("apply order: KEY='simplify' -> 'tidy' -> 'join' -> 'gap'  (orphan opt-in). Re-diagnose between stages.")
