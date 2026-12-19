# Phänotyp
by bewegende Architektur e.U.  
and Karl Deix  

![](https://phaenotyp.bewegende-architektur.com/lib/exe/fetch.php?w=800&tok=714af9&media=phaenotyp_4.png)

Phänotyp is an Add-On for Blender 3D  
https://www.blender.org/

Phänotyp brings finite element analysis (FEA) to Blender through PyNite. You can explore variations of an architectural structure through genetic mutation, optimize member cross-sections, and analyze moving structures frame by frame. For structural form finding, Phänotyp supports several methods, including genetic algorithms and Bayesian optimization.

We developed Phänotyp primarily for research in architecture and structural engineering. The following papers introduce the extension, describe how it evaluates designs, and compare its optimization methods.
* Deix, K. & Müller, C. (2022). A structure topology optimization approach for architects in Blender 3D
* Müller, C. & Deix, K. (2024). Fitness Criteria for the Optimization of Load-Bearing Structures in Comparison
* Deix, K. & Müller, C. (2026). Optimization Methods for Load-Bearing Structures

Analysis is done with PyNite by JWock82 (Craig):  
https://github.com/JWock82/PyNite

GA based on the approach by Atul Kumar:  
https://www.geeksforgeeks.org/genetic-algorithms/

Material properties are taken from:  
https://www.johannes-strommer.com/formeln/flaechentraegheitsmoment-widerstandsmoment/  
https://www.maschinenbau-wissen.de/skript3/mechanik/festigkeitslehre/134-knicken-euler

Sorttable by Stuart Langridge is used to organize the results:  
https://www.kryogenix.org/code/browser/sorttable/

Lab-Version with Bayes Opimization is done with:
Fernando Nogueira (2014–). Bayesian Optimization: Open source constrained global optimization tool for Python. https://github.com/bayesian-optimization/BayesianOptimization

## Getting started
You can find three quick tutorials on Youtube:  
https://youtu.be/shloSw9HjVI  
https://youtu.be/i-5duKyuBiU  
https://youtu.be/F5ilsBDoIkY

### Geometrical mode

Choose **Geometrical** under **Calculation type** to use **Wool threads** and the other transformations on a mesh without defining joints, loads or sections. Supports act as fixed points. Use **Single frame** to measure the current shape or **Animation** to measure a frame range.

For shape searches, select at least one fitness criterion with a nonzero value on the basis shape. Length measures the assigned members, or all mesh edges when no members are assigned. Weight requires members or quads with a material. Span needs at least two supports and cantilever needs one. Use volume for closed meshes.

Geometrical runs skip the structural solver, section sizing and stress displays. Their fitness reports, diagrams and predictions contain only the available geometric and mass metrics. Run a structural analysis separately to evaluate stresses and deflections. When switching to a structural solver, set supports or select **Use existing supports**. If a custom material was assigned without a valid buckling curve, correct the curve and reassign the material before analysis.

Saved candidates determine the shape key values of their frames. With candidates stored, Geometrical animation pauses Wool and the other cumulative transformations. Use a separate model copy without a saved search to test a free simulation.

## Installation
For the experimental **Phänotyp Architecture** Blender Extension build (Blender 5.3 / Python 3.13),
choose the ZIP for your platform via **Edit / Preferences / Get Extensions /
Install from Disk**:

- Windows x64: `Extension/phaenotyp_architecture-0.4.4-windows_x64.zip`
- Linux x64: `Extension/phaenotyp_architecture-0.4.4-linux_x64.zip`
- macOS Apple Silicon: `Extension/phaenotyp_architecture-0.4.4-macos_arm64.zip`

If you installed a test build with the previous ID `phaenotyp`, disable it
before enabling `phaenotyp_architecture`. Both register the same Blender operators.

Keep the ZIP intact. Bayesian optimization and plotting dependencies are bundled
as wheels and work offline; there is no Pip install
button. `lab_usage` in `basics.py` still controls the experimental Bayes mode.
The progress web interface is available only on this computer at
`http://127.0.0.1:8888/`. See `Extension/PRUEFUNG.txt` for checks and limitations.

Legacy Add-on installation:
* download Phaenotyp.zip
* start Blender 3D
* go to Edit / Preferences
* switch tab to Add-ons
* click Install ...
* navigate to Phaenotyp.zip
* click Install Add-on
* check the box Phänotyp

## Update
* go to blender Edit / Preferences
* remove the old version
* restart blender
* follow steps from Installation

## Compatibility
The current Extension builds target Blender 5.3 (CPython 3.13) on Windows x64,
Linux x64 and macOS Apple Silicon (macOS 13 or later). Linux was functionally
tested; Windows and macOS builds passed package validation and still need
native function tests. Official Blender 5.x does not support Intel Macs.

The three packages share the same extension ID and version. Upload them as
platform builds of one extension release. Blender's Get Extensions chooses a
compatible package; manual downloads from GitHub require selecting the platform.
Build all variants with `python3 Extension/build.py`.

## Changes in 0.4.4

- Package PyNite as a wheel without its optional PDF reporting module.
- Forward Blender’s Python arguments to the solver and handle errors in background mode.
- Remove unused threading and queue imports and use explicit panel selection.

## Changes in 0.4.3
Force Distribution and its related controls and reports have been removed.
The Git history and previous releases are unchanged.


## Wiki
Finde further infos and examples:  
https://phaenotyp.bewegende-architektur.com/

## Licenses and credits
Phänotyp's Python code is GPL-3.0-or-later (see `LICENCE.md`). The original
`setup.blend` asset is CC0-1.0 (see `ASSET-LICENSE.txt`). Embedded third-party
components keep their upstream licenses. `THIRD-PARTY-NOTICES.txt` lists the
bundled packages and credits; full notices are in `LICENSES/` and in the
unchanged wheels. This CC0 dedication does not relicense third-party fonts
or libraries.
