# -*- coding: utf-8 -*-
# =====================================================================================
# 02 REV2025 - Corridor -> Solids
#   Ersatz fuer den leeren/toten Node  "Corridor.GetSolids"
#   (Autodesk.Civil.DynamoNodes.Corridor.GetSolids)
#   Civil 3D 2025 / Dynamo 3.x / CPython3
#
# WAS DER NODE MACHT
#   Erzeugt ECHTE AutoCAD-3D-Solids (Solid3d) aus dem Corridor - genau wie der
#   Befehl EXPORTCORRIDORTOSOLIDS ("Volumenkoerper aus Korridor extrahieren") -
#   ueber die offizielle .NET-API:
#       Corridor.ExportSolids(ExportCorridorSolidsParams, blockTableRecordId)
#
# WARUM STATT Corridor.GetSolids
#   Corridor.GetSolids ist versionsabhaengig fehleranfaellig (DynamoDS/Dynamo
#   Issue #9774) und liefert nur dann etwas, wenn die Assembly SHAPES mit Codes
#   hat UND die 5 Filter exakt passen. ExportSolids ist seit C3D 2017 stabil und
#   braucht keine Code-/Side-Filter.
#
#   Haeufigste reale Ursache fuer "Empty List": der Corridor war NULL, weil
#   CorridorByName ueber das Achsen-Dropdown den ACHSEN-Namen statt eines
#   Corridor-Namens bekam. Dieser Node ist dagegen robust - er findet den
#   Corridor auch ueber den Achsennamen (Baseline) oder nimmt den einzigen
#   vorhandenen Corridor.
#
# EINGANG
#   IN[0] = Corridor  ODER  Corridor-Name (str)  ODER  Achsen-Name (str)
#           ODER nichts -> nimmt den einzigen Corridor der Zeichnung
#   IN[1] = (optional) Ziel-Layer-Name          (Default "C_Corridor_Solids")
#   IN[2] = (optional) Liste von Shape-Codes     (Default: alle Codes)
#           z.B. ["Pave1","Pave2"]  -> nur diese Materialien exportieren
#
# AUSGANG
#   OUT = [ handles, log ]
#     [0] handles : Liste der Handles der erzeugten Solid3d (Strings)
#     [1] log     : Protokoll (welcher Corridor, Anzahl Solids, Hinweise)
#
# WEITERVERARBEITUNG IN DYNAMO
#   Die Solids liegen danach echt in der Zeichnung auf dem Ziel-Layer.
#   Fuer die bestehende Geometrie-Pipeline (Object.Geometry -> Solid.Difference):
#     [Alle Objekte auf Layer "C_Corridor_Solids"] -> [Object.Geometry] -> ...
# =====================================================================================

import clr
clr.AddReference('AcDbMgd')
clr.AddReference('AcMgd')
clr.AddReference('AcCoreMgd')
clr.AddReference('AeccDbMgd')
from Autodesk.AutoCAD.ApplicationServices import Application
from Autodesk.AutoCAD.DatabaseServices import (
    OpenMode, SymbolUtilityServices, LayerTableRecord)
from Autodesk.Civil.ApplicationServices import CivilApplication
from Autodesk.Civil.DatabaseServices import ExportCorridorSolidsParams


def get_name(x):
    """Name aus Dynamo-Wrapper / String / None herausziehen."""
    if x is None:
        return ""
    if isinstance(x, str):
        return x
    try:
        return x.Name
    except Exception:
        return ""


def arg(i, default):
    """Sicheres Lesen optionaler Eingaenge."""
    try:
        v = IN[i]
    except Exception:
        return default
    return default if v is None else v


# --- Eingaenge -----------------------------------------------------------------
target = get_name(arg(0, "")).strip()
LAYER = (arg(1, "C_Corridor_Solids") or "C_Corridor_Solids")
codes = arg(2, None)
if isinstance(codes, str):
    codes = [codes]

log = []
handles = []

adoc = Application.DocumentManager.MdiActiveDocument
db = adoc.Database
civ = CivilApplication.ActiveDocument


def ensure_layer(tr, name):
    """Layer anlegen, falls nicht vorhanden."""
    lt = tr.GetObject(db.LayerTableId, OpenMode.ForRead)
    if lt.Has(name):
        return
    lt.UpgradeOpen()
    ltr = LayerTableRecord()
    ltr.Name = name
    lt.Add(ltr)
    tr.AddNewlyCreatedDBObject(ltr, True)


lock = adoc.LockDocument()
try:
    tr = db.TransactionManager.StartTransaction()
    try:
        # 1) Alle Corridore der Zeichnung sammeln -----------------------------
        corr_ids = []
        try:
            for cid in civ.CorridorCollection:
                corr_ids.append(cid)
        except Exception as e:
            log.append("CorridorCollection-Fehler: %s" % e)

        if not corr_ids:
            raise Exception("Kein Corridor in der Zeichnung gefunden.")

        # 2) Ziel-Corridor bestimmen (robust) ---------------------------------
        chosen = None
        avail = []
        tl = target.lower()

        # 2a) exakter Corridor-Name
        for cid in corr_ids:
            c = tr.GetObject(cid, OpenMode.ForRead)
            avail.append(c.Name)
            if tl and c.Name.strip().lower() == tl:
                chosen = c
                break

        # 2b) ueber Baseline-Achsenname (falls ein Achsenname uebergeben wurde)
        if chosen is None and tl:
            for cid in corr_ids:
                c = tr.GetObject(cid, OpenMode.ForRead)
                try:
                    for bl in c.Baselines:
                        al = tr.GetObject(bl.AlignmentId, OpenMode.ForRead)
                        if al.Name.strip().lower() == tl:
                            chosen = c
                            break
                except Exception:
                    pass
                if chosen is not None:
                    break

        # 2c) genau ein Corridor -> nimm ihn
        if chosen is None and len(corr_ids) == 1:
            chosen = tr.GetObject(corr_ids[0], OpenMode.ForRead)

        if chosen is None:
            raise Exception(
                "Corridor '%s' nicht gefunden. Vorhandene Corridore: %s"
                % (target, ", ".join(avail)))

        log.append("Corridor: %s" % chosen.Name)

        # 3) Export-Parameter -------------------------------------------------
        p = ExportCorridorSolidsParams()
        p.ExportShapes = True         # Shapes (Flaechen/Materialien) als Solids
        p.CreateSolidForShape = True  # echte 3D-Solids (Solid3d) erzeugen
        p.SweepSolidForShape = True   # sauberer, gesweepter Solid je Shape
        p.ExportLinks = False         # Links NICHT als Koerper exportieren
        if codes:
            try:
                for c in codes:
                    p.IncludedCodes.Add(c)
                log.append("IncludedCodes: %s" % ", ".join(codes))
            except Exception as e:
                log.append("IncludedCodes konnte nicht gesetzt werden: %s" % e)

        # 4) Solids exportieren (in den Modellbereich) ------------------------
        ms_id = SymbolUtilityServices.GetBlockModelSpaceId(db)
        ids = chosen.ExportSolids(p, ms_id)

        n = 0
        try:
            n = ids.Count
        except Exception:
            pass
        log.append("Export: %d Solid(s) erzeugt." % n)

        # 5) Layer setzen + Handles sammeln -----------------------------------
        if n > 0:
            ensure_layer(tr, LAYER)
            for sid in ids:
                try:
                    so = tr.GetObject(sid, OpenMode.ForWrite)
                    so.Layer = LAYER
                    handles.append(so.Handle.ToString())
                except Exception as e:
                    log.append("Solid-Fehler: %s" % e)
            log.append("Layer: %s" % LAYER)
        else:
            log.append("Hinweis: 0 Solids. Pruefe ob (a) die Assembly SHAPES "
                       "mit Codes hat, (b) der Corridor gebaut/aktuell ist, "
                       "(c) ggf. ExportLinks=True noetig ist.")

        tr.Commit()
    finally:
        tr.Dispose()
finally:
    lock.Dispose()

log.append("Fertig: %d Handle(s)." % len(handles))
OUT = [handles, log]
