# PRD — IsoSketch 3D (`isosketch_3d`)

**Produto:** IsoSketch 3D (Extensão para Blender)  
**Identificador da Extensão:** `isosketch_3d`  
**Versão Alvo do Blender:** `4.5.17 LTS` (`blender_version_min = "4.5.0"`)  
**Versão do Documento:** `1.1.1`\
**Data:** 2026-12-02\
**Licença Prevista:** `SPDX:GPL-3.0-or-later`  
**Idioma da Interface:** Inglês (padrão) + Português-BR completo (`bpy.app.translations`)

---

## 1. Visão Geral e Metadados do Produto

### 1.1 Resumo Executivo
O **IsoSketch 3D** é uma extensão moderna para o **Blender 4.5.17 LTS** projetada para transformar a criação de **peças funcionais e técnicas para impressão 3D** (caixas, suportes, organizadores, adaptadores, tampas e gabaritos) em um fluxo direto, tátil e previsível inspirado na filosofia do **SketchUp**.

Ao unir o desenho **2D coplanar com divisão automática de faces (Auto-Split)**, o **Push-Pull inteligente com furo passante automático (Through-Cut)** e um **Motor de Inferência e Snap em milímetros**, o plugin elimina a fricção típica da modelagem poligonal tradicional do Blender (alternância constante entre *Object Mode* e *Edit Mode*, extrusões que deixam faces internas ou não-manifold, configuração manual de escala para slicers e falta de feedback visual de inferência).

### 1.2 O Problema
Makers e projetistas de impressão 3D que migram do SketchUp (ou buscam rapidez para modelagem prismática/ortogonal) enfrentam quatro barreiras recorrentes no Blender padrão:
1. **Fricção de fluxo:** desenhar um perfil fechado sobre uma face existente e extrudá-lo para dentro como um furo passante exige múltiplas etapas (`K`/`I`/`E`/`X`/Bridge/Merge) e frequentemente gera geometria duplicada ou não-manifold.
2. **Escala e unidades para impressão 3D:** o Blender usa metros como padrão (`scale_length = 1.0`). Trabalhar em milímetros exige ajustar *Unit Scale*, *Grid Scale*, *Clip Start/End* e lembrar fatores de escala na exportação para não gerar peças 1000× maiores ou menores no slicer.
3. **Ausência de inferência visual estilo SketchUp:** o snap nativo do Blender é poderoso, mas carece de inferência contextual imediata por *hover* (projeção ortogonal de vértices, alinhamento paralelo/perpendicular, trava instantânea de eixos nas setas e entrada numérica contínua via teclado — *Value Control Box*).
4. **Confiabilidade para impressão 3D:** operações destrutivas rápidas podem criar normais invertidas, vértices sobrepostos, paredes finas abaixo do bico da impressora ou *overhangs* extremos que só são descobertos tarde demais no fatiador.

### 1.3 Proposta de Valor
Entregar, dentro do **Blender 4.5.17 LTS**, uma experiência nativa de **modelagem direta em BMesh** com **zero dependências externas**, empacotada no padrão oficial `blender_manifest.toml`, que garante:
- **Produtividade imediata:** iniciar a cena pronta em `mm` e vista isométrica ortográfica em 1 clique.
- **Geometria previsível e limpa:** cada operação 2D/3D respeita regras de *Manifold Guard* para manter sólidos fechados (*watertight*).
- **Exportação 1:1 sem surpresas:** saída pronta para Bambu Studio, OrcaSlicer, PrusaSlicer e Cura em `.stl` (C++ nativo) e `.3mf` (Python puro).

### 1.4 Metadados Técnicos da Extensão

| Campo | Valor Especificado |
| :--- | :--- |
| **Nome de Exibição** | IsoSketch 3D |
| **ID (`blender_manifest.toml`)** | `isosketch_3d` |
| **Tipo** | `add-on` (Blender Extensions Platform) |
| **Schema** | `1.0.0` |
| **Blender Mínimo** | `4.5.0` (homologado para `4.5.17 LTS`) |
| **Dependências Externas** | Nenhuma (Python stdlib + `bpy`, `bmesh`, `mathutils`, `gpu`, `gpu_extras`, `blf`) |
| **Backends Gráficos Alvo** | Vulkan, Metal (macOS) e OpenGL |
| **Licença** | `SPDX:GPL-3.0-or-later` |

---

## 2. Objetivos, Não-Objetivos (Escopo Negativo) e Métricas de Sucesso

### 2.1 Objetivos do Produto (MVP v1.0)
1. **Reduzir o tempo de modelagem de peças prismáticas em mm:** permitir criar uma caixa com parede, divisórias, furo passante e chanfro na base em menos de 3 minutos sem sair da barra de ferramentas do IsoSketch 3D.
2. **Garantir integridade geométrica para impressão 3D:** assegurar topologia *manifold* e normais consistentes em 100% das operações válidas de Push-Pull, Auto-Split e Bevel.
3. **Fidelidade de escala 1:1:** eliminar erros de escala `1000×` ou `0.001×` na exportação para `.stl` e `.3mf`.
4. **Experiência fluida em 60 FPS:** manter o motor de inferência (`BVHTree`) e o overlay `gpu` responsivos durante o movimento do mouse.

### 2.2 Métricas de Sucesso

A v1.1 prioriza a primeira peça funcional de quem conhece SketchUp e está começando no Blender. Em uma sessão com seis pessoas desse perfil, pelo menos cinco devem concluir a jornada da §9.3 em até dez minutos, usando o desenho cotado e o enunciado da tarefa. Registrar tempo, trocas manuais de modo e pontos de abandono. A meta original de três minutos na tarefa do MVP continua como referência para usuários experientes.

| Métrica | Meta MVP v1.0 | Forma de Medição |
| :--- | :--- | :--- |
| **Latência do Motor de Snap/Inferência** | `< 16 ms` por frame em malhas até 50.000 faces | Benchmark em cena sintética + profiler Python |
| **Integridade Manifold Pós-Operação** | `100%` manifold em suíte de casos padrão (extrusão, recesso, furo passante, offset, chanfro) | Testes automatizados headless verificando `is_manifold` e `is_boundary == False` |
| **Precisão Dimensional na Exportação** | Erro `<= ±0.001 mm` nas dimensões da bounding box em STL e 3MF | Testes headless lendo STL/3MF exportados e comparando bounding box |
| **Compatibilidade de Backend GPU** | `0` chamadas a `bgl` ou shaders legados; renderização idêntica em Metal, Vulkan e OpenGL | Auditoria estática + teste visual em macOS (Metal) e Linux/Windows (Vulkan/OpenGL) |
| **Peso e Dependências** | `< 500 KB` compactado; `0` wheels ou pacotes pip externos | Inspeção do `.zip` gerado por `blender --command extension build` |

### 2.3 Não-Objetivos (Escopo Negativo do MVP v1.0)
Para manter o núcleo estável, leve e previsível, os seguintes itens estão **explicitamente fora do MVP v1.0**:
- **Modelagem orgânica, escultura ou subdivisão (Sub-D).**
- **Árvore paramétrica baseada em histórico (estilo Fusion 360 / FreeCAD):** a modelagem é direta e destrutiva em `BMesh`.
- **Operações booleanas entre múltiplos sólidos no MVP:** ficam planejadas para a Fase 4 (v1.1/v2.0).
- **Ferramentas avançadas de curva/array (Arco 2/3 pontos, Follow-Me, Array linear/radial `*N` / `/N`, Shell/Oco automático):** planejadas para o pós-MVP (Fase 4).
- **Roscas helicoidais automáticas ou fatiamento G-code interno:** o plugin prepara e exporta sólidos para fatiadores externos.

---

## 3. Personas e Jornadas Principais

### 3.1 Personas

1. **Marcos, o Maker Ex-Usuário de SketchUp (Persona Primária)**
   - **Contexto:** projeta suportes de parede, caixas de eletrônica, adaptadores de aspirador e organizadores de gaveta para imprimir em sua impressora FDM (220×220×250 mm ou 256×256×256 mm).
   - **Dores:** acha o SketchUp Free limitado na exportação e propenso a erros não-manifold, mas sente a curva do Blender muito íngreme para medidas exatas e furos rápidos.
   - **Expectativa:** clicar na ferramenta de Retângulo, digitar `80,50`, extrudar `30` com Push-Pull, desenhar um retângulo interno com Offset de `2.4`, empurrar `-27.6` para criar cavidade, desenhar um círculo de raio `4` na parede e empurrar até a face oposta para abrir o furo passante.

2. **Clara, Usuária de Blender para Peças Funcionais (Persona Secundária)**
   - **Contexto:** já domina navegação básica no Blender 4.5 LTS, mas perde tempo configurando unidades em milímetros, aplicando escalas e limpando vértices duplicados antes de exportar para o OrcaSlicer/Bambu Studio.
   - **Dores:** não quer perder os atalhos nativos do Blender, mas deseja ferramentas modais rápidas estilo CAD direto na *WorkSpaceTool* e diagnóstico imediato de espessura de parede e *overhangs*.
   - **Expectativa:** manter os atalhos padrão do Blender fora do workspace IsoSketch e poder desligar o perfil de atalhos nesse workspace, isolar peças como novos sólidos e exportar em `.3mf` com 1 clique.

### 3.2 Jornada Ponta a Ponta do Usuário

Na Vista 3D, **Nova cena em milímetros** cria uma cena vazia e abre o workspace IsoSketch. **Abrir IsoSketch** mantém a cena atual. Dentro do workspace, o usuário escolhe a ferramenta pela barra ou por atalho, clica na geometria e digita medidas quando precisa de precisão. A instrução na viewport muda com a etapa ativa.

```mermaid
flowchart LR
    A["1. Setup da Cena<br/>(mm + Vista Isométrica + Volume Impressora)"] --> B["2. Outline 2D<br/>(Retângulo/Linha/Círculo/Offset + Snap/VCB)"]
    B --> C["3. Auto-Split Coplanar<br/>(Subdivide face existente mantendo topologia limpa)"]
    C --> D["4. Modelagem 3D<br/>(Push-Pull / Furo Passante / Chanfro 45°)"]
    D --> E["5. Diagnóstico 3D Print<br/>(Manifold, Paredes Finas, Overhangs > 45°)"]
    E --> F["6. Exportação 1:1<br/>(STL C++ ou 3MF XML em mm -> Slicer)"]
```

---

## 4. Requisitos Funcionais Detalhados (`RF-01` a `RF-07`)

### `RF-01` — Setup de Cena em Milímetros, Câmera Isométrica e Volume da Impressora

**Descrição:** O plugin deve configurar e manter um ambiente de trabalho calibrado em milímetros e vista ortográfica/isométrica para peças funcionais.

| ID | Requisito | Detalhamento Técnico |
| :--- | :--- | :--- |
| `RF-01.1` | **Setup Automático em `mm`** | Operador "Setup Milímetros (IsoSketch)" configura: `unit_settings.system = 'METRIC'`, `length_unit = 'MILLIMETERS'`, `scale_length = 0.001` (1 Blender Unit = 1 mm), `space.overlay.grid_scale = 1.0`, `grid_subdivisions = 10`, `space.clip_start = 0.1`, `space.clip_end = 10000.0`. |
| `RF-01.2` | **Presets de Vista Isométrica Ortográfica** | Botões e ações para alternar rapidamente para vista **Ortográfica** nos 4 quadrantes isométricos clássicos (`NE`, `NO`, `SE`, `SO` — elevação ~35.264° e azimute ±45°/±135°) além de **Topo (+Z)**, **Frente (-Y)** e **Direita (+X)** com enquadramento opcional na seleção. |
| `RF-01.3` | **Guia Visual do Volume da Impressora** | Overlay GPU opcional (não exportável, não selecionável) exibindo a caixa delimitadora da mesa de impressão centrada em `(0, 0, 0)` ou a partir da origem. Presets embutidos: `180×180×180 mm` (A1 Mini), `220×220×250 mm` (Ender-3), `256×256×256 mm` (Bambu X1/P1/A1) e dimensões `X/Y/Z` customizáveis. |

**Critérios de Aceite (`RF-01`):**
- **Abrir IsoSketch** reutiliza o workspace dedicado e preserva unidades e objetos da cena atual. Uma cena em outra escala exige a ação explícita **Configurar Milímetros** para modelar no workspace.
- **Nova cena em milímetros** abre uma cena vazia calibrada em 1:1, com a cena original disponível no seletor de cenas. A vista começa em isometria ortográfica, com a barra e o painel IsoSketch visíveis.
- Ao acionar o Setup em `mm`, um cubo criado com dimensões `20 × 20 × 20` exibe exatamente `20 mm` no painel *Item > Dimensions* e ocupa 2 células principais de `10 mm` no grid.
- A vista isométrica coloca o viewport em modo `'ORTHO'` sem distorção perspectiva e sem *clipping* ao aproximar detalhes de `0.5 mm`.
- A caixa visual da impressora nunca aparece na lista de objetos exportáveis em STL/3MF.

---

### `RF-02` — Fluxo Unificado de Sólidos e Modos (Object / Edit Mode)

**Descrição:** As ferramentas do IsoSketch 3D devem operar de forma contínua para o usuário, eliminando trocas manuais repetitivas entre *Object Mode* e *Edit Mode* e evitando a mistura indesejada de peças separadas ("geometria grudenta").

| ID | Requisito | Detalhamento Técnico |
| :--- | :--- | :--- |
| `RF-02.1` | **Transição Transparente de Modo** | Ao ativar qualquer ferramenta do IsoSketch (`WorkSpaceTool`) em *Object Mode* ou *Edit Mode*: (a) se existir objeto Mesh ativo e o usuário clicar sobre ele, opera diretamente nele (entrando em *Edit Mode* automaticamente se necessário ou editando via BMesh sincronizado); (b) se não houver objeto ativo ou o usuário clicar no plano base vazio `Z=0`, cria automaticamente um novo objeto sólido `IsoSolid_XX` e inicia o desenho. |
| `RF-02.2` | **Isolamento de Sólidos ("Novo Sólido / Grupo")** | Botão/ação explícita **"Novo Sólido"** (e toggle opcional "Desenhar como Novo Sólido") que força a próxima operação 2D/3D a criar um objeto Mesh independente em vez de fundir na malha ativa, reproduzindo o isolamento de *Groups* do SketchUp. |
| `RF-02.3` | **Seleção Inteligente Estilo SketchUp** | Ferramenta de seleção integrada suportando: **1 clique** seleciona face ou aresta; **2 cliques** na face seleciona face + arestas de contorno; **3 cliques** seleciona toda a ilha conectada (*linked shell*). |

**Critérios de Aceite (`RF-02`):**
- Um clique sobre uma aresta seleciona a aresta, e um clique no interior de uma face seleciona a face. Dois cliques na mesma face selecionam também seu contorno. Três selecionam a ilha conectada.
- Em uma cena vazia, selecionar a ferramenta Retângulo e desenhar no plano `Z=0` cria um objeto Mesh válido sem exigir que o usuário crie um cubo antes ou mude de modo manualmente.
- Acionar "Novo Sólido" garante que um suporte desenhado encostado em uma caixa existente permaneça um objeto independente na *Outliner*, podendo ser movido ou ocultado separadamente.

---

### `RF-03` — Motor de Inferência e Snap (`Inference Engine`)

**Descrição:** Motor geométrico em tempo real baseado em `mathutils.bvhtree.BVHTree` e projeção de tela para identificar pontos de captura, alinhamentos e travas de eixo com feedback visual imediato via `gpu`.

#### Hierarquia de Prioridades de Snap (maior para menor)
1. **Endpoint (Vértice):** indicador quadrado **Verde** (`#22C55E`) — raio de captura padrão `12 px`.
2. **Interseção (Aresta × Aresta / Guia × Aresta):** indicador X **Laranja** (`#F97316`) — raio `11 px`.
3. **Centro de Círculo / Arco Poligonal:** indicador círculo **Magenta** (`#EC4899`) — raio `11 px` (detectado por metadado de atributo ou análise de loop regular coplanar).
4. **Midpoint (Ponto Médio de Aresta):** indicador losango/círculo **Ciano** (`#06B6D4`) — raio `10 px`.
5. **On Edge / On Guide (Sobre Aresta ou Linha-Guia):** indicador quadrado/cruz **Vermelho** (`#EF4444`) para aresta e **Cinza Escuro** (`#64748B`) para guia — raio `8 px`.
6. **On Face (Sobre Face):** indicador losango **Azul** (`#3B82F6`) com plano de trabalho alinhado à normal da face.
7. **Grid Milimétrico (Opcional) / Plano Base `Z=0`:** fallback quando o cursor está no vazio, com passo configurável (ex: `1.0 mm`, `0.5 mm`, `5.0 mm`).

#### Travamento de Eixos e Inferências Dinâmicas
- **Travamento Explícito por Teclas:**
  - `Right Arrow` → trava eixo **X** (linha-guia **Vermelha**).
  - `Left Arrow` → trava eixo **Y** (linha-guia **Verde**).
  - `Up Arrow` → trava eixo **Z** (linha-guia **Azul**).
  - `Down Arrow` → trava direção **Paralela / Perpendicular** à aresta ou normal da face sob o cursor (**Magenta**).
  - Pressionar a mesma seta novamente destrava o eixo.
- **Travamento Contextual por `Shift`:** segurar `Shift` trava a inferência ativa atual (eixo, plano da face ou direção paralela/perpendicular), permitindo mover o cursor para outro vértice de referência a fim de alinhar altura ou comprimento exatamente a ele.
- **Inferência por Hover (Alinhamento & Projeção):** passar o mouse sobre um vértice ou aresta por ~`250 ms` (ou ao mover próximo aos eixos X/Y/Z a partir do ponto inicial) exibe linhas pontilhadas de projeção (`From Point`, alinhamento X/Y/Z, `Parallel`, `Perpendicular` em magenta).

**Critérios de Aceite (`RF-03`):**
- Ao desenhar uma linha e pressionar `Right Arrow`, o cursor é projetado estritamente sobre o eixo X global (ou local do plano) independentemente da inclinação da câmera.
- Segurar `Shift` sobre um eixo e clicar em um vértice distante projeta a posição exata daquele vértice sobre o eixo travado (alinhamento exato).
- O label textual curto do snap (ex: `Endpoint`, `Midpoint`, `On Face`, `X Axis`) é renderizado discretamente próximo ao cursor sem quedas perceptíveis de framerate (`< 16 ms`).

---

### `RF-04` — VCB (Value Control Box) e Entrada Numérica ao Vivo

**Descrição:** Caixa de entrada numérica estilo SketchUp exibida no canto inferior direito do viewport 3D (e espelhada dinamicamente ao lado do cursor quando ativa), permitindo digitar medidas exatas sem precisar clicar em campos de texto.

| ID | Requisito | Detalhamento Técnico |
| :--- | :--- | :--- |
| `RF-04.1` | **Captura Direta de Teclado** | Durante qualquer operador modal ativo (Linha, Retângulo, Círculo, Offset, Trena, Push-Pull, Bevel), teclas numéricas (`0–9`), separadores (`.`, `,`, `;`), sinal (`-`), sufixos (`s` para segmentos, `mm`/`cm`) e `Backspace` são interceptados pelo VCB. |
| `RF-04.2` | **Parser Flexível (PT-BR e EN)** | Suporta: valor único (`15`, `12.5`, `12,5` quando não há segundo argumento, `-8`), par de dimensões (`20,30`, `20;30`, `20.5;30.2`), segmentos (`24s`, `6s`), e unidades explícitas (`2cm` → `20 mm`). |
| `RF-04.3` | **Edição Pós-Confirmação Imediata** | Assim como no SketchUp, imediatamente após finalizar um Retângulo, Círculo, Offset ou Push-Pull por clique, o operador mantém uma janela de "pós-ajuste" até que outra ferramenta seja acionada ou um novo clique comece outra geometria: digitar um novo valor + `Enter` redimensiona a operação recém-executada sem precisar dar `Ctrl+Z`. |

**Critérios de Aceite (`RF-04`):**
- O primeiro clique na geometria inicia a ferramenta ativa. Um clique de confirmação ou uma medida seguida de `Enter` aplica a operação. Trocar de ferramenta descarta a prévia em curso e conserva a última operação confirmada.
- O próximo desenho e a troca de ferramenta encerram o pós-ajuste. Uma operação e todos os seus pós-ajustes ocupam um único passo da pilha de Undo.
- Desenhar um retângulo arrastando em qualquer direção, digitar `40;25` (ou `40,25`) e pressionar `Enter` cria exatamente um retângulo de `40.000 mm × 25.000 mm` mantendo o quadrante da direção do mouse. Com vírgulas decimais, separe os dois valores com ponto e vírgula, como em `40,5;25,2`.
- Pressionar `Esc` limpa apenas o buffer do VCB se houver texto digitado; um segundo `Esc` cancela a operação atual.

---

### `RF-05` — Ferramentas de Desenho 2D (Outline 2D) com Auto-Split

Todas as ferramentas 2D operam no plano inferido (plano `Z=0` no vazio ou plano exato da face sob o ponto inicial) e aplicam **Auto-Split Coplanar** quando desenhadas sobre faces existentes.

#### Regras do Kernel de Auto-Split Coplanar em `BMesh`
1. **Corte de Arestas (Edge Splitting):** qualquer novo segmento que cruze ou termine sobre uma aresta existente subdivide a aresta no ponto exato de interseção (`epsilon = 1e-4 mm`).
2. **Detecção e Divisão de Faces:** quando um contorno fechado é formado inteiramente dentro (ou atravessando) uma face coplanar existente, a face original é dividida em regiões disjuntas (ex: face externa com furo + face interna preenchida).
3. **Gerenciamento de Furos Internos no BMesh (Bridge Edges):** como o `BMesh` do Blender não admite uma face poligonal com um contorno interno desconectado sem arestas de ligação, o kernel deve criar automaticamente **o mínimo necessário de arestas de ponte (*bridge edges*)** entre o loop interno e o contorno externo, mantendo a geometria 100% válida e coplanar. A face interna resultante permanece individualmente selecionável e extrudável pelo Push-Pull.
4. **Sem Duplicatas:** vértices coincidentes dentro da tolerância `1e-4 mm` são fundidos automaticamente; arestas colineares sobrepostas não são duplicadas.

#### Ferramentas 2D do MVP

| Ferramenta | Comportamento Principal | Modificadores & VCB |
| :--- | :--- | :--- |
| **Linha / Polilinha** | Desenha segmentos contínuos entre cliques. Ao fechar um loop coplanar (ou conectar duas arestas de uma face), gera/divide a face automaticamente. | `Enter`/duplo clique finaliza cadeia aberta; VCB aceita comprimento exato (`18.5`). |
| **Retângulo** | Cria retângulo alinhado aos eixos do plano ativo (ou alinhado aos eixos globais no plano base). | `Ctrl`/`Option` alterna modo **2 Pontos (canto a canto)** vs **Centralizado**; `Shift` trava proporção `1:1` (quadrado). VCB aceita `L,A` ou `L;A`. |
| **Círculo / Polígono** | Cria polígono regular inscrito (padrão `32` segmentos para furos suaves de impressão 3D; configurável). Alinha o primeiro vértice ao eixo local para garantir diâmetro exato nos eixos principais. | `Ctrl + Scroll` ou VCB (`24s`, `6s` para sextavado de porca M3/M4) ajusta segmentos; `Ctrl`/`Option` alterna entrada por **Raio** vs **Diâmetro**; VCB aceita valor numérico. |
| **Offset de Face / Contorno** | Seleciona face sob o cursor (ou arestas conectadas) e gera um contorno paralelo deslocado para dentro ou para fora, aplicando auto-split imediato na face. | **Clamping automático** contra inversão de arestas em deslocamentos internos excessivos; duplo clique repete o último valor de offset; VCB aceita distância (`2.4`). |
| **Trena & Linhas-Guia** | Mede distância exata entre dois pontos com feedback no VCB e cria linhas-guia infinitas (ou finitas) paralelas a uma aresta ou eixo. | `Ctrl`/`Option` alterna modo **Apenas Medir** vs **Criar Guia**; inclui operador "Limpar Todas as Guias"; guias são armazenadas separadamente para **nunca** interferirem na topologia manifold nem irem para o STL/3MF. |

**Critérios de Aceite (`RF-05`):**
- Desenhar um retângulo interno sobre a face superior de um bloco de `50 × 50 × 10 mm` gera duas faces selecionáveis independentemente (a borda externa e o retângulo interno) sem criar vértices soltos ou faces sobrepostas.
- Desenhar um círculo de `6s` (hexágono) e `32s` sobre uma face divide corretamente a face para posterior Push-Pull.
- Usar Offset de `2.0 mm` para dentro em uma face `20 × 20 mm` gera uma moldura exata de `2.0 mm` e um miolo central de `16 × 16 mm`.

---

### `RF-06` — Ferramentas 3D (Push-Pull e Chanfro/Filete)

#### `RF-06.1` — Push-Pull Inteligente Estilo SketchUp
Operador modal principal para dar volume, criar cavidades e abrir furos passantes em faces planas.

| Comportamento | Especificação Funcional |
| :--- | :--- |
| **1. Extrusão de Face 2D Isolada** | Se a face selecionada ainda não tem volume (pertence a um plano 2D sem espessura), extruda gerando um sólido fechado completo (cria tampa traseira e recalcula todas as normais para fora, nunca deixando caixa aberta). |
| **2. Extrusão Positiva / Recesso (Bolso)** | Em um sólido fechado: puxar ao longo da normal externa (`+`) expande o volume; empurrar para dentro (`-`) cria um rebaixo/bolso limpo mantendo paredes laterais manifold. |
| **3. Furo Passante Automático (*Through-Cut*)** | Ao empurrar uma face interna para dentro até coincidir (dentro da tolerância `1e-3 mm` ou ultrapassar) com uma face paralela oposta do mesmo sólido: realiza corte passante automático, remove as faces tampão coincidentes e conecta as arestas perimetrais formando um túnel/furo 100% manifold. |
| **4. Trava Contra Auto-Interseção** | Por padrão, impede que o recesso ultrapasse faces opostas não-paralelas ou colida com geometria interna invertendo normais (exibe snap vermelho "Limit / Through Face"). |
| **5. Modo "Nova Seção" (`Ctrl` / `Option`)** | Mantém a face original e cria uma nova aresta de divisão na base da extrusão (útil para adicionar ressaltos com mudança posterior de largura). |
| **6. Repetição e Entrada Numérica** | **Duplo clique** em qualquer outra face repete exatamente a última distância aplicada (positiva ou negativa). VCB aceita distância exata (`12.5`, `-4.0`). |

#### `RF-06.2` — Chanfro e Filete Rápido (`Bevel`) para Impressão 3D
Operador interativo em arestas ou contorno de face focado em acabamento e imprimibilidade:
- **Modo Chanfro (`1` segmento, `45°`):** ideal para quebrar cantos vivos e criar chanfros na base da peça (evita *elephant's foot* e dispensa suportes).
- **Modo Filete (arredondado):** `Scroll` ou VCB (`4s`, `8s`) ajusta quantidade de segmentos.
- **Clamping Seguro:** impede que o chanfro/filete ultrapasse arestas adjacentes gerando auto-interseções não-manifold.
- **VCB:** aceita largura/offset do chanfro em `mm` (`1.2`).

**Critérios de Aceite (`RF-06`):**
- Criar um retângulo `40 × 40 mm` no plano `Z=0`, aplicar Push-Pull de `20 mm`, desenhar um círculo de raio `5 mm` na face superior e aplicar Push-Pull para baixo até a face inferior resulta em um furo cilíndrico passante **estritamente manifold** (`0` arestas não-manifold, `0` faces internas).
- Duplo clique em uma segunda aba após extrudar a primeira em `8 mm` extruda a segunda exatamente em `8 mm`.

---

### `RF-07` — Garantia Manifold, Diagnóstico Visual 3D Print e Exportação 1-Clique

| ID | Requisito | Detalhamento Técnico |
| :--- | :--- | :--- |
| `RF-07.1` | **Manifold Guard (Pós-Operação)** | Ao finalizar ferramentas 2D/3D, executa limpeza determinística: remove vértices duplicados (`dist <= 1e-4 mm`), elimina faces degeneradas (área `<= 1e-6 mm²`), remove faces internas soltas dentro de sólidos e garante normais consistentes voltadas para fora. |
| `RF-07.2` | **Diagnóstico Visual no Viewport (Overlay GPU)** | Modo de inspeção ativável no painel N com métricas numéricas e destaque por cor: <br>• **Não-Manifold / Buracos abertos:** destaque em **Vermelho vivo** (contagem de arestas/vértices).<br>• **Normais Invertidas:** destaque em **Roxo/Magenta**.<br>• **Paredes Finas:** faces cuja distância normal até a face oposta é menor que o limiar configurável (padrão `0.8 mm` — 2 perímetros de bico `0.4 mm`), destacadas em **Amarelo**.<br>• **Overhangs Críticos:** faces com inclinação em relação à mesa `Z=0` superior ao ângulo limite configurável (padrão `> 45°`, excluindo a base apoiada em `Z=0`), destacadas em **Laranja**. |
| `RF-07.3` | **Auto-Reparo Básico (1-Clique)** | Botão "Corrigir Malha" que executa: *Merge by Distance*, *Recalculate Normals Outside*, remoção de arestas soltas (*loose geometry*) e preenchimento de furos planares simples, exibindo relatório antes/depois. |
| `RF-07.4` | **Exportação 1-Clique STL e 3MF em Escala 1:1** | • **STL (Binário padrão / ASCII opcional):** usa o operador C++ nativo `bpy.ops.wm.stl_export` com `use_scene_unit=False`, `global_scale=1000.0 * scene.unit_settings.scale_length`, `apply_modifiers=True`, `export_selected_objects` configurável ("Apenas Selecionado" vs "Todos os Sólidos").<br>• **3MF (Python Puro):** gerador nativo usando `zipfile` e `xml.etree.ElementTree` escrevendo `[Content_Types].xml`, `_rels/.rels` e `3D/3dmodel.model` com `unit="millimeter"`, preservando múltiplos sólidos como `<object>`/`<item>` separados e aplicando a mesma conversão `1000.0 * scale_length`.<br>• **Filtro de Guias:** objetos de guia/trena e volume da impressora são sempre ignorados. Opcionalmente abre pasta de destino ou avisa se a malha não estiver 100% manifold antes de exportar. |

**Critérios de Aceite (`RF-07`):**
- Um cubo modelado com `30.0 × 20.0 × 10.0 mm` (com `scale_length = 0.001`) exportado para `.stl` e `.3mf` possui exatamente `30.0 × 20.0 × 10.0` em suas coordenadas de vértices no arquivo gerado (escala `1:1` em `mm`).
- Uma parede modelada com `0.6 mm` dispara alerta no diagnóstico quando o limiar está em `0.8 mm`.
- Uma aba horizontal suspensa a `5 mm` de altura (`90°` de overhang) é destacada pelo diagnóstico de overhang; a base apoiada em `Z=0` não gera falso positivo.

---

## 5. Requisitos de UX/UI, Atalhos e Internacionalização (i18n)

### 5.1 Integração no Viewport e Painéis do Blender 4.5.17 LTS

1. **Barra Lateral Esquerda (`WorkSpaceTool`):**
   - Grupo de ferramentas **IsoSketch 3D** exibido na barra `T` em *Object Mode* e *Edit Mode* com ícones vetoriais/temáticos claros:
     1. Selecionar (IsoSketch)
     2. Linha / Polilinha
     3. Retângulo
     4. Círculo / Polígono
     5. Offset
     6. Push-Pull
     7. Chanfro / Filete (Bevel)
     8. Trena / Guias
2. **Painel Lateral Direito (`N-Panel` → Aba `IsoSketch 3D`):**
   - **Seção 1 — Cena & Vista:** Setup `mm` (1-clique), Botões de Vista (Iso NE/NO/SE/SO, Topo, Frente, Direita), Volume da Impressora (Preset + toggle visibilidade), ações **Abrir IsoSketch** e **Nova cena em milímetros**, ferramentas principais e controle **Atalhos do SketchUp** no workspace.
   - **Seção 2 — Modelagem & Snap:** Botão "Novo Sólido", Toggle "Auto-Isolar Novos Desenhos", Grid Snap (ligar/desligar + passo em `mm`), Segmentos padrão de Círculo, Limpar Guias.
   - **Seção 3 — Diagnóstico 3D Print:** Contadores de status (Manifold OK / Erros), toggle Overlay Diagnóstico, parâmetros `Espessura Mín. (mm)` e `Ângulo Overhang (°)`, botão "Auto-Reparo".
   - **Seção 4 — Exportação:** Escopo (Selecionado / Todos os Sólidos), Formato (`3MF` / `STL Binário`), Botão grande **"Exportar para Impressão 3D"**.
3. **HUD no Viewport (`gpu` + `blf`):**
   - **VCB (canto inferior direito):** caixa compacta exibindo rótulo contextual (ex: `Comprimento: 25.4 mm`, `Dimensões: 40, 20 mm`, `Distância: -12.0 mm`, `Lados: 32`) e feedback de entrada em tempo real.
   - **Tooltip de Inferência junto ao cursor:** texto discreto e ícone de snap colorido.
4. **Workspace Limpo Opcional:**
   - Ações no painel e na busca `F3` abrem uma Vista 3D em isometria ortográfica com a barra `T` e o painel `N` visíveis. O workspace dedicado reutiliza a integração nativa do Blender e preserva os layouts existentes.

### 5.2 Mapa de Atalhos (Modo Padrão vs. Perfil SketchUp Opcional)

O perfil **Atalhos do SketchUp** fica ativo por padrão somente na região de modelagem do workspace IsoSketch. O usuário pode desligá-lo pelo painel ou pelas preferências da extensão. A atualização preserva a escolha já salva. Os atalhos ativam a ferramenta e o primeiro clique na geometria inicia a ação. Fora do workspace, valem as teclas nativas do Blender.

| Ação | Modo Padrão | Perfil SketchUp Opcional | Durante Operador Modal (Sempre Ativo) |
| :--- | :--- | :--- | :--- |
| Selecionar | Seleção da WorkSpaceTool | `Space` | — |
| Linha / Polilinha | Barra `T` | `L` | — |
| Retângulo | Barra `T` | `R` | `Ctrl`/`Option` (Centro), `Shift` (Quadrado) |
| Círculo / Polígono | Barra `T` | `C` | `Ctrl+Scroll` ou `Ns` (Segmentos) |
| Offset | Barra `T` | `F` | Duplo clique (repetir) |
| Push-Pull | Barra `T` | `P` | `Ctrl`/`Option` (Nova Seção), Duplo clique (repetir) |
| Chanfro / Filete | Barra `T` | `B` | `Scroll` (Segmentos), `Tab` (Chanfro 45° / Filete) |
| Trena / Guias | Barra `T` | `T` | `Ctrl`/`Option` (Medir vs Guia) |
| Trava Eixo X / Y / Z | — | — | `Right` / `Left` / `Up` Arrow |
| Trava Paralela / Perp. | — | — | `Down` Arrow |
| Trava Inferência Atual | — | — | `Shift` (segurar) |
| Confirmar / Cancelar | — | — | `Enter` / `Esc` ou Botão Direito |

A câmera usa os gestos nativos de mouse e trackpad do Blender. Com o perfil ativo no workspace, `O` orbita, `H` desloca, `Z` aplica zoom e `Shift+Z` enquadra tudo. A navegação durante o desenho preserva a ferramenta, o ponto inicial e a medida digitada.

### 5.3 Internacionalização (i18n)
- Todos os rótulos, tooltips, mensagens de erro, relatórios de diagnóstico e nomes de operadores são escritos originalmente em **Inglês (`en_US`)**.
- Dicionário completo de tradução registrado via `bpy.app.translations.register(__name__, translations_dict)` para **Português do Brasil (`pt_BR`)**, ativado automaticamente conforme o idioma configurado nas preferências do Blender.

---

## 6. Requisitos Não-Funcionais (`RNF-01` a `RNF-06`)

| ID | Categoria | Requisito |
| :--- | :--- | :--- |
| `RNF-01` | **Performance** | O `BVHTree` da malha em edição/cena deve ser cacheado por operador e invalidado apenas quando a topologia muda. A consulta de snap + desenho GPU deve manter `< 16 ms` por frame em peças até 50k faces. |
| `RNF-02` | **Precisão Numérica** | Constantes de tolerância unificadas: `EPSILON_DIST = 1e-4` (mm), `EPSILON_ANGLE = 1e-4` (rad), `EPSILON_AREA = 1e-6` (mm²). Operações coplanares usam projeção local 2D em espaço da face para evitar deriva de ponto flutuante em faces inclinadas. |
| `RNF-03` | **Undo / Redo Nativo** | Todos os operadores modais e ações de reparo devem declarar `bl_options = {'REGISTER', 'UNDO'}` e preservar o estado consistente de `bmesh.update_edit_mesh` / `bm.to_mesh`, garantindo que `Ctrl+Z` / `Cmd+Z` reverta atomicamente cada operação. |
| `RNF-04` | **Portabilidade Gráfica** | **Proibido** uso de `bgl` ou propriedades OpenGL legadas. Todo desenho no viewport usa `gpu.shader.from_builtin` (`POLYLINE_UNIFORM_COLOR`, `UNIFORM_COLOR`, `SMOOTH_COLOR`), informando `viewportSize` e `lineWidth` para paridade em **Vulkan, Metal e OpenGL**. Handlers `draw_handler_add` são sempre removidos em `cancel`/`finish` e `unregister`. |
| `RNF-05` | **Zero Dependências** | Nenhuma biblioteca externa (`pip`, `wheels`, `numpy` não-nativo, `shapely`, `trimesh`). Compatibilidade garantida fora da caixa em Windows, macOS (Apple Silicon/Intel) e Linux no Blender 4.5.17 LTS. |
| `RNF-06` | **Isolamento e Limpeza** | Ao desabilitar a extensão, todos os keymaps, traduções, `WorkSpaceTool`, painéis e handlers GPU devem ser desregistrados sem deixar referências órfãs. |

---

## 7. Arquitetura Técnica para Blender 4.5.17 LTS

### 7.1 Diagrama de Arquitetura em Camadas

```mermaid
flowchart TD
    UI["Camada de UI & Integração<br/>(WorkSpaceTool, N-Panel, Preferences, i18n, Workspace)"]
    OPS["Operadores Modais & Fluxo<br/>(Select, Line, Rect, Circle, Offset, Tape, PushPull, Bevel, VCB)"]
    INF["Motor de Inferência & Overlay GPU<br/>(BVHTree Cache, Raycast, Axis Lock, Hover Projections, POLYLINE Shader)"]
    GEO["Kernel Geométrico BMesh<br/>(Auto-Split, Bridge Edges, Push-Pull, Through-Cut, Bevel, Manifold Guard)"]
    P3D["Impressão 3D & Exportação<br/>(Wall Thickness, Overhangs, Auto-Repair, STL wm.stl_export, 3MF XML Writer)"]

    UI --> OPS
    OPS --> INF
    OPS --> GEO
    UI --> P3D
    GEO --> P3D
    INF --> GEO
```

### 7.2 Estrutura de Diretórios Planejada da Extensão

```text
isosketch_3d/
├── blender_manifest.toml          # Manifesto oficial Blender 4.5+ (schema 1.0.0)
├── __init__.py                    # register / unregister central e i18n
├── constants.py                   # Tolerâncias, cores de snap, presets de impressora
├── i18n/
│   └── pt_br.py                   # Dicionário bpy.app.translations
├── core/
│   ├── scene_setup.py             # Unidades mm, vista isométrica ortográfica, workspace
│   ├── solid_manager.py           # Fluxo transparente Object/Edit, Novo Sólido, guias
│   ├── vcb.py                     # Parser numérico PT-BR/EN e buffer de entrada
│   └── inference.py               # BVHTree cache, snaps, travas de eixo, projeções
├── geometry/
│   ├── plane.py                   # Sistema de coordenadas 2D local sobre qualquer face
│   ├── auto_split.py              # Interseção de arestas, split coplanar, bridge edges
│   ├── shapes_2d.py               # Geradores Linha, Retângulo, Círculo/Polígono, Offset
│   ├── push_pull.py               # Extrusão isolada, recesso, through-cut, clamping
│   ├── bevel_ops.py               # Chanfro 45° e filete seguro em BMesh
│   └── manifold_guard.py          # Higienização pós-operação e auto-reparo
├── print3d/
│   ├── diagnostics.py             # Checagem não-manifold, normais, paredes finas, overhangs
│   ├── export_stl.py              # Wrapper calibrado para bpy.ops.wm.stl_export
│   └── export_3mf.py              # Escritor 3MF em Python puro (zipfile + XML)
├── gpu_overlay/
│   ├── renderer.py                # Gerenciador seguro de SpaceView3D.draw_handler
│   ├── snap_gizmos.py             # Marcadores, linhas de eixo e linhas-guia
│   ├── vcb_hud.py                 # Desenho do VCB e tooltip via blf + gpu
│   └── print_volume.py            # Caixa do volume da impressora e overlay diagnóstico
├── operators/
│   ├── op_scene.py                # Setup mm, vistas isométricas, workspace, novo sólido
│   ├── op_draw_2d.py              # Operadores modais 2D + Trena
│   ├── op_model_3d.py             # Operadores modais Push-Pull e Bevel
│   └── op_print3d.py              # Diagnóstico, auto-reparo e exportação STL/3MF
└── ui/
    ├── preferences.py             # AddonPreferences (keymap SketchUp, cores, tolerâncias)
    ├── tools.py                   # WorkSpaceTool (barra lateral esquerda + ícones)
    └── panels.py                  # Painel N-Panel IsoSketch 3D
```

### 7.3 Especificação do `blender_manifest.toml`

```toml
schema_version = "1.0.0"
id = "isosketch_3d"
version = "1.1.1"
name = "IsoSketch 3D"
tagline = "SketchUp-style 2D outline, push-pull, and snapping in millimeters for 3D printing"
maintainer = "IsoSketch 3D Contributors"
type = "add-on"

blender_version_min = "4.5.0"
license = ["SPDX:GPL-3.0-or-later"]

tags = ["Modeling", "3D View", "Import-Export"]

[permissions]
files = "Export STL and 3MF files for 3D printing"

[build]
paths_exclude_pattern = [
  "__pycache__/*",
  "*.pyc",
  ".git/*",
  ".agents/*",
  "tests/*",
  "*.md",
]
```

### 7.4 Calibração Matemática Crítica de Exportação (`mm` 1:1)

- **Regra de ouro STL (`bpy.ops.wm.stl_export`):**
  Quando a cena usa `scale_length = 0.001` (`1 BU = 1 mm`), o operador C++ `wm.stl_export` com `use_scene_unit=True` multiplica as coordenadas internas pela escala da cena (`0.001`), convertendo `20 BU` em `0.02` no arquivo STL — o que fatiadores leem erroneamente como `0.02 mm`. Portanto, a exportação **deve** calcular:
  ```python
  scale_to_mm = 1000.0 * context.scene.unit_settings.scale_length
  bpy.ops.wm.stl_export(
      filepath=filepath,
      export_selected_objects=selected_only,
      apply_modifiers=True,
      ascii_format=ascii_format,
      use_scene_unit=False,
      global_scale=scale_to_mm,
      forward_axis='Y',
      up_axis='Z',
  )
  ```
  - Se `scale_length == 0.001`: `scale_to_mm = 1.0` (`20 BU -> 20.0 mm`).
  - Se o usuário alterou para `scale_length == 1.0` (metros): `scale_to_mm = 1000.0` (`0.02 BU -> 20.0 mm`).
- **Regra de ouro 3MF:** o escritor XML gera `3D/3dmodel.model` com `<model unit="millimeter" xml:lang="en-US">`, multiplicando cada vértice no espaço mundial pelo mesmo `scale_to_mm`, garantindo invariância independente da configuração da cena.

### 7.5 Especificação GPU Segura para Vulkan / Metal / OpenGL
- Linhas com espessura controlada usam exclusivamente `gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')` definindo os uniforms `viewportSize` (`(region.width, region.height)`), `lineWidth` e `color`.
- Preenchimentos e pontos usam `gpu.shader.from_builtin('UNIFORM_COLOR')` com `gpu.state.blend_set('ALPHA')` restaurado para `'NONE'` ao término da rotina de desenho.
- Textos no viewport utilizam `blf.position`, `blf.size` (API 4.x com 2 argumentos `(fontid, size)`) e `blf.draw`.

---

## 8. Riscos Técnicos e Mitigações

| Risco | Impacto | Probabilidade | Estratégia de Mitigação |
| :--- | :--- | :--- | :--- |
| **Furos desconectados em faces BMesh durante Auto-Split** | Alto | Alta | Implementar gerador determinístico de *bridge edges* mínimas conectando cada contorno interno ao vértice mais próximo visível do contorno externo, evitando cruzamentos (teste de interseção 2D no espaço da face). |
| **Falha no Through-Cut em geometria não-ortogonal ou com múltiplas cavidades** | Alto | Média | Limitar through-cut automático a faces paralelas opostas (`dot(n1, n2) < -0.9999`) com projeção interna contida ou exatamente coincidente; caso contrário, ativar trava segura e informar o usuário no HUD. |
| **Degradação de FPS no cálculo de espessura de parede** | Médio | Média | Executar cálculo de paredes finas sob demanda (botão/toggle de diagnóstico) usando `BVHTree.ray_cast` apenas nos centros das faces, com cache invalidado por edição. |
| **Diferença de eventos de teclado (PT-BR ABNT2 vs EN-US) no VCB** | Médio | Alta | Usar `event.unicode` como fonte primária para dígitos/separadores (`.`, `,`, `;`, `-`) além de `event.type` (`NUMPAD_*`), garantindo funcionamento em teclados macOS, Windows ABNT2 e Linux. |
| **Inconsistência visual entre Vulkan, Metal e OpenGL** | Médio | Média | Proibir `bgl` e `glLineWidth`, validar coordenadas 2D em `POST_PIXEL` respeitando `context.preferences.system.ui_scale` (HiDPI/Retina) e testar ambos backends. |
| **Corrupção de malha ao cancelar operador modal** | Alto | Baixa | Snapshot reversível via pilha `UNDO` nativa do Blender (ou restauração de cópia BMesh antes do commit final) em qualquer saída por `Esc` ou botão direito. |

---

## 9. Estratégia de Validação e Testes

### 9.1 Testes Unitários (Python Puro, Sem Dependência de Viewport)
Executados rapidamente via `pytest` ou `unittest`:
- **Parser do VCB:** testar `15`, `12.5`, `12,5`, `20,30`, `20;30`, `-4.2`, `32s`, `2cm`, entradas inválidas e `Backspace`.
- **Matemática de Plano 2D e Bridge Edges:** projeção 3D→2D→3D em faces inclinadas e seleção de *bridge edge* sem cruzamento.
- **Gerador XML 3MF:** validar estrutura ZIP (`[Content_Types].xml`, `_rels/.rels`, `3D/3dmodel.model`), schema XML, `unit="millimeter"` e índices de triângulos.

### 9.2 Testes de Integração Headless no Blender 4.5.17 LTS
Executados via linha de comando:
```bash
blender --background --python tests/run_headless_tests.py
```
Cenários obrigatórios de regressão:
1. **Setup `mm`:** validar `scale_length == 0.001` e `length_unit == 'MILLIMETERS'`.
2. **Sólido do Zero + Auto-Split:** criar retângulo `40 × 30 mm`, extrudar `15 mm`, aplicar Offset `3 mm` na face superior, verificar se existem 2 faces coplanares válidas e topologia manifold.
3. **Through-Cut (Furo Passante):** desenhar círculo `32s` de raio `5 mm` na face superior, aplicar Push-Pull `-15 mm` e confirmar `0` arestas não-manifold, `0` faces internas e volume exato calculado (`(40*30 - pi*5^2)*15` aproximado pela poligonal de 32 lados).
4. **Bevel / Chanfro:** aplicar chanfro `1.0 mm` nas arestas superiores e validar topologia 100% manifold.
5. **Diagnóstico:** validar detecção de parede de `0.5 mm` com limiar `0.8 mm` e detecção de overhang `90°`.
6. **Exportação 1:1:** exportar STL e 3MF, reimportar em cena limpa e verificar bounding box dentro de `±0.001 mm`.

### 9.3 Validação da Primeira Peça, Viewport e Slicers

- Executar `blender --factory-startup --enable-event-simulate --python tests/run_viewport_tests.py` em uma instância gráfica descartável para verificar os eventos da viewport e o fluxo até o 3MF.
- Entregar um desenho cotado de uma base de `40 × 30 × 15 mm` com furo passante de `Ø10 mm`. Pedir a criação, o diagnóstico e a exportação em 3MF a partir de uma cena vazia. Aplicar a meta da §2.2 sem ajuda verbal. Inspecionar a malha manifold e as dimensões do 3MF com erro de até `±0,001 mm`.
- Verificar a preservação da cena ao abrir e reabrir o workspace, a atuação dos atalhos em Object Mode e Edit Mode, o isolamento dos atalhos fora do workspace, a troca de ferramenta pela barra, o pós-ajuste, Undo/Redo e a navegação com uma operação em andamento.
- Testar fluxos interativos (inferência `Shift` + setas, VCB pós-confirmação, duplo clique repetição) no Blender 4.5.17 LTS em **macOS (Metal)** e **Windows/Linux (Vulkan/OpenGL)**.
- Abrir os arquivos `.stl` e `.3mf` gerados no **Bambu Studio / OrcaSlicer / PrusaSlicer** e confirmar:
  - Dimensões exatas em milímetros sem aviso de escala.
  - Zero avisos de *non-manifold edges*.
  - Múltiplos sólidos aparecendo como peças separadas no arquivo `.3mf`.


### 9.4 Integração e Entrega Contínuas

O [workflow do GitHub Actions](.github/workflows/ci-cd.yml) valida pull requests destinados à `main`, pushes na `main` e tags de release. O runner usa Ubuntu 24.04 com Blender 4.5.17 LTS Linux x64, baixado da distribuição oficial e verificado por SHA-256.

| Verificação | Regras cobertas |
| :--- | :--- |
| Unitária e estática | Parser VCB, matemática geométrica, formato 3MF, manifesto, operadores com Undo, APIs permitidas e zero dependências externas. |
| Integração headless | Unidades e volume da impressora (RF-01), sólidos e seleção (RF-02), inferência e latência (RF-03 e RNF-01), desenho e Auto-Split (RF-05), Push-Pull, Bevel e manifold (RF-06), diagnóstico e exportação STL/3MF 1:1 (RF-07). |
| Viewport com Xvfb e OpenGL por software | Workspace e isolamento dos atalhos, navegação durante o desenho, entrada numérica e pós-ajuste (RF-04), Undo/Redo, seleção e primeira peça manifold em 3MF. |
| Empacotamento | Validação nativa do manifesto e do ZIP construído pelo Blender. O ZIP validado fica disponível como artefato do workflow. |

Uma falha nas verificações impede o empacotamento ou a publicação. Uma tag `vX.Y.Z` deve corresponder à versão do manifesto e apontar para um commit da `main`. Somente o job disparado por uma tag recebe permissão de escrita para criar a GitHub Release com o ZIP validado no mesmo run. Os testes automatizados complementam a avaliação de usabilidade e a homologação de plataformas e backends descritas na §9.3.

---

## 10. Roadmap por Fases

| Fase | Nome | Principais Entregas | Critério de Saída |
| :--- | :--- | :--- | :--- |
| **Fase 0** | **Fundação & Infraestrutura** | `blender_manifest.toml`, estrutura do pacote, setup `mm` + vistas isométricas, volume da impressora, gerenciador de overlay GPU (Vulkan/Metal safe), parser VCB, suíte de testes headless. | Extensão instala limpa no Blender 4.5.17 LTS; testes headless rodam no terminal. |
| **Fase 1** | **Núcleo 2D & Motor de Inferência** | `BVHTree` cacheado, snaps hierárquicos, travas X/Y/Z e `Shift`, inferência por hover, Linha/Polilinha, Retângulo, Círculo/Polígono, Offset, Trena/Guias e Auto-Split com *bridge edges*. | Desenho 2D sobre faces existentes gera divisões limpas e precisas em `mm` a 60 FPS. |
| **Fase 2** | **Núcleo 3D (Push-Pull & Bevel)** | Push-Pull (face 2D → sólido, extrusão, recesso, through-cut automático, trava anti-inversão, Nova Seção, repetição por duplo clique) + Chanfro/Filete rápido + Manifold Guard. | Peça funcional completa com recessos, furos passantes e chanfros permanece 100% manifold. |
| **Fase 3** | **Impressão 3D, UX & MVP v1.0** | Diagnóstico visual (não-manifold, paredes finas, overhangs), auto-reparo 1-clique, exportador STL 1:1 e 3MF em Python puro, Workspace opcional, perfil de atalhos SketchUp, tradução completa PT-BR. | Release `v1.0.0` validada em slicers reais e pronta para empacotamento Extension. |
| **v1.1** | **Workspace e gestos** | Entrada por workspace optativo, nova cena em milímetros, atalhos locais, câmera e troca de ferramenta com medidas ao vivo. | Jornada da primeira peça avaliada conforme a §9.3. |
| **v1.1.1** | **CI/CD** | Validação automatizada de regras de produto, viewport, manifesto e distribuição. | A release da tag é publicada com o ZIP validado no mesmo run. |
| **Fase 4** | **Expansão pós-v1.1** | Arco 2/3 pontos, Cópia linear/radial estilo SketchUp (`*N` / `/N`), Assistente de folga (*Clearance/Tolerance* para encaixes), Booleanas rápidas entre sólidos, Shell/Oco com espessura de parede, Follow-Me. | Expansão incremental sem quebrar compatibilidade do núcleo v1.0. |

---

## 11. Glossário e Referências Técnicas

### 11.1 Glossário
- **Auto-Split:** subdivisão automática de uma face existente quando novas arestas ou contornos fechados são desenhados sobre seu plano.
- **Bridge Edge:** aresta auxiliar que conecta um loop interno (furo) ao contorno externo de uma face para torná-la representável em BMesh sem suportar furos desconectados nativos.
- **Manifold (Watertight):** malha fechada onde toda aresta pertence exatamente a duas faces, sem buracos, faces internas ou normais invertidas — requisito fundamental para fatiadores 3D.
- **Overhang:** superfície voltada para baixo inclinada além do ângulo imprimível sem suportes (tipicamente `> 45°` em relação à vertical/mesa).
- **Through-Cut:** abertura automática de furo passante quando o Push-Pull empurra uma face interna exatamente até a face paralela oposta do sólido.
- **VCB (Value Control Box):** caixa de entrada numérica contínua herdada da UX do SketchUp.

### 11.2 Referências da API Blender 4.5.17 LTS
- **Extensions Manifest (`blender_manifest.toml`):** `schema_version = "1.0.0"`, `blender_version_min = "4.5.0"`.
- **Exportador STL Nativo (C++):** `bpy.ops.wm.stl_export` (substitui o legado `bpy.ops.export_mesh.stl`).
- **GPU Module (Vulkan/Metal/OpenGL):** `gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')`, `gpu.state`, `gpu_extras.batch.batch_for_shader`.
- **Traduções:** `bpy.app.translations.register` / `unregister`.
- **Estruturas Espaciais:** `mathutils.bvhtree.BVHTree.FromBMesh`.
