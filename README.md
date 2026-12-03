# IsoSketch 3D (`isosketch_3d`)

![Blender](https://img.shields.io/badge/Blender-4.5.17%20LTS-orange)
![Release](https://img.shields.io/badge/Version-v1.1.0-brightgreen)
![License](https://img.shields.io/badge/License-GPL--3.0--or--later-blue)

> 🇺🇸 **English readers:** An international English translation of this README is available at **[README.en.md](./README.en.md)**.

**IsoSketch 3D** é uma extensão open-source para **Blender 4.5+ (desenvolvida no Blender 4.5.17 LTS)** projetada para modelagem direta de peças funcionais e técnicas para **impressão 3D**. Inspirado no fluxo ágil do **SketchUp**, o plugin combina desenho 2D coplanar com divisão automática de faces (*Auto-Split*), *Push-Pull* inteligente com furo passante automático (*Through-Cut*), motor de inferência/snap em milímetros, entrada numérica ao vivo (VCB), diagnóstico de imprimibilidade e exportação calibrada **1:1 em milímetros** (`.3mf` e `.stl`), com **zero dependências externas**.

---

## Como Instalar o Plugin no Blender (Mac, Linux e Windows)

> [!WARNING]
> **Aviso Importante sobre Plataforma de Desenvolvimento e Compatibilidade:**  
> Este plugin foi **desenvolvido e testado exclusivamente no Blender 4.5.17 LTS para Mac Intel (`x86_64`)**.  
> Embora o código siga estritamente as APIs portáteis do Blender 4.5+ (sem bibliotecas externas e com shaders compatíveis com Metal, Vulkan e OpenGL), **o funcionamento em outras plataformas — incluindo Mac Apple Silicon (`arm64`), Linux e Windows — não é assegurado e sim presumido**.  
> Se você testar em outro sistema operacional, arquitetura ou backend gráfico, conte sua experiência abrindo uma [Issue](../../issues)!

### Pré-requisitos
- **Blender 4.5.0 ou superior** (recomendado: **Blender 4.5.17 LTS**).
- Nenhuma dependência externa (`pip`, Python extra ou *wheels*) é necessária.

### Passo 1 — Obter ou Gerar o Pacote `.zip` da Extensão

As versões publicadas ficam em **Releases**. Para gerar o pacote da versão atual a partir do código-fonte, use o próprio Blender.

#### macOS (Mac Intel / Apple Silicon)
```bash
git clone https://github.com/ymtec90/isosketch_3d.git
cd isosketch_3d
mkdir -p dist
/Applications/Blender.app/Contents/MacOS/blender --command extension build --source-dir isosketch_3d --output-dir dist
```
*(Se o `Blender.app` estiver em outra pasta, ajuste o caminho até o binário `Contents/MacOS/blender`.)*

#### Linux
```bash
git clone https://github.com/ymtec90/isosketch_3d.git
cd isosketch_3d
mkdir -p dist
blender --command extension build --source-dir isosketch_3d --output-dir dist
```
*(Caso o Blender tenha sido baixado como tarball portátil, use `/caminho/para/blender-4.5.17-linux-x64/blender` no lugar de `blender`.)*

#### Windows (PowerShell)
```powershell
git clone https://github.com/ymtec90/isosketch_3d.git
cd isosketch_3d
New-Item -ItemType Directory -Force -Path dist | Out-Null
& "C:\Program Files\Blender Foundation\Blender 4.5\blender.exe" --command extension build --source-dir isosketch_3d --output-dir dist
```
*(Ajuste o caminho do `blender.exe` caso sua instalação do Blender 4.5 LTS esteja em outro diretório ou instalada via Steam/Microsoft Store.)*

Em todas as plataformas, o arquivo instalável será criado em `dist/isosketch_3d-1.1.0.zip`.

### Passo 2 — Instalar o `.zip` no Blender (Interface Gráfica)

O processo dentro do Blender é idêntico no **Mac**, **Linux** e **Windows**:

1. Abra o **Blender 4.5+**.
2. Acesse **Edit > Preferences...** (no macOS, também via **Blender > Settings...** / `Cmd + ,`).
3. Na barra lateral esquerda das preferências, clique em **Get Extensions**.
4. Clique no ícone de seta para baixo (**⌄**) no canto superior direito da aba *Get Extensions* e escolha **Install from Disk...**  
   *(Alternativa rápida: arraste e solte o arquivo `isosketch_3d-1.1.0.zip` diretamente sobre a janela do Blender.)*
5. Selecione `dist/isosketch_3d-1.1.0.zip` e confirme em **Install from Disk**.
6. Certifique-se de que a caixa de seleção ao lado de **IsoSketch 3D** esteja marcada (ativada).

### Passo 3 — Primeiros Passos na Viewport 3D

1. Na Vista 3D, pressione **`F3`** e execute **Nova cena em milímetros** (*New Millimeter Scene*) para começar com uma cena vazia. Para trabalhar numa cena existente, use **Abrir IsoSketch** (*Open IsoSketch*) e configure os milímetros explicitamente se o painel indicar outra escala.
2. No workspace **IsoSketch**, pressione **`R`**, clique no primeiro canto, aponte para o canto oposto, digite **`40;30`** e pressione **`Enter`**. Para corrigir o tamanho, digite outro par antes de começar outro desenho.
3. Pressione **`P`**, clique na face do retângulo, puxe para cima, digite **`15`** e pressione **`Enter`**. Pressione **`C`**, desenhe um círculo de raio **`5`** na face superior e use **`P`** com **`-15`** na face do círculo para abrir o furo.
4. No painel **IsoSketch 3D**, execute **Analisar Malha** e depois **Exportar para Impressão 3D**. O formato padrão é 3MF em escala 1:1.

Mova o ponteiro com **`O`** pressionada para orbitar, **`H`** para deslocar a vista ou **`Z`** para ajustar o zoom. Use **`Shift+Z`** para enquadrar tudo. Os gestos nativos de mouse e trackpad continuam disponíveis. O controle **Atalhos do SketchUp** no painel ativa ou desativa as teclas do workspace.

### Status da v1.1

- [x] RF-01 — Workspace dedicado, cena vazia em milímetros e comandos locais de câmera.
- [x] RF-02 — Ativação de ferramentas e seleção por clique.
- [x] RF-04 — Entrada de medidas com pós-ajuste e transição entre ferramentas.
- [x] RNF-01 — Benchmark headless de inferência abaixo de 16 ms em 51.200 faces.
- [x] Primeira peça automatizada — Desenho, furo passante, diagnóstico e exportação 3MF validados na viewport.
- [ ] Jornada da primeira peça — Teste com usuários conforme o PRD.
- [ ] Homologação da viewport em outros sistemas e backends gráficos.

---

## Estrutura e Funcionamento do Plugin

O **IsoSketch 3D** foi projetado em camadas desacopladas para manter precisão milimétrica, geometria *manifold* e compatibilidade gráfica:

- **Como funciona na prática:** Ao desenhar com as ferramentas 2D (`core/inference.py` + `geometry/auto_split.py`), um sistema de coordenadas 2D local é projetado sobre o plano `Z=0` ou sobre qualquer face sob o cursor. Contornos fechados dividem faces coplanares automaticamente e conectam furos internos com *bridge edges* mínimas. Em seguida, **Push-Pull** (`geometry/push_pull.py`) extruda faces 2D em sólidos fechados, cria recessos ou abre furos passantes automáticos (*Through-Cut*), enquanto o **Manifold Guard** (`geometry/manifold_guard.py`) higieniza a topologia. Antes de imprimir, o módulo `print3d/` verifica furos, normais, paredes finas e *overhangs*, oferece auto-reparo em 1 clique e exporta `.3mf` ou `.stl` exatamente em **1:1 mm**.
- **Documentação Técnica Dedicada:**
  - **[docs/FOUNDATIONS.md](./docs/FOUNDATIONS.md)** — Os 7 alicerces técnicos e matemáticos do plugin (calibração 1:1 mm, *Auto-Split* com *bridge edges*, *Manifold Guard*, `BVHTree`, VCB e shaders GPU portáteis).
  - **[docs/STRUCTURE.md](./docs/STRUCTURE.md)** — Diagramas Mermaid da arquitetura em camadas, fluxo de dados e árvore completa de diretórios/módulos.
  - **[PRD.md](./PRD.md)** — Especificação completa de requisitos funcionais e não-funcionais do produto.
  - **[AGENTS.md](./AGENTS.md)** — Regras e invariantes de engenharia para Blender 4.5.17 LTS.

---

## Contribua com o Projeto! (Issues e Pull Requests)

O **IsoSketch 3D** é um projeto aberto e **chamamos makers, desenvolvedores Python/Blender e entusiastas de impressão 3D para construir a evolução da ferramenta conosco**!

Você pode contribuir abrindo **Issues** e enviando **Pull Requests (PRs)**:
- **Abra uma [Issue](../../issues)** para relatar bugs, compartilhar resultados de testes em **Mac Apple Silicon, Linux ou Windows** (Vulkan/OpenGL/Metal), enviar feedback de fatiadores (Bambu Studio, OrcaSlicer, PrusaSlicer, Cura) ou sugerir novas ferramentas.
- **Envie um [Pull Request (PR)](../../pulls)** com correções, melhorias de inferência/geometria, traduções, testes ou novos recursos.

👉 Leia o guia completo com regras de código, comandos de teste e checklist antes de enviar seu PR em **[CONTRIBUTING.md](./CONTRIBUTING.md)**.

---

## Transparência sobre Uso de Inteligência Artificial

> [!NOTE]
> **Transparência sobre o uso de IA neste projeto:**  
> Este projeto utiliza ferramentas de **Inteligência Artificial** como apoio na elaboração da especificação técnica ([PRD.md](./PRD.md)), estruturação da documentação, definição de *skills*/*agents* de governança e auxílio na escrita e revisão de código e testes.  
> Todas as decisões de produto, requisitos funcionais, escolhas arquiteturais, revisão crítica e validação final das peças e testes são dirigidas, auditadas e aprovadas por responsáveis humanos.

---

## Licença

Este projeto é distribuído sob a licença **GNU General Public License v3.0 or later (`SPDX:GPL-3.0-or-later`)** — compatível com o ecossistema Blender e a Blender Extensions Platform. Consulte o arquivo [LICENSE](./LICENSE) para mais detalhes.
