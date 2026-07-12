# clean-geometry-solids :: DIAGNOSE (non-destructive, REPORT-ONLY v1)
# Two checks on the selected polysurfaces (Breps) / extrusions:
#   (1) OPEN vs CLOSED — is a polysurface a watertight solid, an accidental "burst" (naked edges
#       that a JoinNakedEdges would close), or a genuinely-open surface (intentional)?
#   (2) EXTRUSION convertibility — is a solid a right prism that could be rebuilt as a lighter
#       Rhino.Geometry.Extrusion (constant cross-section)? Oblique/sheared prisms are flagged as
#       NOT convertible (Extrusion.Create is perpendicular-only).
# REPORT ONLY: changes nothing. Stashes sc.sticky["cleangeosol_plan"] for a future v2 apply.
import scriptcontext as sc, Rhino, Rhino.Geometry as rg, math

tol = sc.doc.ModelAbsoluteTolerance
ANG = sc.doc.ModelAngleToleranceRadians
JOIN_TOL = 1000.0 * tol     # generous gap used only to TEST whether a burst is closeable
FACE_MAX = 400              # skip extrusion analysis on very complex breps

objs = list(sc.doc.Objects.GetSelectedObjects(False, False))

def face_plane(face):
    rc = face.TryGetPlane(tol)
    return rc[1] if rc[0] else None

def naked_count(b):
    return sum(1 for e in b.Edges if e.Valence == rg.EdgeAdjacency.Naked)

def analyze_extrusion(b):
    # 'convertible' (right prism) | 'oblique' (sheared prism) | None
    F = b.Faces.Count
    if F < 3 or F > FACE_MAX: return None
    planar = []
    for fi in range(F):
        pl = face_plane(b.Faces[fi])
        if pl is not None: planar.append((fi, pl))
    if len(planar) < 2: return None
    for a in range(len(planar)):
        fa, pa = planar[a]; na = pa.Normal
        for c in range(a + 1, len(planar)):
            fc, pc = planar[c]; nc = pc.Normal
            ang = rg.Vector3d.VectorAngle(na, nc)
            if min(ang, math.pi - ang) > ANG * 3: continue      # caps must be parallel planes
            vec = pc.Origin - pa.Origin
            h = abs(vec * na)                                   # sweep height along cap normal
            if h <= tol: continue
            lateral = (vec - na * (vec * na)).Length            # sideways offset of the two caps
            is_right = lateral <= max(tol, 0.01 * h)
            capset = (fa, fc); ok = True
            for fi in range(F):
                if fi == fa or fi == fc: continue
                f = b.Faces[fi]
                n = f.NormalAt(f.Domain(0).Mid, f.Domain(1).Mid)
                if n.Length == 0: ok = False; break
                n.Unitize()
                if abs(n * na) > 0.02: ok = False; break        # side must be perpendicular to sweep
            if ok:
                return 'convertible' if is_right else 'oblique'
    return None

solids = 0; already_ext = 0; burst_fix = 0; open_intentional = 0
ext_convertible = 0; ext_oblique = 0; opens = []

for o in objs:
    g = o.Geometry
    if isinstance(g, rg.Extrusion):
        already_ext += 1
        continue
    if not isinstance(g, rg.Brep):
        continue
    b = g
    if b.IsSolid:
        solids += 1
        r = analyze_extrusion(b)
        if r == 'convertible': ext_convertible += 1
        elif r == 'oblique': ext_oblique += 1
    else:
        nk = naked_count(b)
        nlen = 0.0
        for e in b.Edges:
            if e.Valence == rg.EdgeAdjacency.Naked:
                try: nlen += e.GetLength()
                except: pass
        fixable = False
        try:
            d = b.DuplicateBrep()
            if d.JoinNakedEdges(JOIN_TOL) and (d.IsSolid or naked_count(d) < nk):
                fixable = True
        except: pass
        if fixable: burst_fix += 1
        else: open_intentional += 1
        opens.append((str(o.Id), nk, round(nlen, 3), fixable))

sc.sticky["cleangeosol_plan"] = {'open': opens, 'ext_convertible': ext_convertible, 'ext_oblique': ext_oblique}

print("=== clean-geometry-solids DIAGNOSE (report-only v1) ===")
print("closed solids:", solids, "| open breps:", len(opens), "| already Extrusion:", already_ext)
print("--- OPEN vs CLOSED ---")
print("  burst (fixable via JoinNakedEdges):", burst_fix)
print("  open (likely intentional):", open_intentional)
if opens:
    print("  e.g. (id, naked_edges, naked_len, burst_fixable):")
    for e in opens[:5]: print("   ", e)
print("--- EXTRUSION convertibility (of closed solids) ---")
print("  convertible to Extrusion (right prism):", ext_convertible)
print("  prism but OBLIQUE (Extrusion.Create can't rebuild; skip):", ext_oblique)
print("REPORT ONLY - nothing changed. v2: JoinNakedEdges to close bursts; rebuild right prisms as")
print("Extrusion (lighter) with volume/centroid validation before replace. See plan.")
