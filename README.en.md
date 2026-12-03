# IsoSketch 3D (`isosketch_3d`)

![Blender](https://img.shields.io/badge/Blender-4.5.17%20LTS-orange)
![Release](https://img.shields.io/badge/Version-v1.1.0-brightgreen)
![License](https://img.shields.io/badge/License-GPL--3.0--or--later-blue)

> 🇧🇷 **Leitores em Português:** A versão principal deste documento em Português-BR está disponível em **[README.md](./README.md)**.

**IsoSketch 3D** is an open-source extension for **Blender 4.5+ (developed on Blender 4.5.17 LTS)** designed for direct modeling of functional and technical parts for **3D printing**. Inspired by the agile workflow of **SketchUp**, the add-on combines coplanar 2D drawing with automatic face splitting (*Auto-Split*), smart *Push-Pull* with automatic through-hole cutting (*Through-Cut*), a millimeter snapping & inference engine, live numeric keyboard input (VCB), printability diagnostics, and **1:1 millimeter** export (`.3mf` and `.stl`), with **zero external dependencies**.

---

## How to Install the Add-on in Blender (macOS, Linux, and Windows)

> [!WARNING]
> **Important Platform & Compatibility Notice:**  
> This extension was **developed and tested exclusively on Blender 4.5.17 LTS for Intel Mac (`x86_64`)**.  
> Although the codebase strictly adheres to portable Blender 4.5+ APIs (with zero external dependencies and Metal/Vulkan/OpenGL-safe GPU shaders), **operation on other platforms — including Apple Silicon Macs (`arm64`), Linux, and Windows — is not guaranteed, only presumed**.  
> If you test IsoSketch 3D on another operating system, CPU architecture, or graphics backend, please share your findings by opening an [Issue](../../issues)!

### Prerequisites
- **Blender 4.5.0 or later** (recommended: **Blender 4.5.17 LTS**).
- Zero external dependencies (`pip`, extra Python packages, or binary *wheels*) are required.

### Step 1 — Obtain or Build the Extension `.zip` Package

Published versions are available under **Releases**. Use Blender's extension CLI to build the current version from source.

#### macOS (Intel Mac / Apple Silicon)
```bash
git clone https://github.com/ymtec90/isosketch_3d.git
cd isosketch_3d
mkdir -p dist
/Applications/Blender.app/Contents/MacOS/blender --command extension build --source-dir isosketch_3d --output-dir dist
```
*(If `Blender.app` is located in another directory, update the path to `Contents/MacOS/blender` accordingly.)*

#### Linux
```bash
git clone https://github.com/ymtec90/isosketch_3d.git
cd isosketch_3d
mkdir -p dist
blender --command extension build --source-dir isosketch_3d --output-dir dist
```
*(If you run a portable Blender tarball, replace `blender` with `/path/to/blender-4.5.17-linux-x64/blender`.)*

#### Windows (PowerShell)
```powershell
git clone https://github.com/ymtec90/isosketch_3d.git
cd isosketch_3d
New-Item -ItemType Directory -Force -Path dist | Out-Null
& "C:\Program Files\Blender Foundation\Blender 4.5\blender.exe" --command extension build --source-dir isosketch_3d --output-dir dist
```
*(Adjust the path to `blender.exe` if your Blender 4.5 LTS installation is located elsewhere or installed via Steam/Microsoft Store.)*

On all platforms, the installable package will be created at `dist/isosketch_3d-1.1.0.zip`.

### Step 2 — Install the `.zip` in Blender (GUI)

The installation flow inside Blender is identical on **macOS**, **Linux**, and **Windows**:

1. Launch **Blender 4.5+**.
2. Open **Edit > Preferences...** (on macOS, also via **Blender > Settings...** / `Cmd + ,`).
3. In the left sidebar of Preferences, select **Get Extensions**.
4. Click the downward arrow icon (**⌄**) in the top-right corner of the *Get Extensions* panel and choose **Install from Disk...**  
   *(Quick alternative: drag and drop `isosketch_3d-1.1.0.zip` directly onto the Blender window.)*
5. Select `dist/isosketch_3d-1.1.0.zip` and confirm with **Install from Disk**.
6. Make sure the checkbox next to **IsoSketch 3D** is checked (enabled).

### Step 3 — Getting Started in the 3D Viewport

1. In the 3D Viewport, use **`F3`** and run **New Millimeter Scene** to start with an empty scene. To work in the current scene, choose **Open IsoSketch** and set up millimeters if the panel flags a different scene scale.
2. In **IsoSketch**, press **`R`**, click the first corner, point toward the opposite corner, type **`40;30`**, and press **`Enter`**. To adjust the rectangle, type a new pair before starting another drawing.
3. Press **`P`**, click the rectangle face, pull up, type **`15`**, and press **`Enter`**. Use **`C`** to draw a circle on the top face with a radius of **`5`**. Use **`P`** on the circle face and enter **`-15`** to cut through the part.
4. In the **IsoSketch 3D** panel, run **Run Diagnostics**, then select **Export for 3D Printing**. The default format is 3MF at 1:1 scale.

Hold **`O`** while moving the pointer to orbit, **`H`** to pan, or **`Z`** to zoom. Press **`Shift+Z`** to frame the model. Blender's mouse and trackpad gestures remain available. Toggle **SketchUp Shortcuts** in the panel to change the workspace's shortcut profile.

---

## Structure and How the Add-on Works

**IsoSketch 3D** is organized into decoupled layers to ensure millimeter accuracy, *manifold* topology, and cross-backend GPU portability:

- **How it works in practice:** When sketching with 2D tools (`core/inference.py` + `geometry/auto_split.py`), a local 2D coordinate plane is projected onto the `Z=0` base plane or any existing mesh face under the cursor. Closed outlines automatically split coplanar faces and link internal holes via minimal *bridge edges*. **Push-Pull** (`geometry/push_pull.py`) then extrudes 2D faces into closed solids, cuts recesses, or performs automatic **Through-Cut** holes across opposing parallel faces, while the **Manifold Guard** (`geometry/manifold_guard.py`) keeps geometry watertight. Before printing, `print3d/` highlights non-manifold edges, inverted normals, thin walls, and overhangs, offers 1-click auto-repair, and exports `.3mf` or `.stl` at an exact **1:1 mm** scale.
- **Dedicated Technical Documentation:**
  - **[docs/FOUNDATIONS.md](./docs/FOUNDATIONS.md)** — The 7 technical and mathematical pillars behind the add-on (1:1 mm calibration, *Auto-Split* with *bridge edges*, *Manifold Guard*, `BVHTree` snapping, VCB, and portable GPU shaders).
  - **[docs/STRUCTURE.md](./docs/STRUCTURE.md)** — Mermaid diagrams of the layered architecture, end-to-end dataflow, and annotated module/directory tree.
  - **[PRD.md](./PRD.md)** — Full product requirements and technical architecture specification (in Portuguese).
  - **[AGENTS.md](./AGENTS.md)** — Engineering rules and Blender 4.5.17 LTS invariants.

---

## Contribute to the Project! (Issues & Pull Requests)

**IsoSketch 3D** is an open-source project and **we warmly invite makers, Python/Blender developers, and 3D printing enthusiasts to help grow and refine it**!

You can contribute by opening **Issues** and submitting **Pull Requests (PRs)**:
- **Open an [Issue](../../issues)** to report bugs, share compatibility test results on **Apple Silicon Macs, Linux, or Windows** (Vulkan/OpenGL/Metal), report slicer validation feedback (Bambu Studio, OrcaSlicer, PrusaSlicer, Cura), or propose new tools.
- **Submit a [Pull Request (PR)](../../pulls)** with bug fixes, geometry or inference improvements, translations, tests, or new features.

👉 Please read **[CONTRIBUTING.md](./CONTRIBUTING.md)** for engineering guidelines, test commands, and the PR checklist before opening a Pull Request.

---

## AI Usage Transparency Disclaimer

> [!NOTE]
> **Transparency regarding the use of AI in this project:**  
> This project uses **Artificial Intelligence** tools to assist with drafting the technical specification ([PRD.md](./PRD.md)), structuring documentation, defining governance *skills*/*agents*, and writing and reviewing code and tests.  
> All product decisions, functional requirements, architectural choices, critical reviews, and final validation of parts and test suites are directed, audited, and approved by human maintainers.

---

## License

This project is distributed under the **GNU General Public License v3.0 or later (`SPDX:GPL-3.0-or-later`)** — compatible with the Blender ecosystem and the Blender Extensions Platform. See the [LICENSE](./LICENSE) file for full details.
