# Phaenotyp – Prüfung der Versionsunterschiede vom 17.12.2026

**Ergebnis.** Die beiden Rechenstände sind korrekt zugeordnet. Die Abweichungen beginnen bei der Modellübergabe und bei der Auswertung. Der Solver ist identisch. Die ZIP eignet sich für einen historischen Vergleich, aber mehrere ihrer Ergebnisse sind als Sollwerte ungeeignet.

## 1. Herkunft und Vergleichbarkeit

- **aktuell** ist die Linux-ZIP aus Testing, SHA-256 `cf40039194340958099182de0184674bf8ecca8c510d7cd649f0b7e178166a3e`. Alle enthaltenen Python-Dateien stimmen mit dem beim Test geladenen Verzeichnis und der lokal installierten Extension überein. Gegenüber Git `ccc662a` ist nur in __init__.py die Metadatenvariable bl_info in _legacy_info umbenannt.
- **neu** ist Git `d11873b`. Blender 5.3 lädt im normalen Profil den auf dieses Repository verlinkten Add-on-Pfad. Für die Vergleichsläufe wurden mit Werkseinstellungen getrennte Blender-Prozesse gestartet und die jeweilige Version explizit importiert. Beide melden 0.4.3.
- Der gesamte relevante Python-Unterschied liegt in [d29cf9e vom 14.12.](https://github.com/bewegende-Architektur/Phaenotyp/commit/d29cf9ee4f29fcc9ed5e18c1639dd4636af87257). [Bugfixes.md](../../Bugfixes.md) dokumentiert die Absichten. Danach ändern aa74580 und d11873b nur Testdateien. Der Inhalt von Pynite ist unverändert. Die Historie enthält keine getrennten Commits für die einzelnen Korrekturen.
- Die drei Ausgangsdateien stimmten zu Prüfbeginn bytegenau mit den Git-Dateien von d11873b überein. Der Arbeitsordner heißt inzwischen Test_2026-12_17. Die später gespeicherte Bessel-Variante ist separat ausgewertet.
- Gleiche Einstellungen in beiden Versionen für alle drei Fälle. Erste Ordnung, starre Verbindungen, Faktor für definierte Lasten 1,5, für Eigengewicht 1,35. Die Diagnose erfolgte ohne Speichern in den Blender-Dateien. Die Kontrollrechnungen nutzen PyNite direkt im Blender-Prozess wie der vorhandene Regressionstest.

## 2. Kontrollversuch vor der Optimierung

Frame 001 wurde für jede Version aus dem Original neu aufgebaut und gegen die gespeicherten Werte geprüft. Knotenkoordinaten, Lager, Stabanschlüsse, E, G, A, J und Anfangswinkel stimmen zwischen den Versionen überein. Die folgenden Beträge enthalten das Eigengewicht nur in den letzten beiden Spalten.

| Modell | definierte vertikale Last ZIP / kN | Git / kN | gesamt ZIP / kN | gesamt Git / kN |
|---|---:|---:|---:|---:|
| Fachwerk_klein | 48,000 | 72,000 | 64,117 | 88,117 |
| Kuppel | 600,000 | 984,269 | 629,319 | 1.013,588 |
| Bessel mit Platten | 0 | 0 | 216,406 | 216,406 |
| Bessel mit 28 Stäben | 216,000 | 324,000 | 225,308 | 333,308 |

In einer separaten Rechnung wurden die Lastlisten der ZIP in das Git-Modell übernommen, bei der Kuppel zusätzlich die alten Flächenträgheitsmomente samt zugehörigen Querschnittswerten. Bei allen drei ursprünglichen Modellen stimmen dann Stabnormalkräfte, beide Biegemomentverläufe und maximale Längsspannungen innerhalb 0,000001 in den jeweiligen Recheneinheiten überein. Auch die geprüften Plattenmomente Mx und My stimmen überein. Die Auslastungsberechnung bleibt die neue. Dadurch lassen sich verbleibende Unterschiede der Auswertung zuordnen.

## 3. Kuppel

Die 64 Flächen sind mit −6 kN/m² auf die tatsächliche Oberfläche belastet. Die ZIP nimmt 100 m² aus dem Basismesh und lässt bei der Verteilung auf Randstäbe den Faktor 1,5 weg. Der Git-Stand verwendet 109,36318 m² der ausgewerteten Kuppel. 109,36318 × 6 × 1,5 ergibt 984,269 kN. Die Eingabebeschreibung verlangt den Faktor für alle definierten Lasten. Siehe [Lastdefinition](../../__init__.py#L651), [Speicherung](../../operators.py#L1344) und [Verteilung](../../calculation.py#L311).

Für das Rechteckrohr 10 × 6 × 0,5 cm ergeben sich (6 × 10³ − 5 × 9³) / 12 = 196,25 cm⁴ und (10 × 6³ − 9 × 5³) / 12 = 86,25 cm⁴. Die ZIP ordnete sie in der laufenden Geometrieberechnung anders zu als in der Materialberechnung. Git vereinheitlicht dies. Die Übergabe an PyNite tauscht in beiden Versionen die lokalen Bezeichnungen. Maßgebend ist die gesamte Kette aus [Geometrie](../../geometry.py#L1103), [Material](../../material.py#L276), [PyNite-Übergabe](../../calculation.py#L223) und [Widerstandsmoment](../../calculation.py#L673). Die Kragarmtests für Rechteckvoll- und Hohlprofile bestehen.

| Kontrollrechnung mit Git-Auswertung, Frame 001 | maximale Stabauslastung |
|---|---:|
| ZIP-Lasten und ZIP-Achsen | 627,13 % |
| Git-Lasten und ZIP-Achsen | 1.010,83 % |
| ZIP-Lasten und Git-Achsen | 511,55 % |
| Git-Lasten und Git-Achsen | 821,82 % |

Die Effekte wirken gegeneinander. Ab Schritt 1 kommt die Rotation hinzu. Die ZIP verwendet getrennte Maxima, einen Winkel in Radiant und verarbeitet ihn wie Grad. [Git](../../calculation.py#L1551) verwendet ein Momentenpaar an derselben Stelle, rechnet in Grad um und berücksichtigt den bisherigen Winkel.

Die ZIP bricht im unveränderten Gradient-Modus vor Frame 002 ab, weil die Momentenverläufe fehlen. Im vorhandenen Vergleich wurden sie im Arbeitsspeicher weitergereicht. Zur unabhängigen Kontrolle wurde die unveränderte ZIP im Modus Each frame auf nur einem Frame fünfmal optimiert und jede Zwischenstufe abgegriffen. Für Kuppel und Fachwerk stimmen in beiden Versionen Höhe, Wandstärke, Winkel und Auslastung über alle sechs Zustände mit den gespeicherten Gradient-Läufen bis auf weniger als 10⁻⁹ überein. Der Hilfsschritt erklärt die Differenz nicht.

## 4. Fachwerk_klein

Bei 8 m² projizierter Fläche und −6 kN/m² fehlt der ZIP der Faktor 1,5. Mit ZIP-Lasten ergibt auch die Git-Auswertung als Maximum 11,3512 % statt 15,5939 % im regulären Git-Lauf. Einzelne Stäbe weichen selbst bei gleicher Last um bis zu 0,398 Prozentpunkte ab.

Bei den Rundrohren nutzte die ZIP für den Trägheitsradius das polare J statt des Biegeträgheitsmoments I. Git verwendet [√(I/A)](../../calculation.py#L551). Zusätzlich ändern sich Torsionsspannung und [maßgebende Auslastung](../../calculation.py#L457). Die alte Optimierung reduziert den Außendurchmesser bei gleichbleibender Wand von 0,5 cm. [Git skaliert die Wand mit und begrenzt die Abmessungen](../../calculation.py#L1579).

| ZIP-Prüfung aller 90 Stäbe | 001 | 002 | 003 | 004 | 005 | 006 |
|---|---:|---:|---:|---:|---:|---:|
| Innendurchmesser ≤ 0 | 0 | 0 | 7 | 15 | 13 | 15 |
| Querschnittsfläche ≤ 0 | 0 | 0 | 0 | 2 | 4 | 4 |

Git hat in beiden Zeilen durchgehend null Fälle. Die alte Endmasse von 141,86 kg enthält negative Beiträge. Sie ist kein belastbarer Maßstab für die neuen 110,57 kg.

## 5. Bessel – zwei unterschiedliche Ausgangsdateien

**Git-Original** (SHA-256 beginnt mit e2959bde, 4 Stäbe und 9 Platten). Keine externen Lasten. Für jede Platte wurde die Fläche aus den vier gespeicherten Eckpunkten nachgerechnet. Alle neun Git-Flächen stimmen, acht ZIP-Flächen weichen ab. Platte 0 hat 8,10 statt 0,09 m², Platte 8 hat 0,18 statt 29,16 m². Die Summe ist beide Male 36 m². Die Eigenlast an Knoten 0 beträgt dadurch 10,861 statt 0,134 kN. Das erklärt den Großteil der Abweichung. Mit der alten Knotenlastverteilung ergibt die neue Plattenauswertung 50,379 % statt 50,395 % in der ZIP und 481,829 % mit der neuen Verteilung.

Die ZIP rechnet die Masse für die Anzeige und für die Last unterschiedlich um. 0,18 m × 2.500 kg/m³ ergibt 450 kg/m² und auf 36 m² insgesamt 16.200 kg. Mit Stäben sind es 16.340,57 kg. Die ZIP zeigt 1.760,57 kg an, obwohl die an den Solver übergebene Gesamtlast fast gleich ist. Siehe [Geometrie](../../calculation.py#L93), [Masseneinheit](../../material.py#L49) und [Eigenlast](../../calculation.py#L282).

**Später gespeicherte Variante** (SHA-256 beginnt mit 6b93b354, 28 Stäbe, keine Platten, 9 Flächenlasten). Die bisherigen Berichte beziehen sich auf das Original. Ein neuer Kontrolllauf für Frame 001 ergibt bei 702,85 kg in beiden Versionen 758,70 % in der ZIP und 1.211,59 % in Git. Nur für die Diagnose wurde Git mit Lastfaktor 1 gerechnet. Dann stimmen die maximalen Längsspannungen auf 0,00001 kN/cm² überein. Die Auslastung beträgt in Git noch 816,67 %. Der Trägheitsradius sinkt von 4,757 auf 3,363 cm und die zulässige Knickspannung von 22,304 auf 20,721 kN/cm². Der Faktor 1 ist keine Empfehlung für die Modellierung.

Beide Bessel-Dateien verwenden Rundrohre mit der Optimierungsmethode lsh für große Stahlhohlprofile, ohne Plattenoptimierung. [Die Methode greift hier nicht](../../basics.py#L200). Gleichbleibende Frames sind daher zu erwarten.

## 6. Offener Befund und Grenzen

[Testing/check_optimization.py](../check_optimization.py) mit generiertem Modell läuft komplett durch (75 PASS-Ausgaben). Mit der lokalen Datei vom 13.12. gibt es 74 PASS-Ausgaben, dann einen reproduzierbaren Abbruch beim letzten Rundrohrtest mit Momentenfreigaben im sechsten Frame. Die diagonal skalierte freie Steifigkeitsmatrix hat bereits ab Frame 001 sechs numerische Nullmoden bei 180 Freiheitsgraden. Sie betreffen praktisch ausschließlich Rotationen. Auch isoliert scheitert der Test. Das spricht für ein Problem der Freigaben bzw. des Testmodells. Ob es eine Regression ist, bleibt offen. Keines der drei untersuchten Modelle nutzt diese Freigaben.

Die Kontrollläufe erklären die beobachteten Unterschiede. Sie bestätigen keine allgemeine fachliche Freigabe. Insbesondere bleiben bei der neuen Kuppel und beim Fachwerk nach fünf Schritten Auslastungen über 100 %. Beim Plattenmodell ist die bestehende Annahme der fünffachen Elementlänge für das Knicken separat zu prüfen. Sie ist in beiden Ständen vorhanden.

**Empfehlung für Regressionstests.** Zuerst Lastresultierende und Verteilung je Knoten bzw. Randstab, dann Querschnittswerte und Schnittgrößen, anschließend Auslastung und Optimierungsverlauf prüfen. Die beiden Bessel-Modelle getrennt benennen. Für das Fachwerk positive Innenmaße in jedem Schritt und für die Kuppel die Übereinstimmung von Gradient und schrittweisem Each frame absichern.
