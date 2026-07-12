# clean-rhino :: PURGE (dry-run by default)  [v1]
# Removes UNUSED named definitions: block definitions, empty groups, empty layers.
# Non-destructive by default (reports counts). Set PURGE_APPLY=True to actually purge:
#   exec(open(r"...\cleanrhino_purge.py").read())                    # dry-run report
#   PURGE_APPLY=True; exec(open(r"...\cleanrhino_purge.py").read())  # purge
# NOTE: purge CANNOT be undone by the model table (block defs / layers). SaveSmall first.
# The spec named layer/block/group; linetypes/hatch/dimstyles/materials are left to the
# `_-Purge` command (run separately) — see SKILL.md.
# (Distinct flag name from the material script — the MCP exec scope persists globals across calls.)
import scriptcontext as sc, Rhino, Rhino.Geometry as rg
try: PURGE_APPLY
except NameError: PURGE_APPLY = False
APPLY = PURGE_APPLY

# ---------- unused block definitions ----------
idef_unused = []
for idef in sc.doc.InstanceDefinitions:
    if idef.IsDeleted: continue
    try:
        refs = idef.GetReferences(1)          # 1 = every reference (incl. nested)
    except:
        refs = None
    if refs is None or len(refs) == 0:
        idef_unused.append(idef)

# ---------- empty groups ----------
grp_empty = []
for grp in sc.doc.Groups:
    try:
        if sc.doc.Groups.GroupObjectCount(grp.Index) == 0:
            grp_empty.append(grp.Index)
    except:
        pass

# ---------- empty layers (no objects, no child layers, not current) ----------
cur = sc.doc.Layers.CurrentLayerIndex
# Layers that hold BLOCK-DEFINITION geometry look empty to Objects.FindByLayer (it only sees
# top-level doc objects, not geometry inside instance definitions) but are in use, so
# Layers.Delete refuses them. Collect those layer indices and exclude them, otherwise the
# "empty layers" count is a false-positive-inflated upper bound (e.g. a block's part layer with
# 0 top-level objects but hundreds of block-def objects gets reported empty but never purges).
idef_used_layers = set()
for idef in sc.doc.InstanceDefinitions:
    if idef.IsDeleted: continue
    try:
        for g in idef.GetObjects():
            idef_used_layers.add(g.Attributes.LayerIndex)
    except:
        pass
lay_empty = []
for L in sc.doc.Layers:
    if L.IsDeleted: continue
    if L.Index == cur: continue
    if L.Index in idef_used_layers: continue           # holds block-def geometry -> not truly empty
    try:
        objs = sc.doc.Objects.FindByLayer(L)
    except:
        objs = None
    has_obj = objs is not None and len(objs) > 0
    kids = L.GetChildren()
    has_kids = kids is not None and len(kids) > 0
    if not has_obj and not has_kids:
        lay_empty.append(L)

print("=== PURGE (dry-run)" if not APPLY else "=== PURGE (APPLY)", "===")
print("unused block defs:", len(idef_unused),
      "| e.g.:", [d.Name for d in idef_unused[:8]])
print("empty groups:", len(grp_empty))
print("empty layers:", len(lay_empty),
      "| e.g.:", [L.FullPath for L in lay_empty[:8]])

if APPLY:
    pb = pg = pl = 0
    for idef in idef_unused:
        try:
            if sc.doc.InstanceDefinitions.Purge(idef.Index): pb += 1   # self-checks unused
        except: pass
    for gi in grp_empty:
        try:
            if sc.doc.Groups.Delete(gi): pg += 1
        except: pass
    # delete deepest layers first so a parent isn't blocked by a just-emptied child
    for L in sorted(lay_empty, key=lambda x: x.FullPath.count("::"), reverse=True):
        try:
            if sc.doc.Layers.Delete(L.Index, True): pl += 1
        except: pass
    sc.doc.Views.Redraw()
    print("purged -> block defs:", pb, "groups:", pg, "layers:", pl)
else:
    print("DRY-RUN. set APPLY=True to purge.")
    print("run `_-Purge` (via run_command) too for linetypes / hatch / dimstyles / materials.")
