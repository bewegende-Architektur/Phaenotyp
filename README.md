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

## Installation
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
Please be aware that we focuse on the latest version of Blender 3D only. Right now this is version 5.3. Any version before geometry nodes is not supported. We are testing Phänotyp on linux and windows only. Anyway: We recevied possitive feedback, that it is running on mac os also. Just drop an issue via github, if you face any issues.

## Wiki
Finde further infos and examples:  
https://phaenotyp.bewegende-architektur.com/
