# Phänotyp 0.4.3 – Bugfixes und Testplan

Stand 14.12.2026 · Blender 5.3.0 · Arbeitsstand gegenüber `ccc662a`

Ausgangspunkt ist [Karls Testbericht vom 13.12.2026](Testing/Test_2026_12_13/Blender%205_3PT043_test.docx). Dieses Protokoll fasst den aktuellen Stand der gesamten Sitzung zusammen. Der [Nachtest](#nachtest) dokumentiert sieben Korrekturen, die gewünschte Kandidatenwiedergabe und die Entscheidung, den regulären Wool-Ablauf beizubehalten.

**Vor dem Testen** bitte den Paketstand prüfen. Die gleichnamigen ZIPs in `Testing/` und `Extension/` enthalten älteren Code. Die Versionsnummer 0.4.3 allein unterscheidet die Stände nicht. [Paketvergleich und Testablauf](#testphase)

## Umgesetzte Änderungen

### Stäbe, Platten und gemischte Modelle

- Manuelle Plattenoptimierung, Animation und gemischte Modelle verwenden dieselbe Dickenberechnung. `approximate` vergrößert bei Überlastung um 10 % und verkleinert sonst um 10 %. `utilization` multipliziert mit der Kubikwurzel der absoluten Ausnutzung. Bei aktiver Überlastungswarnung greift zusätzlich die Wachstumsregel aus Punkt 1. Die Dicke bleibt zwischen 0,01 und 100 cm.
- Vor der ersten Dickenänderung werden die benötigten Werte aller Platten im Frame geprüft. Fehlende, nicht endliche oder unzulässige Eingaben stoppen die Folgeaufträge mit Element- und Frameangabe. Der nächste Schritt übernimmt Dicke, Ausnutzung und Überlastungsstatus aus dem richtigen Vorgänger.
- `gradient` berechnet den Startzustand und anschließend die gewählte Schrittzahl bis einschließlich Endframe. `each_frame` optimiert die einzelnen Animationsframes separat. Bei gemischten Modellen können Stäbe und Platten unabhängig voneinander optimiert werden.
- `pipes` umfasst runde Hohl- und Vollprofile. Beim Hohlprofil folgt die Wanddicke der tatsächlichen Durchmesseränderung. Durchmesser und Wand haben jeweils 0,1 cm als Untergrenze.
- `rect` umfasst rechteckige Hohl- und Vollprofile. Höhe, Breite und gegebenenfalls Wand skalieren proportional. Die Mindestgröße beträgt je 0,1 cm. Für Durchmesser bzw. größte Außenabmessung gilt eine Obergrenze von 100 cm.
- `large_steel_hollow` behält bei der Optimierung die Mindestmaße von 50 cm Höhe, 23,6 cm Breite und 0,57 cm Wand. Der gemeinsame Skalierungsfaktor begrenzt die größte Seite auf 100 cm. Die Mindestmaße greifen anschließend je Abmessung. Bleibt ein Stab am oberen Limit nach Neuberechnung überlastet, nennt die Warnung seine ID.
- Bei Standardprofilen erfolgt die Auswahl innerhalb der Profilreihe. Die Oberfläche unterscheidet die Profilgruppen und erläutert die reine Rotationsoptimierung.

### Ausrichtung, Lasten und Modellübergabe

- **Optimize** wird je Stab festgelegt und wirkt unabhängig von der Querschnittsmethode. Bei `none` kann sich nur die Ausrichtung ändern. Die Rotation verwendet das zusammengehörige Momentenpaar an der Stelle mit dem größten resultierenden Biegemoment und berücksichtigt die bisherige Orientierung. Gleiche Trägheitsmomente oder vernachlässigbare Biegung lösen keine zusätzliche Drehung aus.
- **Normal** verwendet die ausgewertete Flächennormale einschließlich Objekttransformation und Shape Keys. Lose Kanten verwenden Z-up. Ausgangswinkel, Gradangaben, senkrechte und umgekehrt gerichtete Stäbe werden in Berechnung und Geometry Nodes konsistent behandelt.
- Die Umrechnung von Blender nach PyNite berücksichtigt die unterschiedlichen Hochachsen. Globale Kräfte werden als `(X, Z, Y)`, globale Momente als `(−MX, −MZ, −MY)` übergeben. Die Hebelarme für Momente in kN·cm werden in cm berücksichtigt. Ältere Lastdatensätze mit drei Komponenten bleiben lesbar.
- Eine globale Z-Linienlast und der globale Z-Anteil einer projizierten Flächenlast bleiben bei Profilrotation in Z. Lokale Lastanteile folgen den Stabachsen. Flächenlasten berücksichtigen je Lastart Normale, tatsächliche oder projizierte Fläche. Die Verteilung erfolgt auf die vier Knoten bzw. die beteiligten Randstäbe.
- Geometrie, Längen und Flächen beruhen auf dem ausgewerteten Modell in Weltkoordinaten. Die Plattenmasse berücksichtigt Fläche, Dicke und Dichte. Lastfaktoren wirken auf die Lasten und gehen nicht in die ausgegebene Masse ein.
- Verschiedene Plattenmaterialien behalten eigene Werte für E, G, Querkontraktionszahl und Dichte. Prüfungen betreffen unter anderem freie Innenmaße, positive Materialwerte und 25 positive Werte für benutzerdefinierte Knickkurven.
- `first_order_linear` erlaubt nur beidseitig wirkende Stäbe (`Full`). Die Oberfläche erklärt die Einschränkung und deaktiviert unpassende Optionen. Schon zugewiesene Zug- oder Druckstäbe werden vor dem Rechenlauf abgefangen.

### Auswertung, Anzeige und Berichte

- Bei Stäben zählt die maßgebende Ausnutzung aus Normalspannung einschließlich Knicken, Schub in beiden Richtungen und Torsion. Die Überlastungsanzeige berücksichtigt die Ausnutzungsgrenze 1,05 und separat die Schlankheit λ > 250. Das erklärt eine Warnung auch bei geringer Ausnutzung. Siehe Punkt 1 im Nachtest.
- Der Knicknachweis berücksichtigt bei Druck den kleineren Trägheitsradius. Die Auswertung der Knickkurve wurde begrenzt und mit einem Rückfallwert versehen. Die Torsionsberechnung wurde für alle sechs Profilgruppen überarbeitet. Bei Tabellenprofilen wird freie Torsion betrachtet. Wölbbehinderung ist nicht erfasst.
- Platten unterscheiden Membrankräfte je Länge und Spannungen. Beide Oberflächen, die kombinierten Spannungen und die maßgebenden Knickrichtungen gehen in die Auswertung ein. Die beiden Hauptspannungsrichtungen werden je Seite mit `atan2` und rechtwinklig zueinander bestimmt.
- Die mittlere Verformung bezieht sich auf die Ausgangslage am jeweils passenden Messpunkt, auch bei umgekehrter Reihenfolge. Die Auskragung verwendet den größten Abstand zum jeweils nächsten Auflager. Projektion und Stichhöhe berücksichtigen die Modelllage.
- Ansichtsfarben und Berichte verwenden dieselben manuellen bzw. automatischen Farbgrenzen. Vorzeichenbehaftete Werte erhalten symmetrische Grenzen, die Skala für Ausnutzung liegt um 1. Die kleinste Farbgrenze beträgt 0,001. Überlastete Elemente werden abgedunkelt.
- Die Farbauswertung berücksichtigt Einzelbilder, Endframe, Lücken und beide Plattenseiten. Für `s_x`, `s_y`, `T_xy`, `s_1` und `s_2` lässt sich Seite 1, Seite 2 oder der betragsgrößte Wert mit Vorzeichen auswählen.
- Berichte verwenden gültige Frames im gewählten Bereich und die tatsächlichen IDs in sortierter Reihenfolge. Einheiten, Längen und die angezeigten Fitnesswerte wurden abgeglichen. Der Generationenbaum wird für jeden Export neu aufgebaut.

### Geometrical, Formsuche und Fitness

- **Geometrical** ist wieder verfügbar. Die numerische Zuordnung der gespeicherten Methoden bleibt erhalten. Einzelbild, Animation und Formsuche funktionieren ohne FEA. Querschnittsoptimierung, Spannungsanzeige und FEA-Kriterien entfallen in diesem Modus.
- Auflager bleiben als Fixpunkte für **Wool threads**, **Assimilate** und weitere Transformationen verfügbar. Ohne Auflager können sich alle Punkte bewegen. Wool speichert seine Ausgangslängen unabhängig vom FEA-Ergebnis und aktualisiert im regulären Animationslauf einmal je Frame. Zum Sonderfall nach einer Formsuche siehe Punkt 4 im Nachtest.
- Länge verwendet die zugewiesenen Stäbe, ersatzweise alle Netzkanten. Fläche, Stichhöhe und Volumen stehen geometrisch zur Verfügung. Volumen ist für geschlossene Netze gedacht. Gewicht setzt zugewiesene Stäbe oder Platten mit Material voraus. Spannweite braucht mindestens zwei Auflager, Auskragung mindestens eines.
- Brute Force, genetischer Algorithmus, Gradientenverfahren und Bayes verwenden die zum Modell passenden Fitnesskriterien. Nur positiv gewichtete Kriterien mit nutzbarem Basiswert gehen in die Normierung ein. Sind alle Basiswerte unbrauchbar, wird die Suche abgewiesen. Berichte, Diagramme und Vorhersage berücksichtigen die verfügbaren Größen.
- Die Formsuche startet mit den zugewiesenen Ausgangsabmessungen. Das Gradientenverfahren prüft Variablen einzeln und führt die Änderungen anschließend in einem gemeinsamen, begrenzten Schritt aus. Beim genetischen Algorithmus wird auch der letzte Kandidat verarbeitet.
- Bei abgelehnter Basis, frühem Abbruch oder Fehler vor Annahme der neuen Basis werden vorherige Suchdaten und Frame 0 wiederhergestellt. Das ist keine Sicherung eines gesamten Rechenlaufs. Die Vorhersage prüft Aktualität und Chromosomenlänge und verarbeitet auch Zielwerte von null.

### Ergebnisstände und Rechenablauf

- Ergebnisversion 3, abgeschlossene Frames und die Unterscheidung zwischen Geometrical und FEA verhindern die gemeinsame Anzeige inkompatibler Ergebnisse. Ältere Dateien benötigen eine Neuberechnung. Das gilt auch beim Aktivieren der Erweiterung mit bereits geöffneter Datei.
- Manuelle Optimierung bleibt am Zielframe. Unterbrochene Schritte geben unvollständige Ergebnisse nicht als fertig aus. Bei Fehlern im Timer werden Folgeaufträge gestoppt und Rechenressourcen freigegeben.
- Getrennte Rechenpakete verarbeiten die jeweils anstehenden Modelle. Die Übergabe an die Rechenprozesse verwendet temporäre Verzeichnisse. Die automatische Speicherbereinigung bleibt aktiv.
- [README](README.md), [Installationsprüfung](Extension/check_installed.py) und [Blender-Regressionstests](Testing/check_optimization.py) dokumentieren bzw. prüfen die neuen Abläufe.

## Nachtest

Die Nummern entsprechen der gemeinsamen Durchsicht. Die zusätzlichen Prüfungen sind jetzt Teil von [Testing/check_optimization.py](Testing/check_optimization.py).

### 1. Korrigiert – Größenänderung bei Überlastung

`overstress` kann durch die Schlankheit ausgelöst werden, obwohl die Ausnutzung unter 1 liegt. Würde der ausnutzungsbasierte Schritt ein gewarntes Element verkleinern oder unverändert lassen, verwendet er jetzt einen Wachstumsfaktor von 1,1. Das entspricht dem vorhandenen Schritt von `approximate`. Wenn die Ausnutzung selbst eine Vergrößerung ergibt, bleibt ihr Faktor maßgebend. Die Größenlimits gelten weiterhin. Bei Tabellenprofilen wird die Zielhöhe auf die Profilreihe abgebildet. Die Warnung wird erst durch eine neue Berechnung aktualisiert.

| Rechenfall | Ausgangswert | Vor der Korrektur nach einem Schritt | Nach der Korrektur nach einem Schritt |
| --- | --- | --- | --- |
| 2 m langer Kragstab, rundes Vollprofil, 0,1 kN Druck, `pipes` | Ø 1,2 cm, λ 333,3, Ausnutzung 4,87 % | Ø 0,438 cm | Ø 1,32 cm, nach zwei Schritten 1,452 cm |
| Plattenelemente 1 × 1 m, `utilization` | Dicke 0,5 cm, λ 3 464,2, Ausnutzung 2,44 % | 0,145 cm | 0,55 cm |

Für den Nachtest wurde in beiden Modellen der Lastfaktor auf 1 gesetzt und das Eigengewicht über die Dichte ausgeschaltet. Beim Stab lag die Einspannung am Ursprung, die Last am freien Ende in −X und `buckling_resolution` bei 1. Das Plattenmodell bestand aus vier C25/30-Elementen mit insgesamt 2 × 2 m. Z war an allen Knoten gesperrt, X entlang x = 0 und Y entlang y = 0. Die drei Knoten bei x = 2 m erhielten in X jeweils −0,1, −0,2 und −0,1 kN.

Die Schlankheitsformeln und die Grenze λ > 250 blieben unverändert. Im Plattencode sind Kantenlängen und Trägheitsradius in cm angegeben. Der zusätzlich verwendete Faktor 5 wurde in diesem Nachtest fachlich nicht bewertet.

### 2. Beibehalten – gespeicherte Form je Frame

Brute Force speicherte in Geometrical auf Frame 1 den Shape Key 0,1. Nach dem Wechsel zur FEA und manueller Einstellung auf 0,8 verwendet die Einzelberechnung weiterhin den gewählten Kandidaten 0,1. Die zugehörige Fläche beträgt im Test 4,2 m². Dieses Verhalten ist gewünscht.

### 3. Korrigiert – Auflager beim Wechsel zur FEA

Die Benutzerführung kehrt zu den Auflagern zurück. Vorhandene Bedingungen bleiben gespeichert. Mit **Use existing supports** lassen sie sich übernehmen. Alternativ können die Auflager mit **Set** festgelegt werden. Ohne Auflager bleibt der FEA-Start gesperrt. Geometrical lässt weiterhin freie Modelle zu. Die Anzahl der Auflager allein belegt keine Stabilität.

### 4. Beibehalten – Wool ohne Shape Keys

**Regulärer Ablauf.** [Wool threads](operators.py) benötigt und erzeugt keine Shape Keys. Jeder Schritt setzt an den aktuellen Vertexpositionen des Grundnetzes an. Als Referenz speichert Wool die ursprünglichen Kantenlängen in `process["wool_lengths"]`. Die Simulation bleibt in lokalen Objektkoordinaten. Dafür ist keine zusätzliche Multiplikation mit `matrix_world` erforderlich.

Im [Regressionstest](Testing/check_optimization.py) mit zwei Kanten ohne Shape Keys und ohne Auflager stieg die Stichhöhe über drei Frames von 1 auf 2 und dann auf 3 cm. Die Verformung setzte sich von Frame zu Frame fort.

**Sonderfall nach einer Formsuche.** Im untersuchten Brute-Force-Modell waren bereits Shape Keys und gespeicherte Kandidaten vorhanden.

In Geometrical pausiert [geometry.update_translation](geometry.py) außerhalb des Transformationsmodus die fortlaufenden Transformationen, sobald Kandidaten in `individuals` vorliegen. So verändert sich das Grundnetz beim Vergleich der Kandidaten nicht. Das betrifft auch Assimilate, Actuator, Goal und Crown. Der Animationsbereich zeigt jetzt einen Hinweis, wenn betroffene Updates aktiviert sind.

Im Kontrollversuch mit vorübergehend aufgehobener Sperre wurde Wool in drei Frames dreimal aufgerufen. Das Grundnetz erreichte rund 12 cm Stichhöhe. Die von Blender ausgewertete Geometrie mit aktiven Shape Keys lieferte dreimal 0 cm. Der Schutz und der Hinweis bleiben für diesen Sonderfall erhalten.

### 5–9. Weitere Korrekturen

| Nr. | Auslöser | Ergebnis im Nachtest |
| --- | --- | --- |
| 5 | Die Zahl der Shape Keys ändert sich nach der Suche. | Chromosomenbericht und Generationenbaum warnen vor dem Schreiben und öffnen keine veraltete HTML-Datei. Geprüft wird die Anzahl. Umbenennungen oder Umsortierungen bei gleicher Anzahl erkennt diese Prüfung nicht. |
| 6 | Ein unbelastetes `rect_hollow` mit 20 × 5 cm und 1 cm Wand unterschritt die Eingabegrenzen. | Der gemeinsame Faktor hält Höhe, Breite und gegebenenfalls Wand bei mindestens 0,1 cm. Im Beispiel bleiben 2 × 0,5 cm und 0,1 cm Wand. Das Vollprofil mit gleichem Seitenverhältnis erreicht 0,4 × 0,1 cm. |
| 7 | Die gespeicherte Auswahl `pipes` verlängerte eine reine Plattenanimation von Frame 1–2 auf 1–5. | Es zählen nur vorhandene Platten und passende Stabgruppen. Der Test bleibt bei 1–2. Die je Stab gewählte Rotationsoptimierung bleibt unabhängig aktiv. |
| 8 | Assimilate verlängerte eine Kante trotz erreichter Ziellänge von 2 m. | Bei Ziellänge bleibt die Kante stehen. Aus 1,999 m und 2,001 m erreicht sie mit 1 % Schritt jeweils 2 m, mit und ohne Fixpunkt. |
| 9 | Eine ungültige eigene Knickkurve blockierte die Materialzuweisung in Geometrical bei ausgeblendetem Eingabefeld. | Die geometrische Auswertung verwendet die Dichte. Vor einer FEA müssen fehlende Knickkurven korrigiert und das Material neu zugewiesen werden. Die Meldung nennt Elementgruppe und ID. |

### Bewusste Grenzen und Bedienhinweise

- Nach Modell-, Last- oder Materialänderungen muss der Nutzer neu rechnen. Es gibt keine vollständige automatische Änderungserkennung. Bei einem per Python erzwungenen Wechsel von erster zu zweiter Ordnung blieb der alte Frame als fertig markiert. Der normale Bedienweg kann die Auswahl sperren.
- Geometrical und FEA haben keine separaten Ergebnisarchive. Eine neue Berechnung kann Werte desselben Frames überschreiben. Für einen direkten Vergleich vorher eine Kopie oder einen Export sichern.
- Berichte landen weiter in festen Unterordnern wie `Phaenotyp-members`, `Phaenotyp-quads` und `Phaenotyp-frames`. Zwei Blend-Dateien im selben Ordner können die gleichen Exportziele verwenden. Für die Testreihe je Modell einen eigenen Ordner verwenden.

## Testphase

### Geprüfter Stand

- **Testpakete** – Nach den Korrekturen wurden mit [Extension/build.py](Extension/build.py) drei separate Pakete gebaut und validiert. Die ZIPs im Projekt wurden nicht ersetzt. Die neuen SHA-256-Präfixe lauten für Linux x64 `f0d485f8e57ea1ca`, Windows x64 `af481814bfe73095` und macOS arm64 `67e33b477f8c7cc9`.
- **Linux x64, Blender 5.3.0** – [Testing/check_optimization.py](Testing/check_optimization.py) lieferte 75 bestandene Prüfungen mit einer Kopie von Karls `Fachwerk_klein.blend` und nochmals 75 mit `-- --generated`. Beide Läufe verwenden dieselben Prüfungen, echte PyNite-Berechnungen mit SciPy und eine direkt abgearbeitete Auftragsliste.
- **Separate Rechenprozesse** – `-- --worker` bestand mit Rechteckhohlprofilen und Platten über die Frames 1–3 mit zwei Optimierungsschritten.
- **Offline-Installation** – Das neue Linux-Paket bestand die Prüfung in einem isolierten Blender-Profil einschließlich Bayes, PyNite mit und ohne Sparse-Matrizen, Geometrical, Berichten und lokalem Fortschrittsserver. Die interaktive Bedienung, Karls vollständige Modellreihe und native Testläufe unter Windows und macOS stehen aus.

### Empfohlene Reihenfolge

1. **Paket und Ausgangsmodell festhalten.** Prüfsumme, Blender-Version, Betriebssystem, SciPy-Einstellung und Datei dokumentieren. Mit Kopien arbeiten. Je Fall Start- und Endframe, erwarteten Wert, Istwert und Screenshot sichern.
2. **Punkte 1–3 im Bedienablauf prüfen.** Jeweils einen Kontrolllauf ohne vorangegangene Optimierung durchführen. Vor dem FEA-Start und danach Shape Keys und Fläche vergleichen. Bei der Größenänderung Ausnutzung, λ, Warnung und Abmessungen pro Schritt protokollieren.
3. **Zustandswechsel testen.** Punkte 4–9 jeweils in einer frischen Szene und nach einem Moduswechsel prüfen. Zusätzlich Speichern, erneutes Öffnen, Abbruch und Neustart einbeziehen.
4. **Karls Fälle mit der Bedienoberfläche wiederholen.** Die Bildnummern beziehen sich auf den verlinkten Word-Bericht. Für jeden Lauf die gleichen Lasten, Auflager und Ausgangsmaße verwenden.

| Bilder | Fall | Vergleich |
| --- | --- | --- |
| 5–7 | 10-cm-Betonplatte, fünf Schritte | Einzelbild, fünf manuelle Schritte und automatische Folge auf gleiche Enddicken und vollständige Frames prüfen. |
| 16–19 | Stäbe und Platten gemeinsam | Ohne Optimierung, nur Stäbe, nur Platten und beide zusammen prüfen. Besonders die früheren Fehler in Bild 17 und 19 nachstellen. |
| 11–13 | Rechteckhohlprofile und große Stahlhohlprofile | `rect` gezielt auswählen. Nach einem und mehreren Schritten Mindestmaße, individuelle Skalierung und 100-cm-Grenze prüfen. |
| 1–4, 8–10, 14–15 | Fachwerk, Brücken mit zwei Shape Keys, Bayes, verdrehte I-Profile, Rechteckvollprofile und Momentenfreigaben | Bereits funktionierende Fälle mit denselben Schrittzahlen wiederholen. Bei Profilrotation zusätzlich globale Z-Last, lokale Last und projizierte Flächenlast getrennt vergleichen. |

**Abschluss der Testreihe**

Für denselben Stab und dieselbe Plattenseite Zahlen, Warnfarbe und Bericht vergleichen. Einzelbild, fehlende Frames, Endframe und Export nach neuer Formsuche abdecken. Abschließend die installierten Pakete auf den drei Zielplattformen testen.
