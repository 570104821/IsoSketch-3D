# Estrutura e Arquitetura do IsoSketch 3D / Structure & Architecture

Este documento apresenta os diagramas da arquitetura em camadas, do fluxo de dados e a organização completa dos módulos do **IsoSketch 3D (`isosketch_3d`)**.

---

## 1. Diagrama de Arquitetura em Camadas

```mermaid
flowchart TD
    UI["Camada de UI & Integração<br/>(ui/tools.py, ui/panels.py, ui/preferences.py, i18n/pt_br.py)"]
    OPS["Camada de Operadores Modais & Comandos<br/>(op_scene.py, op_draw_2d.py, op_model_3d.py, op_print3d.py)"]
    CORE["Núcleo de Fluxo, Cena, VCB & Inferência<br/>(scene_setup.py, solid_manager.py, vcb.py, inference.py)"]
    GPU["Camada de Overlay GPU Portátil (Metal / Vulkan / OpenGL)<br/>(renderer.py, snap_gizmos.py, vcb_hud.py, print_volume.py)"]
    GEO["Kernel Geométrico BMesh<br/>(plane.py, auto_split.py, shapes_2d.py, push_pull.py, bevel_ops.py, manifold_guard.py)"]
    P3D["Diagnóstico 3D Print & Exportadores 1:1 mm<br/>(diagnostics.py, export_stl.py, export_3mf.py)"]

    UI --> OPS
    OPS --> CORE
    OPS --> GPU
    OPS --> GEO
    OPS --> P3D
    CORE --> GPU
    CORE --> GEO
    P3D --> GEO
```

---

## 2. Fluxo Ponta a Ponta (Desenho 2D → Sólido 3D → Impressão 3D)

```mermaid
flowchart LR
    A["1. Setup da Cena<br/>(1 BU = 1 mm + Vista Isométrica + Volume Impressora)"] --> B["2. Inferência & VCB<br/>(BVHTree Snap + Trava X/Y/Z/Shift + Medidas ao Vivo)"]
    B --> C["3. Outline 2D & Auto-Split<br/>(Plano Local 2D + Bridge Edges em BMesh)"]
    C --> D["4. Modelagem 3D<br/>(Push-Pull + Through-Cut + Bevel + Manifold Guard)"]
    D --> E["5. Diagnóstico & Reparo<br/>(Não-Manifold, Normais, Paredes Finas, Overhangs)"]
    E --> F["6. Exportação 1:1 mm<br/>(STL via wm.stl_export ou 3MF Python Puro)"]
```

---

## 3. Estrutura de Diretórios e Responsabilidades

```text
Blender Plugin/
├── README.md                              # Documentação principal (Português-BR)
├── README.en.md                           # Documentação traduzida (Inglês Internacional)
├── CONTRIBUTING.md                        # Guia de contribuição (Issues, PRs, testes e build)
├── PRD.md                                 # Especificação completa de produto e arquitetura
├── AGENTS.md                              # Regras e invariantes técnicos do repositório
├── LICENSE                                # Licença GPL-3.0-or-later
├── docs/
│   ├── FOUNDATIONS.md                     # Alicerces técnicos e matemáticos do plugin
│   └── STRUCTURE.md                       # Diagramas de arquitetura e mapa de módulos (este arquivo)
├── isosketch_3d/                          # Pacote da extensão Blender 4.5+
│   ├── blender_manifest.toml              # Manifesto oficial (schema 1.0.0, v1.0.0, blender >= 4.5.0)
│   ├── __init__.py                        # register() / unregister(), keymaps opcionais e i18n
│   ├── constants.py                       # Tolerâncias, raios de snap, cores GPU e presets de impressora
│   ├── core/
│   │   ├── scene_setup.py                 # Unidades mm 1:1, câmeras isométricas e workspace limpo
│   │   ├── solid_manager.py               # Fluxo transparente Object/Edit, Novo Sólido, seleção 1/2/3x e guias
│   │   ├── vcb.py                         # Parser numérico PT-BR/EN e buffer interativo de teclado
│   │   └── inference.py                   # BVHTree cacheado, hierarquia de snaps, travas de eixo e hover
│   ├── geometry/
│   │   ├── plane.py                       # Sistema de coordenadas 2D local sobre qualquer face
│   │   ├── auto_split.py                  # Interseção de arestas, divisão coplanar e bridge edges
│   │   ├── shapes_2d.py                   # Construtores de Linha, Retângulo, Círculo/Polígono e Offset
│   │   ├── push_pull.py                   # Extrusão 2D->3D, recesso, Through-Cut e trava anti-colisão
│   │   ├── bevel_ops.py                   # Chanfro 45° e Filete com filtragem de bridge edges e clamping
│   │   └── manifold_guard.py              # Sanitização pós-operação, normais externas e auto-reparo
│   ├── print3d/
│   │   ├── diagnostics.py                 # Análise de não-manifold, normais, paredes finas e overhangs
│   │   ├── export_stl.py                  # Exportador STL 1:1 mm via C++ nativo bpy.ops.wm.stl_export
│   │   └── export_3mf.py                  # Gerador 3MF 1:1 mm em Python puro (zipfile + XML)
│   ├── gpu_overlay/
│   │   ├── renderer.py                    # Gerenciador SpaceView3D.draw_handler (POLYLINE/UNIFORM_COLOR)
│   │   ├── snap_gizmos.py                 # Marcadores de snap, eixos travados, guias e previews 3D
│   │   ├── vcb_hud.py                     # Caixa VCB no canto inferior direito e tooltip de cursor via blf
│   │   └── print_volume.py                # Caixa do volume da impressora e overlay visual de diagnóstico
│   ├── operators/
│   │   ├── op_scene.py                    # Setup mm, vistas ortográficas, workspace, novo sólido e guias
│   │   ├── op_draw_2d.py                  # Base modal + Select, Line, Rect, Circle, Offset e Tape
│   │   ├── op_model_3d.py                 # Operadores modais Push-Pull e Bevel/Chamfer
│   │   └── op_print3d.py                  # Diagnóstico 3D Print, Auto-Reparo e Exportação 1:1
│   ├── ui/
│   │   ├── preferences.py                 # AddonPreferences (keymap SketchUp opcional) e SceneProps
│   │   ├── tools.py                       # WorkSpaceTools na barra T (OBJECT e EDIT_MESH)
│   │   └── panels.py                      # Painel lateral N-Panel (4 seções)
│   └── i18n/
│       ├── __init__.py                    # Registro de traduções no Blender
│       └── pt_br.py                       # Dicionário completo en_US -> pt_BR
└── tests/
    ├── unit/                              # Testes unitários em Python puro (VCB, matemática 2D/3D, 3MF, conformidade)
    ├── headless/                          # Testes de integração headless no Blender 4.5.17 LTS
    └── run_headless_tests.py              # Runner headless para validação automatizada
```
