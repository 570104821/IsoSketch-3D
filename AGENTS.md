# IsoSketch 3D — Regras e Governança do Workspace

Este repositório desenvolve a extensão **IsoSketch 3D** (`isosketch_3d`) para **Blender 4.5.17 LTS**, focada em modelagem direta estilo SketchUp (outline 2D com auto-split, Push-Pull com furo passante e motor de inferência em milímetros) para impressão 3D.

A especificação completa do produto e arquitetura está em [PRD.md](./PRD.md).

## Invariantes Técnicos Obrigatórios (Blender 4.5.17 LTS)

1. **Formato de Extensão Moderno:** usar `blender_manifest.toml` (`schema_version = "1.0.0"`, `blender_version_min = "4.5.0"`, `license = ["SPDX:GPL-3.0-or-later"]`, `[permissions] files`). Não usar `bl_info` legado como mecanismo principal.
2. **Zero Dependências Externas:** usar exclusivamente a stdlib do Python e APIs nativas do Blender (`bpy`, `bmesh`, `mathutils`, `gpu`, `gpu_extras`, `blf`). Proibido adicionar pacotes externos, `wheels` ou dependências `pip`.
3. **Portabilidade GPU (Vulkan, Metal e OpenGL):**
   - **Proibido** importar `bgl` ou usar `gpu.state.line_width_set` em shaders legados.
   - Linhas com espessura controlada devem usar `gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')` definindo `viewportSize` e `lineWidth`.
   - Sempre restaurar estados de blend (`gpu.state.blend_set('NONE')`) e remover `draw_handler` em `cancel`, `finish` e `unregister`.
4. **Calibração 1:1 em Milímetros na Exportação:**
   - Para STL, usar o operador nativo C++ `bpy.ops.wm.stl_export` (nunca o legado `bpy.ops.export_mesh.stl`).
   - Como slicers assumem `1 unidade STL = 1 mm` e a cena usa `scale_length = 0.001`, exportar sempre com `use_scene_unit=False` e `global_scale = 1000.0 * scene.unit_settings.scale_length`.
   - Para 3MF, gerar pacote ZIP + XML em Python puro (`zipfile` + `xml.etree.ElementTree`) com `unit="millimeter"` aplicando o mesmo fator `1000.0 * scale_length`.
   - Nunca exportar linhas-guia de trena ou o overlay do volume da impressora.
5. **Integridade Manifold em BMesh:**
   - Toda operação 2D/3D (Auto-Split, Push-Pull, Through-Cut, Bevel) deve acionar o *Manifold Guard* ao final, usando tolerâncias consistentes (`EPSILON_DIST = 1e-4 mm`, `EPSILON_AREA = 1e-6 mm²`).
   - Furos coplanares em faces BMesh devem usar *bridge edges* mínimas sem cruzamento.
6. **Undo Nativo e Limpeza:** todos os operadores modais e de reparo declaram `bl_options = {'REGISTER', 'UNDO'}` e mantêm estado limpo em cancelamentos (`Esc` / botão direito).
7. **Internacionalização e Licenciamento:** textos-fonte na UI em Inglês (`en_US`) com tradução completa para Português-BR (`pt_BR`) via `bpy.app.translations`. Código sob `GPL-3.0-or-later`.
8. **Rastreamento de Objetivos:** ao concluir qualquer marco, requisito (`RF-01`–`RF-07`, `RNF-01`–`RNF-06`) ou fase do roadmap, atualizar o checklist de status no [README.md](./README.md).

## Integração e Entrega Contínuas

- Ao alterar comportamento observável, atualize a cobertura correspondente em `tests/unit`, `tests/headless` ou `tests/run_viewport_tests.py`, conforme os critérios do PRD. Use o runner da viewport para regressões de eventos, atalhos e Undo.
- O [workflow de CI/CD](./.github/workflows/ci-cd.yml) executa as três suítes e valida o ZIP em pull requests para `main`, pushes em `main` e tags de release. Atualize a versão do Blender e o SHA-256 oficial juntos quando mudar a versão homologada.
- Para uma release autorizada, sincronize o manifesto e a documentação, confira a execução da CI na `main` e publique a tag correspondente ao manifesto. Acompanhe o run da tag até a criação da GitHub Release e verifique o ZIP anexado. Em caso de falha, use os logs para diagnosticar a etapa que falhou.
- Mantenha as permissões do workflow em leitura para validação. Reserve `contents: write` ao job de publicação disparado pela tag.

## Skills Especializados do Projeto (`.agents/skills/`)

Consulte e ative o skill correspondente antes de executar tarefas na respectiva área:

| Skill | Quando Usar |
| :--- | :--- |
| `blender-extension-45` | Configurar `blender_manifest.toml`, registrar `WorkSpaceTool`, N-Panel, `AddonPreferences`, `bpy.app.translations` e construir pacote da extensão. |
| `bmesh-solid-modeling` | Implementar ou depurar `Auto-Split`, *bridge edges*, `Push-Pull` (extrusão, recesso, *through-cut*), `Bevel` e *Manifold Guard*. |
| `inference-gpu-overlay` | Trabalhar no Motor de Inferência (`BVHTree`, snaps, travas X/Y/Z, hover), parser VCB (PT-BR/EN) e overlays `gpu`/`blf`. |
| `print3d-diagnostics-export` | Implementar diagnósticos (não-manifold, normais, paredes finas, overhangs `> 45°`), auto-reparo e exportadores STL 1:1 / 3MF. |
| `headless-blender-testing` | Escrever ou executar testes unitários Python e testes de integração headless (`blender --background --python`) e atualizar o `README.md`. |

## Subagents Especializados (`.agents/agents/`)

| Subagent | Especialidade |
| :--- | :--- |
| `isosketch-architect` | Revisão arquitetural, aderência ao `PRD.md` e validação de APIs do Blender 4.5.17 LTS. |
| `bmesh-geometry-engineer` | Implementação e depuração do kernel geométrico `BMesh` e *Manifold Guard*. |
| `ux-inference-engineer` | Operadores modais, Inference Engine, VCB, HUD `gpu`, `WorkSpaceTool`, N-Panel e i18n. |
| `print3d-qa-verifier` | Diagnósticos 3D Print, exportadores STL/3MF e execução da suíte de testes headless. |
