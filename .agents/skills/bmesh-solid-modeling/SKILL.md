---
name: bmesh-solid-modeling
description: >-
  Use this skill when implementing or debugging the BMesh geometry kernel of IsoSketch 3D:
  local 2D face coordinate planes, coplanar auto-split, bridge edges for holes,
  Push-Pull (extrude, pocket, through-cut, double-click repeat), safe Bevel/Chamfer, and Manifold Guard.
---

# BMesh Solid Modeling Kernel (SketchUp Style)

Guia técnico para implementar operações diretas em `BMesh` garantindo sólidos *watertight* para impressão 3D.

## Steps

1. **Sistema de Coordenadas Local da Face (`geometry/plane.py`)**
   - Projetar coordenadas 3D sobre o plano da face ativa (ou plano base `Z=0`) usando base ortonormal `(origin, u_axis, v_axis, normal)`.
   - Executar interseções 2D, verificação de ponto-em-polígono e ordenação de loops exclusivamente no espaço 2D `(u, v)` para evitar erro numérico em faces inclinadas.

2. **Auto-Split Coplanar e Bridge Edges (`geometry/auto_split.py`)**
   - Unificar vértices novos com existentes dentro de `EPSILON_DIST = 1e-4` mm.
   - Detectar cruzamentos de novos segmentos com arestas da face alvo e executar `bmesh.utils.edge_split` nos pontos exatos de interseção.
   - Quando um loop fechado for inteiramente interno a uma face existente (ex: retângulo ou círculo sobre tampa), criar o mínimo de *bridge edges* sem cruzamentos conectando o loop interno ao loop externo antes de reconstruir as faces.
   - Garantir que o contorno interno forme uma face independente selecionável para o próximo Push-Pull.

3. **Push-Pull Inteligente (`geometry/push_pull.py`)**
   - **Face 2D isolada:** extrudar criando face de fechamento oposta e recalcular normais para fora.
   - **Extrusão / Recesso em sólido:** mover a face ao longo da normal com paredes laterais limpas.
   - **Through-Cut (Furo Passante):** ao empurrar para dentro (`dist < 0`), raycast/projeção ao longo `-normal` para detectar a face paralela oposta (`dot(n1, n2) < -0.9999`). Ao atingir ou cruzar essa face dentro de `1e-3 mm`, remover as duas faces sobrepostas e costurar as arestas perimetrais formando um túnel manifold.
   - **Trava Anti-Auto-Interseção:** impedir passagem além de faces não-paralelas opostas por padrão.
   - **Nova Seção (`Ctrl`/`Option`) & Repetição:** suportar criação de loop de base e armazenar `last_push_pull_distance` para duplo clique.

4. **Bevel / Chanfro Seguro (`geometry/bevel_ops.py`)**
   - Usar `bmesh.ops.bevel` com `clamp_overlap=True`, `affect='EDGES'`, alternando `segments=1` (Chanfro 45°) e `segments >= 2` (Filete).

5. **Manifold Guard Pós-Operação (`geometry/manifold_guard.py`)**
   - Executar `bmesh.ops.remove_doubles(..., dist=1e-4)`, remover faces degeneradas (`calc_area() <= 1e-6`), eliminar arestas/vértices soltos e rodar `bmesh.ops.recalc_face_normals` nas faces afetadas.
   - Sincronizar com o objeto via `bmesh.update_edit_mesh` (Edit Mode) ou `bm.to_mesh` + `mesh.update()` (Object Mode).

## Verification

- Verificar em `BMesh` após cada operação crítica:
  - `all(e.is_manifold for e in bm.edges)` e `all(not e.is_boundary for e in bm.edges)` para sólidos fechados.
  - Nenhum `e.calc_length() <= 1e-4` ou `f.calc_area() <= 1e-6`.
- Na CI, cubra mudanças de topologia em `tests/headless` com casos de Auto-Split, Push-Pull ou Bevel que verifiquem manifold e a ausência de arestas de contorno em sólidos fechados.
