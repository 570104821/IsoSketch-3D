# Contribuindo com o IsoSketch 3D / Contributing to IsoSketch 3D

> **Português & English:** Contribuições do mundo todo são bem-vindas! Este guia apresenta o fluxo completo para abrir **Issues** e **Pull Requests (PRs)** no projeto **IsoSketch 3D**.

---

## Como Participar (Issues & Pull Requests)

Você não precisa escrever código complexo para ajudar o **IsoSketch 3D** a evoluir. Encorajamos fortemente a comunidade a abrir **Issues** e **Pull Requests (PRs)** em qualquer uma das frentes abaixo:

### 1. Abrindo uma Issue
Abra uma [Issue](../../issues) sempre que encontrar ou quiser propor:
- **Testes em outras plataformas:** O plugin foi desenvolvido no **Blender 4.5.17 LTS para Mac Intel (`x86_64`)**. Relatos de uso e testes no **Mac Apple Silicon (`arm64`)**, **Linux (Vulkan / OpenGL)** e **Windows (Vulkan / OpenGL)** são extremamente valiosos!
- **Bugs de geometria ou UI:** falhas em *Auto-Split*, *Push-Pull*, *Through-Cut*, *Bevel*, *Manifold Guard*, overlays GPU ou layout do painel N.
- **Validação em Slicers:** resultados ao abrir arquivos `.stl` ou `.3mf` no Bambu Studio, OrcaSlicer, PrusaSlicer, Cura ou outros fatiadores.
- **Sugestões de melhoria e Fase 4:** ideias de ferramentas futuras (arco 2/3 pontos, array `*N`/`/N`, *clearance* para encaixes, booleanas, *shell*).

**O que incluir em uma Issue de bug:**
1. Sistema operacional e arquitetura (ex.: `Windows 11 x64`, `Ubuntu 24.04 x64`, `macOS Sequoia Apple Silicon`).
2. Versão exata do Blender (`4.5.17 LTS` ou outra `4.5.x`) e backend gráfico configurado (`Metal`, `Vulkan` ou `OpenGL`).
3. Passo a passo curto para reproduzir o problema (e, se aplicável, o `.blend`, `.stl` ou `.3mf`).
4. Mensagens do console/terminal do Blender, se houver.

### 2. Enviando um Pull Request (PR)
PRs são muito bem-vindos — desde correções de tradução e documentação até melhorias no kernel `BMesh`, motor de inferência, diagnósticos e testes!

1. Faça um **fork** do repositório e crie uma branch descritiva a partir de `main`:
   - `feat/<nome-curto>` para novos recursos
   - `fix/<nome-curto>` para correções de bug
   - `docs/<nome-curto>` para documentação e traduções
   - `test/<nome-curto>` para cobertura de testes
2. Implemente suas alterações respeitando os **Invariantes Técnicos** listados abaixo e em [AGENTS.md](./AGENTS.md).
3. Garanta que **todos** os testes unitários, testes headless no Blender e validações da extensão passem sem erros.
4. Abra o **Pull Request** contra `main` descrevendo claramente:
   - O que foi alterado e por quê;
   - Como você testou (comandos executados e plataforma/backend usados);
   - Se aplicável, atualizações de tradução PT-BR (`isosketch_3d/i18n/pt_br.py`).

---

## Regras e Invariantes Técnicos Obrigatórios

Antes de enviar código, confira se suas alterações preservam as regras definidas em [AGENTS.md](./AGENTS.md) e [docs/FOUNDATIONS.md](./docs/FOUNDATIONS.md):

1. **Alvo Blender 4.5.17 LTS (`blender_version_min = "4.5.0"`):** usar o formato moderno de extensão (`isosketch_3d/blender_manifest.toml`).
2. **Zero Dependências Externas:** usar exclusivamente a biblioteca padrão do Python (`stdlib`) e as APIs nativas do Blender (`bpy`, `bmesh`, `mathutils`, `gpu`, `gpu_extras`, `blf`, `bpy_extras`). Nunca adicionar pacotes `pip` ou *wheels*.
3. **Portabilidade GPU (Metal, Vulkan e OpenGL):**
   - **Proibido** importar `bgl` ou chamar `gpu.state.line_width_set`.
   - Linhas com espessura controlada devem usar `gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')` informando `viewportSize`, `lineWidth` e `color`.
   - Sempre restaurar `gpu.state.blend_set('NONE')` em blocos `finally` e remover `draw_handler` em `cancel`, `finish` e `unregister`.
4. **Calibração 1:1 em Milímetros:**
   - STL via `bpy.ops.wm.stl_export` (nunca `export_mesh.stl`) com `use_scene_unit=False` e `global_scale = 1000.0 * scene.unit_settings.scale_length`.
   - 3MF via `zipfile` + `xml.etree.ElementTree` com `unit="millimeter"` e o mesmo fator de conversão.
5. **Integridade Manifold & Undo:**
   - Operações 2D/3D devem passar pelo *Manifold Guard* (`EPSILON_DIST = 1e-4 mm`, `EPSILON_AREA = 1e-6 mm²`).
   - Operadores que modificam a cena/malha devem declarar `bl_options = {'REGISTER', 'UNDO'}`.
6. **Internacionalização (i18n):** textos-fonte da UI em Inglês (`en_US`) com tradução correspondente em `isosketch_3d/i18n/pt_br.py`.

---

## Executando Testes e Empacotamento Localmente

### 1. Testes Unitários (Python Puro)
```bash
python3 -m unittest discover -s tests/unit -v
```
Inclui auditoria estática de conformidade (`tests/unit/test_compliance.py`) para garantir zero dependências externas, zero chamadas `bgl`, assinaturas `blf.size` do Blender 4.x e presença de `UNDO`.

### 2. Testes de Integração Headless no Blender 4.5+
- **macOS:**
  ```bash
  /Applications/Blender.app/Contents/MacOS/blender --factory-startup --background --python-exit-code 1 --python tests/run_headless_tests.py
  ```
- **Linux:**
  ```bash
  blender --factory-startup --background --python-exit-code 1 --python tests/run_headless_tests.py
  ```
- **Windows (PowerShell):**
  ```powershell
  & "C:\Program Files\Blender Foundation\Blender 4.5\blender.exe" --factory-startup --background --python-exit-code 1 --python tests/run_headless_tests.py
  ```

### 3. Validação e Build do Pacote `.zip` da Extensão
```bash
# Validar manifesto
blender --command extension validate isosketch_3d

# Construir pacote instalável em dist/
mkdir -p dist
blender --command extension build --source-dir isosketch_3d --output-dir dist
```
*(No macOS ou Windows, substitua `blender` pelo caminho do executável se não estiver no `PATH`.)*

---

## Checklist Rápido Antes do PR

- [ ] `python3 -m unittest discover -s tests/unit -v` passou 100%.
- [ ] `tests/run_headless_tests.py` no Blender 4.5 LTS passou 100%.
- [ ] `blender --command extension validate isosketch_3d` passou sem erros.
- [ ] Strings de interface novas estão em Inglês e traduzidas em `isosketch_3d/i18n/pt_br.py`.
- [ ] Nenhuma dependência externa ou API legada (`bgl`, `export_mesh.stl`) foi introduzida.
