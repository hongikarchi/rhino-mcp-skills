# rhino-mcp-skills

Claude Code skills for cleaning up and exporting Rhino geometry via the Rhino MCP server.

## Skills

| Skill | Purpose |
|-------|---------|
| `clean-similar-curves` | Find/remove duplicate curves that `SelDup` misses (type-mismatch), report T-junctions |
| `clean-similar-objects` | Diagnose near-duplicate non-curve objects |
| `clean-geometry` | Simplify, join short segments, tidy to primitives, close burst corners |
| `clean-geometry-solids` | Diagnostics for solid/brep geometry |
| `clean-rhino` | Whole-document orchestrator: validated purge + white-plaster PBR material per material-less layer |
| `export-d5` | Prep for D5 Render export |
| `export-sketchup` | Prep for native `.skp` export |
| `export-cad` | Prep + flatten for DWG/DXF export |
| `export-common` | Shared strip/prep helpers |

Each skill folder holds a `SKILL.md` (instructions) and its Python scripts.

## Note

The `work/` folder (large `.3dm` files) is gitignored.
