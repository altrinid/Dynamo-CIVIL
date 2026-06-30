# Corridor → Solids (Ersatz für `Corridor.GetSolids`)

Graph: `02_Geometrische_Stationen_Signifikanker_Punkt_REV2025.dyn`

## Was an `Corridor.GetSolids` nicht stimmt (warum "Empty List")

Zwei Ursachen – die erste ist die wahrscheinlichste:

### 1) Der `corridor`-Eingang ist vermutlich `null`
Die Verdrahtung im Graph ist:

```
Civil3D.UI.AlignmentDropDown
   → CivilObject.Name            (= ACHSEN-Name, z.B. "Achse 1")
   → Selection.CorridorByName    (sucht einen CORRIDOR mit genau diesem Namen)
   → Corridor.GetSolids.corridor
```

`CorridorByName` bekommt also den **Namen der Achse**, sucht damit aber einen
**Corridor** mit exakt diesem Namen. Ein Corridor heißt fast nie genauso wie
seine Achse → `CorridorByName` liefert `null` → `GetSolids` gibt eine **leere
Liste** zurück. Nur der `corridor`-Port ist überhaupt verbunden, die übrigen
fünf laufen auf Default (leerer String).

**Schnelltest:** Hänge an den Ausgang von `CorridorByName` einen Watch. Steht
dort `null`, ist genau das das Problem.

### 2) Die Filter-Eingänge sind leer und `GetSolids` ist heikel
`Corridor.GetSolids(baselineName, regionName, assemblyName, codeName, side)`
bildet Solids nur aus **Shapes** (geschlossenen, codierten Flächen der
Assembly). Fehlt ein passender `codeName`/`side`, hat die Assembly keine Shapes,
oder ist der Corridor nicht neu gebaut, kommt nichts. Zusätzlich ist der Node
versionsabhängig fehlerhaft (DynamoDS/Dynamo Issue #9774).

## Lösung A – Node behalten, richtig füttern
- **corridor:** einen *echten Corridor* übergeben. Entweder `CorridorByName` den
  **Corridor-Namen** geben (nicht den Achsennamen), oder einen Corridor-Auswahl-
  Node verwenden.
- **baselineName / regionName / assemblyName:** leer lassen = alle.
- **codeName:** der **Shape-Code** aus der Assembly (z.B. `Pave1`, `Datum`, …).
- **side:** `Left` / `Right` oder leer.
- Voraussetzung: Corridor ist gebaut/aktuell **und** die Assembly hat Shapes.

## Lösung B – Python-Node `corridor_get_solids.py` (empfohlen)
Robuster Ersatz. Nutzt die stabile API
`Corridor.ExportSolids(ExportCorridorSolidsParams, btrId)` (= Befehl
`EXPORTCORRIDORTOSOLIDS`) und erzeugt **echte AutoCAD-3D-Solids**. Braucht keine
Code-/Side-Filter und findet den Corridor auch über den Achsennamen.

**Einbau:**
1. `Corridor.GetSolids` löschen, einen **Python-Node (CPython3)** einsetzen und
   den Inhalt von `corridor_get_solids.py` einfügen.
2. **IN[0]** = Corridor *oder* Corridor-Name *oder* Achsen-Name (z.B. direkt das
   bestehende `CivilObject.Name` / Achsen-Dropdown). Bei nur einem Corridor in
   der Zeichnung reicht auch ein leerer Eingang.
3. Optional **IN[1]** = Ziel-Layer (Default `C_Corridor_Solids`),
   **IN[2]** = Liste von Shape-Codes (Default: alle).

**Ausgang:** `OUT = [handles, log]`
- `handles` – Liste der Handles der erzeugten Solids
- `log` – Protokoll (welcher Corridor, Anzahl Solids, Hinweise)

**Weiter in der vorhandenen Pipeline** (`… → Object.Geometry → Solid.Difference`):
Die Solids liegen danach echt in der Zeichnung. Davor einfach einen
„Alle Objekte auf Layer"-Node (Layer `C_Corridor_Solids`) setzen und in den
bestehenden `Object.Geometry`-Node führen – der Rest des Graphen bleibt gleich.

### Welche Infos brauche ich von dir?
- Wie heißt der **Corridor** (oder die Achse, auf der er liegt)?
- Sollen **alle** Materialien als Solids raus oder nur bestimmte **Shape-Codes**?
- Reichen die Solids als echte AutoCAD-Objekte, oder müssen sie zwingend zurück
  in die Dynamo-Geometrie-Pipeline (dann den Layer-Weg oben nehmen)?

## Quellen
- Corridor.ExportSolids / ExportCorridorSolidsParams – Autodesk Civil 3D .NET API
  (Methoden auf `Corridor`, `Baseline`, `BaselineRegion`).
- DynamoDS/Dynamo Issue #9774 – „Corridor.GetSolids not working".
