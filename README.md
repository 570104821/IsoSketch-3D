# IsoSketch 3D (`isosketch_3d`)

![Blender](https://img.shields.io/badge/Blender-4.5.17%20LTS-orange)
![Release](https://img.shields.io/badge/Version-MVP%20v1.0.0-brightgreen)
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

Você pode baixar o arquivo `isosketch_3d-1.0.0.zip` na página de **Releases** do repositório ou gerar o pacote localmente a partir do código-fonte usando o próprio Blender:

#### macOS (Mac Intel / Apple Silicon)
```bash
git clone https://github.com/<seu-usuario>/isosketch_3d.git
cd isosketch_3d
mkdir -p dist
/Applications/Blender.app/Contents/MacOS/blender --command extension build --source-dir isosketch_3d --output-dir dist
```
*(Se o `Blender.app` estiver em outra pasta, ajuste o caminho até o binário `Contents/MacOS/blender`.)*

#### Linux
```bash
git clone https://github.com/<seu-usuario>/isosketch_3d.git
cd isosketch_3d
mkdir -p dist
blender --command extension build --source-dir isosketch_3d --output-dir dist
```
*(Caso o Blender tenha sido baixado como tarball portátil, use `/caminho/para/blender-4.5.17-linux-x64/blender` no lugar de `blender`.)*

#### Windows (PowerShell)
```powershell
git clone https://github.com/<seu-usuario>/isosketch_3d.git
cd isosketch_3d
New-Item -ItemType Directory -Force -Path dist | Out-Null
& "C:\Program Files\Blender Foundation\Blender 4.5\blender.exe" --command extension build --source-dir isosketch_3d --output-dir dist
```
*(Ajuste o caminho do `blender.exe` caso sua instalação do Blender 4.5 LTS esteja em outro diretório ou instalada via Steam/Microsoft Store.)*

Em todas as plataformas, o arquivo instalável será criado em `dist/isosketch_3d-1.0.0.zip`.

### Passo 2 — Instalar o `.zip` no Blender (Interface Gráfica)

O processo dentro do Blender é idêntico no **Mac**, **Linux** e **Windows**:

1. Abra o **Blender 4.5+**.
2. Acesse **Edit > Preferences...** (no macOS, também via **Blender > Settings...** / `Cmd + ,`).
3. Na barra lateral esquerda das preferências, clique em **Get Extensions**.
4. Clique no ícone de seta para baixo (**⌄**) no canto superior direito da aba *Get Extensions* e escolha **Install from Disk...**  
   *(Alternativa rápida: arraste e solte o arquivo `isosketch_3d-1.0.0.zip` diretamente sobre a janela do Blender.)*
5. Selecione `dist/isosketch_3d-1.0.0.zip` e confirme em **Install from Disk**.
6. Certifique-se de que a caixa de seleção ao lado de **IsoSketch 3D** esteja marcada (ativada).

### Passo 3 — Primeiros Passos na Viewport 3D

1. Pressione **`N`** na *3D Viewport* e abra a aba **IsoSketch 3D**.
2. Clique em **Setup Millimeters (1:1)** (ou **Create Clean Workspace** para abrir um espaço de trabalho isométrico ortográfico dedicado).
3. Na barra lateral esquerda (**`T`**), selecione qualquer ferramenta **IsoSketch** (`IsoSelect`, `IsoLine`, `IsoRect`, `IsoCircle`, `IsoOffset`, `IsoPushPull`, `IsoBevel`, `IsoTape`) tanto em *Object Mode* quanto em *Edit Mode*.
4. *(Opcional)* Em **Preferences > Add-ons / Get Extensions > IsoSketch 3D**, ative **Use SketchUp Keymap** se desejar usar atalhos de tecla única (`L`, `R`, `C`, `F`, `P`, `B`, `T`, `Space`) sem alterar seus atalhos padrão quando desativado.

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
