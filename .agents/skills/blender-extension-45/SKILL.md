---
name: blender-extension-45
description: >-
  Use this skill when creating or updating the Blender 4.5.17 LTS extension structure,
  blender_manifest.toml, WorkSpaceTool definitions, N-Panel UI, AddonPreferences,
  bpy.app.translations (EN + PT-BR), or packaging the add-on with zero external dependencies.
---

# Blender 4.5.17 LTS Extension & Integration

Procedimento padrão para estruturar, registrar e empacotar a extensão **IsoSketch 3D** (`isosketch_3d`) conforme o `PRD.md`.

## Steps

1. **Validar Manifesto (`blender_manifest.toml`)**
   - Garantir `schema_version = "1.0.0"`, `id = "isosketch_3d"`, `type = "add-on"`, `blender_version_min = "4.5.0"` e `license = ["SPDX:GPL-3.0-or-later"]`.
   - Declarar `[permissions]` apenas para `files` (exportação STL/3MF) e excluir `__pycache__/*`, `*.pyc`, `.git/*`, `.agents/*`, `tests/*` e `*.md` em `[build].paths_exclude_pattern`.
   - Confirmar zero dependências externas (sem wheels ou `pip`).

2. **Registro Central (`__init__.py`)**
   - Registrar classes em ordem determinística (Preferences → Properties → Operators → Panels → WorkSpaceTools → Keymaps → Translations).
   - No `unregister()`, reverter na ordem inversa, removendo todos os `draw_handler`, keymaps customizados e `bpy.app.translations.unregister(__name__)`.

3. **Integração Transparente de Modos e UI**
   - Registrar ferramentas na barra lateral (`bpy.utils.register_tool`) tanto para `VIEW_3D` `OBJECT` quanto `EDIT_MESH` (RF-02), mantendo o fluxo unificado.
   - No N-Panel (`bl_category = "IsoSketch 3D"`), organizar exatamente as 4 seções definidas no PRD: Cena & Vista, Modelagem & Snap, Diagnóstico 3D Print e Exportação.
   - Manter atalhos globais do Blender intactos por padrão; só ativar o perfil SketchUp (`L`, `R`, `C`, `F`, `P`, `B`, `T`, `Space`) quando habilitado em `AddonPreferences`.

4. **Internacionalização (EN padrão + PT-BR)**
   - Escrever todos os `bl_label`, `bl_description` e mensagens de relatório em Inglês (`en_US`).
   - Mapear todas as strings novas em `i18n/pt_br.py` usando contextos apropriados (`Operator`, `*`, `Property`) e registrar via `bpy.app.translations.register`.

5. **Operadores Modais e Undo**
   - Declarar `bl_options = {'REGISTER', 'UNDO'}` em todos os operadores que alteram cena ou malha.
   - Garantir saída limpa em `{'CANCELLED'}` sem corromper malha ou deixar handlers GPU ativos.

## Verification

- Validar instalação e habilitação em modo headless:
  `blender --background --python-expr "import bpy; bpy.ops.preferences.addon_enable(module='isosketch_3d')"` (ou build com `blender --command extension validate`).
- Conferir ausência de erros no log de `register()` e `unregister()`.
