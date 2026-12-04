# Phänotyp
by bewegende Architektur e.U.  
and Karl Deix  

![](https://phaenotyp.bewegende-architektur.com/lib/exe/fetch.php?w=800&tok=714af9&media=phaenotyp_4.png)

Phänotyp is an Add-On for Blender 3D  
https://www.blender.org/

It allows to perform genetic mutation of architectural structures and gradient decent. Furthermore it can be used to analyze moving shapes. This is especially useful when working on kinematic architectural projects. The tool is focusing on early stages of the design process and can be used for free without any warranty.

Analysis is done with PyNite by JWock82 (Craig):  
https://github.com/JWock82/PyNite

GA based on the approach by Atul Kumar:  
https://www.geeksforgeeks.org/genetic-algorithms/

Material properties are taken from:  
https://www.johannes-strommer.com/formeln/flaechentraegheitsmoment-widerstandsmoment/  
https://www.maschinenbau-wissen.de/skript3/mechanik/festigkeitslehre/134-knicken-euler

Sorttable by Stuart Langridge is used to organize the results:  
https://www.kryogenix.org/code/browser/sorttable/

## Getting started
You can find three quick tutorials on Youtube:  
https://youtu.be/shloSw9HjVI  
https://youtu.be/i-5duKyuBiU  
https://youtu.be/F5ilsBDoIkY

## Installation
For the experimental Blender Extension build (Blender 5.3 / Python 3.13),
choose the ZIP for your platform via **Edit / Preferences / Get Extensions /
Install from Disk**:

- Windows x64: `Extension/phaenotyp-0.4.3-windows_x64.zip`
- Linux x64: `Extension/phaenotyp-0.4.3-linux_x64.zip`
- macOS Apple Silicon: `Extension/phaenotyp-0.4.3-macos_arm64.zip`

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
