---
name: inference-gpu-overlay
description: >-
  Use this skill when building or maintaining the SketchUp-style Inference Engine
  (BVHTree snapping, axis locks, hover projections), the live VCB keyboard parser,
  and Vulkan/Metal/OpenGL-safe GPU viewport overlays (snap gizmos, guides, VCB HUD, print volume).
---

# Inference Engine, VCB & GPU Overlays (Blender 4.5 LTS)

Procedimento para implementar captura geométrica de baixa latência (`< 16 ms`) e desenho portátil no viewport 3D.

## Steps

1. **Motor de Inferência (`core/inference.py`)**
   - Cachear `mathutils.bvhtree.BVHTree.FromBMesh` por objeto/sessão e invalidar apenas quando houver alteração topológica.
   - Converter o cursor 2D do mouse em raio 3D (`bpy_extras.view3d_utils.region_2d_to_origin_3d` e `region_2d_to_vector_3d`).
   - Avaliar candidatos em espaço de tela (`location_3d_to_region_2d`) seguindo a ordem estrita de prioridades do PRD:
     1. Endpoint (`12 px`, Verde)
     2. Interseção (`11 px`, Laranja)
     3. Centro de Círculo (`11 px`, Magenta)
     4. Midpoint (`10 px`, Ciano)
     5. On Edge / On Guide (`8 px`, Vermelho / Cinza)
     6. On Face (Azul)
     7. Grid em `mm` / Plano `Z=0`
   - Suportar trava explícita nas setas (`RIGHT_ARROW`=X, `LEFT_ARROW`=Y, `UP_ARROW`=Z, `DOWN_ARROW`=Paralelo/Perpendicular) e trava contextual via `SHIFT`.
   - Implementar projeção por *hover* (~`250 ms` sobre vértice/aresta de referência).

2. **Parser VCB (`core/vcb.py`)**
   - Capturar entrada via `event.unicode` (compatível com ABNT2 e EN-US) e `NUMPAD_*`.
   - Suportar formatos: `15`, `12.5`, `12,5`, `20,30`, `20;30`, `-8`, `32s`, `2cm` (`-> 20.0`).
   - Implementar fluxo de edição pós-confirmação imediata (alterar dimensão da última operação concluída se o usuário digitar + `Enter` antes de iniciar outra ação).
   - Tratar `ESC`: se o buffer VCB não estiver vazio, limpar apenas o buffer; se vazio, cancelar o operador.

3. **Overlays GPU Vulkan/Metal/OpenGL Safe (`gpu_overlay/`)**
   - **Proibido** `bgl` ou `gpu.state.line_width_set` em shaders legados.
   - Para todas as linhas, usar `gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')`:
     - Informar `shader.uniform_float("viewportSize", (region.width, region.height))`
     - Informar `shader.uniform_float("lineWidth", width * ui_scale)`
     - Informar `shader.uniform_float("color", rgba)`
   - Para ícones/caixas 2D em `POST_PIXEL`, usar `UNIFORM_COLOR` com `gpu.state.blend_set('ALPHA')` e restaurar `gpu.state.blend_set('NONE')` no `finally`.
   - Para texto do VCB e tooltips, usar `blf.size(fontid, int(size * ui_scale))` (assinatura de 2 argumentos do Blender 4.x).
   - Sempre encapsular `draw_handler_add` com remoção garantida no término/cancelamento do operador e no `unregister()`.

## Verification

- Rodar auditoria estática garantindo zero ocorrências de `import bgl` ou `line_width_set`.
- Testar o parser `vcb.py` em `unittest` cobrindo separadores `.`, `,`, `;`, sufixo `s` e negativos.
- Verificar no Blender em viewport real se `draw_handler` é removido após `Esc` e troca de ferramenta.
- Use `tests/headless/test_inference_engine.py` para prioridades, travas e latência. Cubra regressões de teclado, navegação e pós-ajuste em `tests/run_viewport_tests.py`, executado na CI com Xvfb e OpenGL por software.
