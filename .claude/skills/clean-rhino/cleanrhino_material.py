# clean-rhino :: MATERIAL (white plaster to material-less layers)  [v1]
# For every layer with NO render material, create a white matte PBR "plaster" material
# NAMED AFTER THE LAYER and assign it to the layer. Non-destructive by default (reports).
#   exec(open(r"...\cleanrhino_material.py").read())                  # dry-run report
#   MAT_APPLY=True; exec(open(r"...\cleanrhino_material.py").read())  # assign
# White plaster = PBR BaseColor white, Metallic 0, Roughness 1 (matte). PBR BaseColor maps
# most predictably to D5's albedo. Falls back to a legacy white diffuse material if PBR/RDK
# is unavailable on this build.
# (Distinct flag name from the purge script — the MCP exec scope persists globals across calls.)
import scriptcontext as sc, System, Rhino
from Rhino.Display import Color4f
try: MAT_APPLY
except NameError: MAT_APPLY = False
APPLY = MAT_APPLY

# ---------- find layers with no render material ----------
targets = []
for L in sc.doc.Layers:
    if L.IsDeleted: continue
    has_mat = (L.RenderMaterial is not None) or (L.RenderMaterialIndex != -1)
    if not has_mat:
        targets.append(L)

print("=== MATERIAL (dry-run)" if not APPLY else "=== MATERIAL (APPLY)", "===")
print("material-less layers:", len(targets), "| e.g.:", [L.FullPath for L in targets[:8]])

def make_plaster(name):
    # legacy-table PBR material (fallback path). Set BOTH the PBR BaseColor AND the legacy
    # DiffuseColor to white — a fresh Material's default DiffuseColor is gray 126, and any
    # consumer that reads the legacy diffuse would otherwise render gray.
    mat = Rhino.DocObjects.Material()
    mat.Name = name
    mat.DiffuseColor = System.Drawing.Color.White
    try:
        mat.ToPhysicallyBased()
        pbr = mat.PhysicallyBased
        pbr.BaseColor = Color4f(1.0, 1.0, 1.0, 1.0)
        pbr.Metallic = 0.0
        pbr.Roughness = 1.0
    except:
        mat.Shine = 0.0                                    # very old build w/o PBR
    return mat

def make_pbr_rendermaterial(name):
    # genuine RDK "Physically Based" render content (white matte). This is the D5-friendly path.
    # NOTE: do NOT use RenderMaterial.CreateBasicMaterial(pbr_mat) — it builds a BASIC material
    # from the legacy DiffuseColor (default gray) and DROPS the PBR channel (IsPhysicallyBased
    # comes back False, color gray). Build the PBR content directly and set the pbr-* params.
    rm = Rhino.Render.RenderContentType.NewContentFromTypeId(
        Rhino.Render.ContentUuids.PhysicallyBasedMaterialType)
    rm.BeginChange(Rhino.Render.RenderContent.ChangeContexts.Program)
    rm.SetParameter("pbr-base-color", Color4f(1.0, 1.0, 1.0, 1.0))
    rm.SetParameter("pbr-metallic", 0.0)
    rm.SetParameter("pbr-roughness", 1.0)
    rm.EndChange()
    rm.Name = name
    return rm

def assign(L):
    # preferred: genuine PBR RDK render material (white matte) -> maps to D5 albedo
    try:
        rm = make_pbr_rendermaterial(L.Name)
        sc.doc.RenderMaterials.Add(rm)
        L.RenderMaterial = rm
        if sc.doc.Layers.Modify(L, L.Index, True):
            return True
    except:
        pass
    # fallback: legacy PBR material table + index (base + diffuse both white)
    try:
        mat = make_plaster(L.Name)
        idx = sc.doc.Materials.Add(mat)
        L.RenderMaterialIndex = idx
        return bool(sc.doc.Layers.Modify(L, L.Index, True))
    except:
        return False

if APPLY:
    done = failed = 0
    for L in targets:
        if assign(L): done += 1
        else: failed += 1
    sc.doc.Views.Redraw()
    print("assigned white-plaster material (named per layer) ->", done, "layers | failed:", failed)
else:
    print("DRY-RUN. set APPLY=True to assign.")
