# IsoSketch 3D (`isosketch_3d`)

![Blender](https://img.shields.io/badge/Blender-4.5.17%20LTS-orange)
![License](https://img.shields.io/badge/License-GPL--3.0--or--later-blue)
![Status](https://img.shields.io/badge/Status-Fase%202%20Conclu%C3%ADda%20(N%C3%BAcleo%203D)-brightgreen)

**IsoSketch 3D** é uma extensão open-source para o **Blender 4.5.17 LTS** projetada para simplificar a modelagem de sólidos funcionais e técnicos para **impressão 3D**, trazendo a filosofia ágil do **SketchUp** (outline 2D com *auto-split*, *Push-Pull* inteligente com furo passante e motor de inferência/snap em milímetros) para dentro do Blender, com **zero dependências externas**.

> 📄 Leia a especificação completa em **[PRD.md](./PRD.md)** e as regras de engenharia em **[AGENTS.md](./AGENTS.md)**.

---

## Principais Recursos Planejados (MVP v1.0)

- **Ambiente em Milímetros & Isometria (`RF-01`):** setup 1-clique (`scale_length = 0.001`), presets de vista Isométrica Ortográfica (`NE/NO/SE/SO`, Topo, Frente, Direita) e guia visual opcional do volume da impressora (`180³`, `220×220×250`, `256³`, custom).
- **Fluxo Unificado (`RF-02`):** barra `WorkSpaceTool` operando de forma transparente em *Object* e *Edit Mode*, com criação automática de sólido ao desenhar no vazio e botão **"Novo Sólido"** para isolar peças sem geometria grudenta.
- **Motor de Inferência & Snap (`RF-03`):** `BVHTree` cacheado com captura hierárquica (Endpoint, Interseção, Centro, Midpoint, On Edge, On Face, Grid em `mm`), travas de eixo (`Setas` / `Shift`) e projeção por *hover* com overlay GPU compatível com **Vulkan, Metal e OpenGL**.
- **VCB Numérico ao Vivo (`RF-04`):** entrada direta de medidas no teclado compatível com layouts **PT-BR** e **EN** (`12.5`, `20,30`, `20;30`, `32s`) e edição pós-confirmação imediata.
- **Outline 2D com Auto-Split (`RF-05`):** Linha/Polilinha, Retângulo (2 pontos e centralizado), Círculo/Polígono, Offset (com *clamping*) e Trena/Linhas-guia não exportáveis, com gerenciamento de furos via *bridge edges* em `BMesh`.
- **Push-Pull & Bevel (`RF-06`):** extrusão de face isolada em sólido fechado, recesso, **furo passante automático (*Through-Cut*)**, trava anti-auto-interseção, duplo clique para repetir distância e Chanfro `45°` / Filete rápido.
- **Impressão 3D & Exportação 1:1 (`RF-07`):** *Manifold Guard*, diagnóstico visual (não-manifold, normais invertidas, paredes finas `< 0.8 mm`, *overhangs* `> 45°`), auto-reparo 1-clique e exportação calibrada em escala `1:1` para **STL** (`wm.stl_export` C++) e **3MF** (Python puro).
- **UX & i18n:** interface em Inglês por padrão + tradução completa **Português-BR** (`bpy.app.translations`), sem sobrescrever os atalhos padrão do Blender (keymap estilo SketchUp opcional nas preferências).

---

## Tracking de Objetivos e Roadmap

### Progresso Geral por Fase

| Fase | Descrição | Status | Progresso |
| :--- | :--- | :--- | :--- |
| **Pré-Fase** | Especificação (PRD), Governança, Skills, Agents & Setup GitHub | ✅ Concluída | `100%` |
| **Fase 0** | Fundação & Infraestrutura (`blender_manifest.toml`, Setup `mm`, GPU HUD, VCB, Testes) | ✅ Concluída | `100%` |
| **Fase 1** | Núcleo 2D & Motor de Inferência (`BVHTree`, Snaps, Ferramentas 2D, Auto-Split) | ✅ Concluída | `100%` |
| **Fase 2** | Núcleo 3D (`Push-Pull`, `Through-Cut`, `Bevel`, `Manifold Guard`) | ✅ Concluída | `100%` |
| **Fase 3** | Impressão 3D, Diagnóstico, Exportação STL/3MF, i18n PT-BR & MVP `v1.0.0` | ⏳ Pendente | `0%` |
| **Fase 4** | Pós-MVP `v1.1` / `v2.0` (Arco, Array `*N`/`/N`, Clearance, Booleanas, Shell, Follow-Me) | 🗓️ Planejada | `0%` |

---

### Checklist Detalhado de Entregas

#### Pré-Fase — Especificação, Governança & Repositório
- [x] Entrevista de requisitos e alinhamento de arquitetura (`/grill-me` + `/plan`)
- [x] Documento de Requisitos de Produto completo ([PRD.md](./PRD.md))
- [x] Regras de engenharia e invariantes do Blender 4.5.17 LTS ([AGENTS.md](./AGENTS.md))
- [x] Criação dos Skills especializados em `.agents/skills/`
- [x] Criação dos Subagents especializados em `.agents/agents/`
- [x] Estruturação do repositório para GitHub (`README.md`, `LICENSE`, `.gitignore`, `.gitattributes`)

#### Fase 0 — Fundação & Infraestrutura
- [x] Criar `isosketch_3d/blender_manifest.toml` (`schema_version = "1.0.0"`, `blender_version_min = "4.5.0"`)
- [x] Implementar `__init__.py`, `constants.py` e estrutura de diretórios sem dependências externas
- [x] Implementar `RF-01`: Setup `mm`, presets de vista Isométrica Ortográfica e volume visual da impressora
- [x] Implementar base `gpu_overlay/` Vulkan/Metal/OpenGL safe (`POLYLINE_UNIFORM_COLOR`)
- [x] Implementar parser VCB (`core/vcb.py`) + testes unitários
- [x] Configurar runner headless `blender --background --python tests/run_headless_tests.py`

#### Fase 1 — Núcleo 2D & Motor de Inferência
- [x] Implementar `RF-03`: Motor de Inferência (`BVHTree` cacheado, hierarquia de snaps, travas X/Y/Z/`Shift`, hover)
- [x] Implementar `RF-02`: Fluxo unificado Object/Edit Mode e isolamento "Novo Sólido"
- [x] Implementar `geometry/plane.py` e `geometry/auto_split.py` (split coplanar + *bridge edges*)
- [x] Implementar `RF-05`: Linha/Polilinha, Retângulo (2 pts + centralizado), Círculo/Polígono, Offset e Trena/Guias
- [x] Validar latência `< 16 ms` (`RNF-01`) e precisão `1e-4 mm` (`RNF-02`) em testes headless

#### Fase 2 — Núcleo 3D (Push-Pull & Bevel)
- [x] Implementar `RF-06.1`: Push-Pull completo (face 2D → sólido, extrusão, recesso, *Through-Cut*, trava anti-inversão, Nova Seção, repetição por duplo clique)
- [x] Implementar `RF-06.2`: Chanfro `45°` / Filete (`Bevel`) interativo com *clamping*
- [x] Implementar `RF-07.1`: `Manifold Guard` pós-operação e validação integral em pilha `UNDO` (`RNF-03`)

#### Fase 3 — Impressão 3D, UX & Release MVP `v1.0.0`
- [ ] Implementar `RF-07.2` e `RF-07.3`: Diagnóstico visual (não-manifold, normais, paredes finas, overhangs `> 45°`) e auto-reparo 1-clique
- [ ] Implementar `RF-07.4`: Exportação 1:1 para STL (`bpy.ops.wm.stl_export`) e 3MF em Python puro (`zipfile` + XML)
- [ ] Implementar `WorkSpaceTool`, N-Panel completo, Workspace limpo opcional e perfil SketchUp opcional
- [ ] Implementar tradução completa PT-BR via `bpy.app.translations`
- [ ] Executar suíte completa headless + validação em slicers reais (Bambu Studio / OrcaSlicer / PrusaSlicer)
- [ ] Empacotar e validar release `v1.0.0` com `blender --command extension build`

---

### Matriz de Rastreabilidade de Requisitos

| Requisito | Descrição Resumida | Fase | Status |
| :--- | :--- | :--- | :--- |
| `RF-01` | Setup em `mm`, Vista Isométrica Ortográfica e Volume da Impressora | Fase 0 | ✅ Concluído |
| `RF-02` | Fluxo unificado Object/Edit Mode + "Novo Sólido" | Fase 1 | ✅ Concluído |
| `RF-03` | Motor de Inferência (`BVHTree`, snaps, travas X/Y/Z, hover) | Fase 1 | ✅ Concluído |
| `RF-04` | VCB numérico ao vivo (PT-BR/EN) + edição pós-confirmação | Fase 0–1 | ✅ Concluído |
| `RF-05` | Ferramentas 2D (Linha, Retângulo, Círculo, Offset, Trena) + Auto-Split | Fase 1 | ✅ Concluído |
| `RF-06` | Push-Pull completo (*Through-Cut*, repetição) + Bevel/Chanfro | Fase 2 | ✅ Concluído |
| `RF-07` | Manifold Guard, Diagnóstico 3D Print e Exportação 1:1 STL/3MF | Fase 2–3 | 🟡 Em progresso (`RF-07.1` concluído; `RF-07.2`–`RF-07.4` na Fase 3) |
| `RNF-01`–`RNF-06` | Performance `< 16 ms`, `1e-4 mm`, Undo, Vulkan/Metal/OpenGL, 0 deps | Fase 0–3 | 🟡 Em progresso (Fases 0–2 validadas) |

---

### Registro de Entregas e Validação (Fases 0, 1 e 2)

- **Entregas Concluídas — Fases 0 e 1 (2026-11-30):**
  - Estrutura da extensão (`isosketch_3d/blender_manifest.toml`, `constants.py`, `i18n/pt_br.py`) validada pelo Blender `4.5.17 LTS` sem dependências externas.
  - Ambiente `mm` 1:1 (`scale_length = 0.001`), presets ortográficos (`ISO_NE/NW/SE/SW`, `TOP`, `FRONT`, `RIGHT`), volume visual da impressora e criação de Workspace IsoSketch (`core/scene_setup.py`).
  - Camada GPU portátil (`gpu_overlay/`: `POLYLINE_UNIFORM_COLOR`, `UNIFORM_COLOR`, `blf.size` 2-args, sem `bgl`) com HUD do VCB, marcadores de snap e linhas-guia não exportáveis.
  - Parser VCB PT-BR/EN (`core/vcb.py`) e fluxo unificado Object/Edit Mode + "Novo Sólido" + seleção 1/2/3 cliques (`core/solid_manager.py`).
  - Motor de Inferência (`core/inference.py`) com `BVHTree` cacheado, prioridades de snap, travas `Right/Left/Up/Down`, trava contextual `Shift` e projeção por *hover* (`>= 250 ms`).
  - Kernel 2D (`geometry/plane.py`, `geometry/auto_split.py`, `geometry/shapes_2d.py`) e operadores modais 2D (`operators/op_draw_2d.py`, `ui/tools.py`, `ui/panels.py`).
- **Entregas Concluídas — Fase 2 (2026-11-30):**
  - `geometry/manifold_guard.py`: remoção determinística de faces duplicadas, partições internas, faces internas flutuantes, arestas/vértices soltos, faces degeneradas (`<= 1e-6 mm²`), vértices duplicados (`<= 1e-4 mm`) e correção de normais voltadas para fora por shell fechado.
  - `geometry/push_pull.py`: extrusão de face 2D isolada em sólido fechado, deslize/extrusão/recesso em sólido, **furo passante automático (*Through-Cut*)** em faces paralelas opostas (incluindo múltiplos furos cruzando *bridge edges* e faces inclinadas a `45°`), degrau em borda (`STEP_INWARD`), trava anti-auto-interseção, modo "Nova Seção" e helpers matemáticos puros.
  - `geometry/bevel_ops.py`: Chanfro `45°` (`1s`) e Filete (`2s..32s`) com filtragem automática de *bridge edges* coplanares, coleta de contorno coplanar e *clamping* seguro contra auto-interseção.
  - `operators/op_model_3d.py` + integração UI/Keymap/i18n: operadores modais `isosketch.push_pull` (duplo clique para repetir, `Ctrl`/`Option` Nova Seção, VCB pós-confirmação, destaque vermelho de limite) e `isosketch.bevel` (`Tab` Chanfro/Filete, `Scroll` / `Ns` segmentos, VCB pós-confirmação), `WorkSpaceTool` (`IsoPushPull`, `IsoBevel`), atalhos opcionais `P`/`B` e traduções PT-BR.
- **Testes Executados e Aprovados (Fase 2):**
  - `python3 -m unittest discover -s tests/unit -v`: **22/22 testes aprovados** (`VCB` incluindo `1s`–`32s`, `LocalPlane`, `2-bridge`/`offset`, matemática `Push-Pull` e auditoria estática de conformidade).
  - `/Applications/Blender.app/Contents/MacOS/blender --factory-startup --background --python-exit-code 1 --python tests/run_headless_tests.py`: **33/33 testes headless aprovados** (registro/desregistro, setup `mm`, solid manager, auto-split 2D, Push-Pull 2D/3D, *Through-Cut* simples/múltiplo/inclinado, degrau, travas anti-auto-interseção, Chanfro `45°` / Filete, *clamping* de Bevel, estresse `Manifold Guard`, fluxo ponta-a-ponta de peça funcional `80×50×30 mm` com cavidade + furo lateral + chanfro, validação de `UNDO` nativo e benchmark `51.2k` faces com média `9.24 ms` e `p95 = 11.15 ms`).
  - `/Applications/Blender.app/Contents/MacOS/blender --command extension validate isosketch_3d`: **aprovado** (`Success parsing TOML in "isosketch_3d"`).
- **O que esperar na Fase 3 (Impressão 3D, UX & MVP `v1.0.0`):**
  - `print3d/diagnostics.py` (overlay de não-manifold, normais invertidas, paredes finas `< 0.8 mm` e *overhangs* `> 45°`) e auto-reparo 1-clique.
  - `print3d/export_stl.py` (`bpy.ops.wm.stl_export` calibrado 1:1 em `mm`) e `print3d/export_3mf.py` (escritor XML/ZIP em Python puro).
  - Painel N completo de Diagnóstico e Exportação, validação em slicers reais e empacotamento `v1.0.0`.

---

## Governança com Skills & Subagents

Este repositório inclui definições estruturadas em `.agents/` para desenvolvimento assistido e consistente com o PRD:

| Tipo | Nome | Responsabilidade |
| :--- | :--- | :--- |
| **Rule** | [AGENTS.md](./AGENTS.md) | Invariantes técnicos do Blender 4.5.17 LTS e regras do repositório |
| **Skill** | `blender-extension-45` | `blender_manifest.toml`, `WorkSpaceTool`, N-Panel, `bpy.app.translations` |
| **Skill** | `bmesh-solid-modeling` | Plano 2D local, *Auto-Split*, *bridge edges*, Push-Pull, Bevel, *Manifold Guard* |
| **Skill** | `inference-gpu-overlay` | Motor de Inferência (`BVHTree`), VCB e shaders GPU Vulkan/Metal safe |
| **Skill** | `print3d-diagnostics-export` | Diagnósticos 3D Print, auto-reparo, STL 1:1 (`wm.stl_export`) e 3MF XML |
| **Skill** | `headless-blender-testing` | Testes unitários, suíte headless no Blender e tracking no `README.md` |
| **Subagent** | `isosketch-architect` | Revisão arquitetural e conformidade com PRD e Blender 4.5.17 LTS |
| **Subagent** | `bmesh-geometry-engineer` | Engenharia do kernel `BMesh` e invariantes *manifold* |
| **Subagent** | `ux-inference-engineer` | Operadores modais, inferência, VCB, HUD GPU e integração UI |
| **Subagent** | `print3d-qa-verifier` | Diagnósticos 3D Print, exportadores 1:1 e verificação automatizada |

---

## Disclaimer de Uso de Inteligência Artificial

> [!NOTE]
> **Transparência sobre o uso de IA neste projeto:**  
> Este projeto utiliza ferramentas de **Inteligência Artificial** como apoio na elaboração da especificação técnica ([PRD.md](./PRD.md)), estruturação da documentação, definição de *skills*/*agents* de governança e auxílio na escrita e revisão de código e testes.  
> Todas as decisões de produto, requisitos funcionais, escolhas arquiteturais, revisão crítica e validação final das peças e testes são dirigidas, auditadas e aprovadas por responsáveis humanos.

---

## Licença

Este projeto é distribuído sob a licença **GNU General Public License v3.0 or later (`SPDX:GPL-3.0-or-later`)** — compatível com o ecossistema Blender e a Blender Extensions Platform. Consulte o arquivo [LICENSE](./LICENSE) para mais detalhes.
