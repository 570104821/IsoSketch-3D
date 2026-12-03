---
name: headless-blender-testing
description: >-
  Use this skill when writing or running unit tests, Blender 4.5.17 LTS headless integration tests
  and viewport regression tests, maintaining GitHub Actions validation, verifying manifold/scale
  invariants, or updating README.md tracking.
---

# Headless Testing & Objective Tracking

Fluxo padrão de verificação automatizada para o **IsoSketch 3D** e atualização de progresso do projeto.

## Steps

1. **Testes Unitários em Python Puro (`tests/unit/`)**
   - Testar módulos independentes de `bpy`: parser do VCB (`core/vcb.py`), matemática de projeção 2D (`geometry/plane.py`) e validade de XML/ZIP do escritor 3MF.
   - Executar com `python3 -m unittest discover -s tests/unit`.

2. **Testes de Integração Headless no Blender (`tests/headless/`)**
   - Executar via:
     `blender --background --factory-startup --python-exit-code 1 --python tests/run_headless_tests.py`
   - Cobrir obrigatoriamente os cenários do PRD (Seção 9.2):
     1. Setup `mm` (`scale_length == 0.001`, `length_unit == 'MILLIMETERS'`).
     2. Criação automática de sólido + Auto-Split por Offset/Retângulo/Círculo.
     3. Push-Pull positivo, recesso e *Through-Cut* (furo passante) validando `is_manifold == True` e `is_boundary == False`.
     4. Chanfro `45°` mantendo topologia manifold.
     5. Diagnóstico de parede fina (`< 0.8 mm`) e overhang (`> 45°`).
     6. Round-trip de exportação STL e 3MF verificando bounding box em `mm` dentro de `±0.001 mm`.
   - O runner headless deve encerrar com código de saída diferente de zero (`sys.exit(1)`) caso qualquer asserção falhe.

3. **Auditoria Estática de Conformidade**
   - Garantir que nenhum módulo importe `bgl` ou use `bpy.ops.export_mesh.stl`.
   - Garantir que não existam dependências externas não-stdlib fora das APIs nativas do Blender.

4. **Atualização do Tracking no `README.md`**
   - Sempre que uma tarefa, requisito (`RF-*` / `RNF-*`) ou fase for concluída e validada pelos testes, atualizar os checkboxes `[x]` e a tabela de progresso no `README.md`.

## CI e regressões de viewport

- Execute `blender --factory-startup --enable-event-simulate --python-exit-code 1 --python tests/run_viewport_tests.py` em instância gráfica descartável para verificar workspace, atalhos, VCB, Undo/Redo e a primeira peça em 3MF.
- O workflow `.github/workflows/ci-cd.yml` roda as suítes unitária, headless e de viewport em Ubuntu 24.04 com Blender 4.5.17 LTS. A viewport usa Xvfb e OpenGL por software. Para reproduzir uma falha da CI, use a etapa e o ambiente registrados nos logs.
- Acrescente cobertura à suíte correspondente quando mudar um critério de aceitação. Preserve a verificação manifold, o limite de latência e a tolerância de exportação do PRD.

## Verification

- Registrar no output final o comando exato executado, quantidade de casos executados e passados, sem omitir falhas ou testes ignorados.
