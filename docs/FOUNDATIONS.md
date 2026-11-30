# Alicerces Técnicos do IsoSketch 3D / Plugin Foundations

Este documento descreve os **7 alicerces arquiteturais e matemáticos** que sustentam o funcionamento do **IsoSketch 3D (`isosketch_3d`)** sobre o **Blender 4.5.17 LTS**.

---

## 1. Extensão Moderna de Dependência Zero

- **Empacotamento Oficial:** O plugin segue o modelo de extensões do Blender 4.5+ via `isosketch_3d/blender_manifest.toml` (`schema_version = "1.0.0"`, `type = "add-on"`, `blender_version_min = "4.5.0"`, licença `SPDX:GPL-3.0-or-later`), declarando permissão explícita apenas para escrita de arquivos na exportação (`[permissions] files`).
- **Zero Dependências Externas:** Todo o código utiliza exclusivamente a biblioteca padrão do Python e APIs nativas do Blender (`bpy`, `bmesh`, `mathutils`, `gpu`, `gpu_extras`, `blf`, `bpy_extras`). Não há pacotes `pip`, *wheels* ou binários externos, simplificando a portabilidade e mantendo o pacote distribuível abaixo de 100 KB.

## 2. Calibração 1:1 em Milímetros para Impressão 3D

- **Cena em Milímetros:** O comando *Setup Millimeters (1:1)* ajusta `unit_settings.system = 'METRIC'`, `length_unit = 'MILLIMETERS'` e `scale_length = 0.001` (`1 Blender Unit = 1 mm`), além de configurar grade (`grid_scale = 1.0`, `grid_subdivisions = 10`) e *clipping* (`0.1` a `10000.0`) adequados para peças técnicas pequenas.
- **Invariância na Exportação:** Como fatiadores (Bambu Studio, OrcaSlicer, PrusaSlicer, Cura) interpretam 1 unidade STL como `1 mm`, os exportadores calculam `scale_to_mm = 1000.0 * scene.unit_settings.scale_length`:
  - **STL:** usa o operador C++ nativo `bpy.ops.wm.stl_export` com `use_scene_unit=False` e `global_scale=scale_to_mm`.
  - **3MF:** gera pacote ZIP + XML em Python puro (`zipfile` + `xml.etree.ElementTree`) com `<model unit="millimeter">`, preservando múltiplos sólidos como `<object>`/`<item>` distintos e aplicando o mesmo fator `scale_to_mm`.
- **Filtragem Estrita:** Linhas-guia da trena e o volume visual da impressora são mantidos fora da malha exportável e ignorados pelos coletores de exportação.

## 3. Planos Locais 2D, Auto-Split Coplanar e *Bridge Edges*

- **Projeção em Espaço Local da Face (`geometry/plane.py`):** Qualquer face plana — horizontal, vertical ou inclinada — define um sistema ortonormal 2D `(origin, axis_u, axis_v, normal)`. Todas as interseções e construções 2D acontecem nesse plano local para evitar erro de ponto flutuante em superfícies inclinadas.
- **Auto-Split Coplanar (`geometry/auto_split.py`):** Segmentos e contornos fechados desenhados sobre faces existentes subdividem arestas tocadas/cruzadas (`EPSILON_DIST = 1e-4 mm`) e particionam a face em regiões independentes.
- **Furos em BMesh via *Bridge Edges*:** Como `BMesh` não suporta nativamente faces com furos desconectados sem arestas de ligação, o kernel cria automaticamente *bridge edges* mínimas e não-cruzantes conectando o loop interno ao contorno externo, mantendo a face interna isolada e extrudável.

## 4. Modelagem Direta 3D, *Through-Cut* e *Manifold Guard*

- **Push-Pull Inteligente (`geometry/push_pull.py`):**
  - Faces 2D planas sem volume são extrudadas em sólidos fechados com normais externas consistentes.
  - Em sólidos existentes, empurrar para dentro cria recessos limpos; ao coincidir ou cruzar uma face paralela oposta (`dot(n1, n2) < -0.9999`), executa **Through-Cut automático**, abrindo um furo passante limpo sem faces tampão residuais.
  - Travas contra auto-interseção impedem colapsos em faces não-paralelas.
- **Chanfro 45° e Filete Seguro (`geometry/bevel_ops.py`):** Ignora *bridge edges* coplanares internas, coleta contornos limpos e aplica *clamping* para evitar inversão ou sobreposição de arestas.
- **Manifold Guard (`geometry/manifold_guard.py`):** Executado ao final das operações 2D/3D e no operador de *Auto-Repair*, remove vértices duplicados (`<= 1e-4 mm`), faces degeneradas (`<= 1e-6 mm²`), partições/faces internas flutuantes e geometria solta, preenche furos planares simples e recalcula normais externas por *shell* fechado.

## 5. Motor de Inferência (`BVHTree`) e Entrada Numérica ao Vivo (VCB)

- **Snap Hierárquico de Baixa Latência (`core/inference.py`):** Usa `mathutils.bvhtree.BVHTree` cacheado por objeto (invalidado apenas quando a assinatura topológica ou matriz mundial muda) para manter consultas bem abaixo de `16 ms` em malhas de 50 mil+ faces. Avalia prioridades na ordem: *Endpoint* → *Interseção* → *Centro de Círculo* → *Midpoint* → *On Edge / On Guide* → *On Face* → *Grid / Plano Base Z=0*.
- **Travas de Eixo e Hover:** Suporta trava explícita pelas setas (`Right`=X, `Left`=Y, `Up`=Z, `Down`=Paralela/Perpendicular), trava contextual por `Shift` e linhas de projeção por *hover*.
- **Parser VCB (`core/vcb.py`):** Intercepta digitação direta durante os operadores modais nos padrões **EN** e **PT-BR** (`12.5`, `12,5`, `20,30`, `20;30`, `32s`, `2cm`), suporta edição pós-confirmação e limpeza em dois estágios com `Esc`.

## 6. Camada GPU Portátil (Metal, Vulkan e OpenGL)

- **Zero `bgl` / Zero Estado Legado:** A camada `gpu_overlay/` utiliza exclusivamente `gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')` (informando `viewportSize`, `lineWidth` e `color`) para linhas com espessura controlada, `UNIFORM_COLOR` para preenchimentos semitransparentes e `blf.size(fontid, size)` (assinatura 4.x) para HUD do VCB e tooltips, respeitando `ui_scale` (HiDPI/Retina).
- **Ciclo de Vida Seguro:** Estados `gpu.state.blend_set('ALPHA')` são sempre restaurados para `'NONE'` em `finally`, e os `draw_handler` são removidos no cancelamento/conclusão de operadores e em `unregister()`.

## 7. Fluxo Unificado, Segurança de `UNDO` e Internacionalização

- **Transição Transparente Object / Edit Mode (`core/solid_manager.py`):** As ferramentas operam sobre o sólido sob o cursor ou criam um novo `IsoSolid_XX` automaticamente ao desenhar no vazio, com opção de isolamento explícito ("Novo Sólido") para evitar geometria grudenta.
- **Undo Nativo (`RNF-03`):** Operadores mutáveis declaram `bl_options = {'REGISTER', 'UNDO'}` e mantêm snapshots reversíveis em cancelamentos (`Esc` / botão direito).
- **i18n Completo (`i18n/pt_br.py`):** Toda a UI é escrita em Inglês (`en_US`) com dicionário completo de tradução para Português-BR (`pt_BR`) via `bpy.app.translations`.
