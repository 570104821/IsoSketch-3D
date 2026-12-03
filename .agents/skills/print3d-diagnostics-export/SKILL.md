---
name: print3d-diagnostics-export
description: >-
  Use this skill when implementing or verifying 3D printing features of IsoSketch 3D:
  mesh diagnostics (non-manifold, inverted normals, thin walls, overhangs > 45 deg),
  one-click auto-repair, calibrated 1:1 STL export via wm.stl_export, and pure-Python 3MF export.
---

# 3D Print Diagnostics & Calibrated 1:1 Export

Procedimento para validação de imprimibilidade e exportação sem erro de escala para slicers (Bambu Studio, OrcaSlicer, PrusaSlicer, Cura).

## Steps

1. **Diagnóstico Geométrico (`print3d/diagnostics.py`)**
   - **Não-Manifold & Buracos:** coletar arestas com `not e.is_manifold` ou `e.is_boundary` e vértices `not v.is_manifold`.
   - **Normais Invertidas:** comparar consistência de orientação / volume assinado do sólido (`bm.calc_volume(signed=True) < 0`).
   - **Paredes Finas:** para cada face `f`, disparar raio a partir de `f.calc_center_median() - f.normal * EPS` na direção `-f.normal` via `BVHTree`; se atingir face oposta em distância `< min_wall_thickness` (padrão `0.8 mm`), sinalizar face como parede fina.
   - **Overhangs Críticos:** calcular ângulo entre `f.normal` (em espaço mundial) e `-Z` (`Vector((0, 0, -1))`). Ignorar faces apoiadas no plano da mesa (`z <= EPSILON_DIST`). Sinalizar faces voltadas para baixo cujo ângulo de inclinação exceda o limiar (padrão `> 45°` em relação à vertical).

2. **Auto-Reparo Básico (`geometry/manifold_guard.py`)**
   - Aplicar *remove doubles* (`1e-4 mm`), deletar geometria solta (*loose verts/edges*), recalcular normais para fora e preencher buracos planares simples quando seguro, retornando contagem de problemas antes e depois.

3. **Exportação STL 1:1 (`print3d/export_stl.py`)**
   - Filtrar objetos exportáveis: apenas `obj.type == 'MESH'`, visíveis e não marcados como guia/volume da impressora.
   - Calcular fator invariante para milímetros:
     ```python
     scale_to_mm = 1000.0 * context.scene.unit_settings.scale_length
     ```
   - Chamar exclusivamente `bpy.ops.wm.stl_export` (C++ nativo do Blender 4.2+/4.5) com `use_scene_unit=False`, `global_scale=scale_to_mm`, `apply_modifiers=True`, `forward_axis='Y'`, `up_axis='Z'`.

4. **Exportação 3MF em Python Puro (`print3d/export_3mf.py`)**
   - Avaliar objetos via `evaluated_depsgraph_get()`, triangular cópias temporárias com `bmesh` (sem alterar a malha original do usuário) e aplicar `obj.matrix_world` × `scale_to_mm`.
   - Escrever arquivo ZIP contendo:
     - `[Content_Types].xml`
     - `_rels/.rels`
     - `3D/3dmodel.model` com `<model unit="millimeter" xml:lang="en-US">`, `<resources>` (cada sólido como um `<object id="..." type="model">`) e `<build>` com `<item objectid="..."/>`.

## Verification

- Exportar um sólido de dimensões conhecidas (`30 × 20 × 10 mm`) em `.stl` e `.3mf`, reimportar/parsear os vértices e confirmar bounding box exata (`30.0`, `20.0`, `10.0` ± `0.001`).
- Confirmar ausência de guias/trena e da caixa de impressora nos arquivos exportados.
- Use `tests/headless/test_print3d_diagnostics_and_export.py` para regressões de diagnóstico e exportação. A CI mede STL e 3MF reimportados com tolerância de `±0,001 mm` e verifica a exclusão de guias.
