"""Persistentes Speicherschema (P4, siehe docs/backlog.md "Konzept: Modul-basierte, geführte
Analyse") -- schreibt den Sitzungs-Zustand (st.session_state["module_results"]) bei jeder
Änderung nach Platte, damit er einen Browser-Reload übersteht. Streamlit's session_state
selbst überlebt das NICHT (ein harter Reload erzeugt eine neue Session/WebSocket-Verbindung,
Navigation zwischen Modulseiten dagegen schon).

Session-Identifikation über eine ID, die in `st.session_state` gehalten und in der URL
(st.query_params) gespiegelt wird, NICHT über ein Login-/Patienten-System (das gibt es noch
nicht -- Uploads landen weiterhin alle im gemeinsamen `_uploads`-Namespace, siehe
core/audio.py). Ein Reload mit derselben URL laedt dieselbe Sitzung zurueck, ein neuer Tab ohne
den Query-Parameter bekommt eine neue Sitzung.

Warum zwei Quellen (RANDNOTIZ-28): die Links von `st.navigation()` zeigen auf den nackten
Seitenpfad, der Query-Parameter ist nach jedem Seitenwechsel weg. Die URL allein kann die
laufende Sitzung also nicht tragen; der Zustand allein ueberlebt keinen harten Reload. Deshalb
entscheidet `bestimme_session_id()` aus beidem, und `get_session_id()` traegt das Ergebnis
wieder in die URL ein.

`streamlit` wird bewusst ERST IN DEN FUNKTIONEN importiert, die es brauchen (wie in
core/report_export.py): die Referenzsuche (load_previous_session_values) arbeitet nur auf den
JSON-Dateien und muss ohne Oberfläche testbar sein -- die Testsuite läuft ausdrücklich ohne
streamlit (siehe tests/requirements.txt). Genau an dieser Funktion hingen zwei Fehler, die
mangels Tests monatelang unbemerkt blieben (RANDNOTIZ-25 und RANDNOTIZ-26).

Schema Version 1: schema_version/session_id/created_at/updated_at + module_results OHNE rohe
Audio-Bytes (die liegen schon als WAV-Dateien unter derived/_uploads/, referenziert per
recording_path -- beim Laden werden die Bytes bei Bedarf neu von der Platte gelesen, statt sie
doppelt/redundant im JSON zu halten).
"""

import json
import os
import uuid
from datetime import datetime, timezone

SCHEMA_VERSION = 1
DERIVED_DIR = os.environ.get("NEUROVOICE_DERIVED_DIR", "/derived")
SESSIONS_DIR = os.path.join(DERIVED_DIR, "_sessions")


SESSION_ID_KEY = "_session_id"


def neue_session_id() -> str:
    """Eine frische, zufaellige Sitzungs-ID."""
    return uuid.uuid4().hex[:12]


def bestimme_session_id(param_id: str | None, state_id: str | None, neue_id: str) -> str:
    """Welche Sitzungs-ID gilt -- aus "URL-Parameter vorhanden?" und "Zustand befuellt?".

    Bewusst eine REINE Funktion ohne streamlit: genau diese Entscheidung war der Kern von
    RANDNOTIZ-28 und liess sich bis dahin nur mit laufender Oberflaeche pruefen (Etappe 7 in
    docs/konzept_zuverlaessigkeit.md). Der Streamlit-Teil darum herum (get_session_id) ist nur
    noch Lesen und Zurueckschreiben.

    Die drei Faelle:

    * **URL-Parameter vorhanden** -> er gewinnt. Das ist der Zweck des Parameters (P4): ein
      harter Reload und eine weitergegebene URL muessen dieselbe Sitzung wiederfinden, auch
      wenn der Zustand dabei (neue WebSocket-Verbindung) leer ist. Steht im Zustand eine
      ANDERE ID, hat jemand die URL gewechselt -- dann ist die URL die Absicht.
    * **Kein Parameter, aber Zustand befuellt** -> die laufende Sitzung gilt weiter. Das ist
      RANDNOTIZ-28: die Links von st.navigation() zeigen auf den nackten Seitenpfad, nach
      jedem Seitenwechsel ist der Parameter weg. Bisher entstand hier eine NEUE ID, obwohl
      dieselbe Sitzung weiterlief -- die Sitzung zerfiel in mehrere Dateien und konnte sich
      als eigene "Voraufnahme" wiederfinden.
    * **Weder noch** -> eine neue Sitzung. Auch der ausdrueckliche Neuanfang
      (reset_session_id(), views/start.py "Neue:r Proband:in") landet hier, weil er BEIDE
      Quellen leert; wuerde er nur die URL leeren, hielte der Zustand die alte Sitzung fest.
    """
    if param_id:
        return param_id
    if state_id:
        return state_id
    return neue_id


def get_session_id() -> str:
    """Die ID der laufenden Sitzung -- aus URL-Parameter bzw. session_state (siehe
    bestimme_session_id()), beides danach wieder in Deckung gebracht.

    Der Zustand ist das Gedaechtnis ueber Seitenwechsel hinweg, die URL bleibt die
    wiederfindbare Adresse der Sitzung (P4)."""
    import streamlit as st

    param_id = st.query_params.get("session")
    sid = bestimme_session_id(param_id, st.session_state.get(SESSION_ID_KEY), neue_session_id())

    st.session_state[SESSION_ID_KEY] = sid
    if param_id != sid:
        # Nach einem Seitenwechsel fehlt der Parameter -- wieder eintragen, sonst nennt die
        # Oberflaeche eine ID, unter der nichts gespeichert ist (RANDNOTIZ-28, Folge 1).
        st.query_params["session"] = sid
    return sid


def reset_session_id() -> None:
    """Beendet die laufende Sitzung fuer diesen Browser-Tab: leert URL-Parameter UND Zustand,
    sodass der naechste get_session_id()-Aufruf eine neue Sitzung beginnt. Beides zusammen --
    nur die URL zu leeren wuerde seit RANDNOTIZ-28 nichts mehr bewirken."""
    import streamlit as st

    st.session_state.pop(SESSION_ID_KEY, None)
    if "session" in st.query_params:
        del st.query_params["session"]


def _session_file(session_id: str) -> str:
    os.makedirs(SESSIONS_DIR, exist_ok=True)
    # Session-ID kommt aus unserer eigenen uuid4()-Erzeugung, aber defensiv trotzdem
    # sanitisieren -- gleiches Pfad-Traversal-Prinzip wie bei save_uploaded_wav().
    safe_id = "".join(c for c in session_id if c.isalnum())[:64] or "unknown"
    return os.path.join(SESSIONS_DIR, f"{safe_id}.json")


def save_session_snapshot(session_id: str) -> None:
    """Schreibt st.session_state['module_results'] nach Platte -- OHNE audio_bytes."""
    import streamlit as st

    module_results = st.session_state.get("module_results", {})

    serializable = {}
    for module, subtasks in module_results.items():
        serializable[module] = {}
        for subtask, takes in subtasks.items():
            serializable[module][subtask] = [
                {k: v for k, v in take.items() if k != "audio_bytes"}
                for take in takes
            ]

    path = _session_file(session_id)
    existing_created_at = None
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                existing_created_at = json.load(f).get("created_at")
        except (json.JSONDecodeError, OSError):
            existing_created_at = None

    now = datetime.now(timezone.utc).isoformat()
    payload = {
        "schema_version": SCHEMA_VERSION,
        "session_id": session_id,
        # P10 (docs/backlog.md): Proband:innen-Zuordnung -- subject_id gilt ueber mehrere
        # Sitzungen hinweg (core/subject_store.py), Alter wird JE SITZUNG neu erfasst.
        "subject_id": st.session_state.get("subject_id"),
        "subject_age_at_session": st.session_state.get("subject_age"),
        # Punkt 20 (docs/backlog.md): Aufnahmebedingungen der Sitzung -- die je Take gestempelte
        # Kopie steckt ohnehin in `modules`, das hier ist der aktuelle Sitzungs-Stand, damit ein
        # Reload das Formular nicht leer zuruecklaesst.
        "recording_setup": st.session_state.get("recording_setup"),
        "created_at": existing_created_at or now,
        "updated_at": now,
        "modules": serializable,
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def load_session_snapshot(session_id: str) -> None:
    """Laedt eine gespeicherte Sitzung zurueck in st.session_state, falls vorhanden UND
    st.session_state noch leer ist (verhindert, dass ein Laden waehrend derselben Sitzung
    frische, noch nicht gespeicherte Aenderungen ueberschreibt)."""
    import streamlit as st

    path = _session_file(session_id)
    if not os.path.exists(path):
        return

    try:
        with open(path, encoding="utf-8") as f:
            payload = json.load(f)
    except (json.JSONDecodeError, OSError):
        return

    # P10: subject_id/Alter IMMER uebernehmen, unabhaengig vom module_results-Fruehausstieg
    # unten -- leichtgewichtig, kein Risiko frische Take-Aenderungen zu ueberschreiben (anders
    # als module_results, das deshalb den strengeren Guard behaelt).
    if payload.get("subject_id") and not st.session_state.get("subject_id"):
        st.session_state["subject_id"] = payload["subject_id"]
    if payload.get("subject_age_at_session") is not None and st.session_state.get("subject_age") is None:
        st.session_state["subject_age"] = payload["subject_age_at_session"]
    if payload.get("recording_setup") and not st.session_state.get("recording_setup"):
        st.session_state["recording_setup"] = payload["recording_setup"]

    if st.session_state.get("module_results"):
        return

    module_results = {}
    for module, subtasks in payload.get("modules", {}).items():
        module_results[module] = {}
        for subtask, takes in subtasks.items():
            restored = []
            for take in takes:
                recording_path = take.get("recording_path")
                audio_bytes = b""
                if recording_path and os.path.exists(recording_path):
                    with open(recording_path, "rb") as af:
                        audio_bytes = af.read()
                restored.append({**take, "audio_bytes": audio_bytes})
            module_results[module][subtask] = restored

    st.session_state["module_results"] = module_results
    st.session_state["_session_loaded_at"] = payload.get("updated_at")


def _als_zeitpunkt(wert) -> datetime | None:
    """ISO-Zeitstempel -> datetime (immer mit Zeitzone, naive Angaben gelten als UTC).

    Verglichen wird ueber datetime und nicht ueber die Zeichenkette: bei gemischten
    Zeitzonen-Angaben waere ein Zeichenkettenvergleich schlicht falsch, und genau solche
    stillen Fehlordnungen sind der Grund fuer RANDNOTIZ-25."""
    if not wert:
        return None
    try:
        zeit = datetime.fromisoformat(str(wert))
    except ValueError:
        return None
    return zeit if zeit.tzinfo else zeit.replace(tzinfo=timezone.utc)


def aufnahmezeitpunkt(payload: dict) -> datetime | None:
    """Der AUFNAHMEZEITPUNKT einer gespeicherten Sitzung -- der frueheste `recorded_at` ihrer
    Versuche, ersatzweise `created_at`.

    RANDNOTIZ-25: `updated_at` ist der Zeitpunkt des letzten SPEICHERNS. Eine alte Sitzung, die
    nur einmal erneut geoeffnet und gespeichert wurde, bekommt dadurch ein frisches
    `updated_at` und galt bisher als die "juengste" Referenz -- angezeigt wurde aber ihr altes
    `created_at`. Auswahl und Anzeige muessen auf demselben, fachlich richtigen Zeitstempel
    beruhen, und das ist der Zeitpunkt der Aufnahme.

    Der frueheste statt des spaetesten `recorded_at`, weil er den BEGINN der Sitzung markiert
    und damit dieselbe Bedeutung hat wie `created_at` (erstes Speichern) -- nur so ist der
    Ersatzwert mit dem Regelfall vergleichbar."""
    zeiten = [
        _als_zeitpunkt(take.get("recorded_at"))
        for subtasks in (payload.get("modules") or {}).values()
        for takes in (subtasks or {}).values()
        for take in (takes or [])
    ]
    zeiten = [z for z in zeiten if z is not None]
    if zeiten:
        return min(zeiten)
    return _als_zeitpunkt(payload.get("created_at"))


def _aufnahmezeitpunkt_der_sitzung(session_id: str) -> datetime | None:
    """Aufnahmezeitpunkt einer Sitzung anhand ihrer gespeicherten Datei, oder None."""
    pfad = _session_file(session_id)
    if not os.path.exists(pfad):
        return None
    try:
        with open(pfad, encoding="utf-8") as f:
            return aufnahmezeitpunkt(json.load(f))
    except (json.JSONDecodeError, OSError):
        return None


def _reichhaltigkeit(payload: dict) -> int:
    """Wie viele Paare aus Modul und Teilaufgabe diese Sitzung zum Vergleich beitraegt.

    Gemessen an dem, was `werte_je_teilaufgabe()` tatsaechlich liefert -- nicht an der
    Dateigroesse und nicht an der rohen Zahl der Versuche: nur ausgewaehlte Versuche mit
    verwertbaren Kennwerten zaehlen fuer die Marker ueberhaupt mit."""
    from core.interpretation import werte_je_teilaufgabe

    return sum(len(je_aufgabe) for je_aufgabe in werte_je_teilaufgabe(payload.get("modules") or {}).values())


def _reichhaltigste_je_aufnahmezeitpunkt(kandidaten: list) -> list:
    """Von mehreren Schnappschuessen DERSELBEN Sitzung bleibt nur der vollstaendigste uebrig.

    RANDNOTIZ-28: vor der dortigen Korrektur erzeugte jeder Seitenwechsel eine neue
    Sitzungs-ID, sodass eine einzige Aufnahmesitzung als mehrere ineinander geschachtelte
    Dateien auf Platte liegt -- im Bestand betrifft das jede der fuenf echten Sitzungen. Die
    Korrektur verhindert neue Fragmente, loest aber die vorhandenen nicht auf, und die
    Bestandsdateien bleiben bewusst unangetastet (Zusammenfuehren waere eine unumkehrbare
    Datenaenderung). Ohne diesen Filter koennte als "Voraufnahme" ein ARMES Fragment gewinnen
    -- welches, entschiede die Reihenfolge von os.listdir().

    Gruppenschluessel ist die EXAKTE Gleichheit des Aufnahmezeitpunkts, bewusst ohne Zeitfenster
    und ohne Toleranz: die Fragmente tragen sekundengenau denselben fruehesten `recorded_at`
    (sie stammen aus derselben Aufnahme), waehrend ein unscharfes Fenster irgendwann zwei
    echte, kurz aufeinanderfolgende Sitzungen verschmelzen wuerde -- ein schlimmerer Fehler als
    der hier behobene. Nach `subject_id` wird NICHT zusaetzlich gruppiert, weil die
    Kandidatenliste bereits auf eine einzige Proband:in gefiltert ist; das ist keine Luecke.

    Teilen sich mehrere Kandidaten einen Zeitpunkt, gewinnt die reichhaltigste Fassung, bei
    Gleichstand die groessere `session_id` -- deterministisch, damit zwei Laeufe nicht
    unterschiedliche Referenzen waehlen. Ist eine Gruppe einelementig, bleibt alles wie zuvor.
    """
    gruppen: dict = {}
    for zeitpunkt, payload in kandidaten:
        gruppen.setdefault(zeitpunkt, []).append(payload)

    ausgewaehlt = []
    for zeitpunkt, payloads in gruppen.items():
        if len(payloads) == 1:
            ausgewaehlt.append((zeitpunkt, payloads[0]))
            continue
        bester = max(
            payloads,
            key=lambda p: (_reichhaltigkeit(p), str(p.get("session_id") or "")),
        )
        ausgewaehlt.append((zeitpunkt, bester))
    return ausgewaehlt


def load_previous_session_values(subject_id: str, current_session_id: str) -> dict | None:
    """Sucht die juengste tatsaechlich FRUEHERE Sitzung derselben Proband:in und liefert deren
    Kennwerte -- nach Modul und Teilaufgabe getrennt -- als Referenz fuer die Dysarthrie-Marker
    (core/wertung.py).

    Warum die Voraufnahme und nicht ein Normbereich: an den echten SVD-Faellen hat sich gezeigt,
    dass absolute Literaturgrenzen zu unempfindlich sind, um erkrankte von gesunden Sprecher:innen
    zu trennen -- waehrend der Gradient INNERHALB derselben Aufnahmekette eindeutig ist (siehe
    core/wertung.py-Modulkopf). Der Vergleich mit einer frueheren Aufnahme derselben Person bei
    gleichem Setup ist deshalb die belastbarste verfuegbare Referenz und zugleich der erklaerte
    Kernzweck des Projekts.

    Gibt None zurueck, wenn es keine fruehere Sitzung gibt -- der Aufrufer muss das sichtbar
    machen, statt stillschweigend auf eine schwaechere Referenz auszuweichen.
    """
    from core.interpretation import werte_je_teilaufgabe

    if not subject_id:
        return None

    # RANDNOTIZ-25: ohne Vergleich gegen den Zeitpunkt der LAUFENDEN Sitzung konnte eine
    # zeitlich SPAETERE Sitzung zur "Voraufnahme" werden -- ausgeschlossen war nur die eigene
    # ID. Liegt fuer die laufende Sitzung noch nichts auf Platte (noch keine Aufnahme
    # gespeichert), ist sie definitionsgemaess die aktuellste: dann gilt "jetzt".
    aktueller_zeitpunkt = (
        _aufnahmezeitpunkt_der_sitzung(current_session_id)
        or datetime.now(timezone.utc)
    )

    kandidaten = []
    if not os.path.isdir(SESSIONS_DIR):
        return None
    for name in os.listdir(SESSIONS_DIR):
        if not name.endswith(".json"):
            continue
        pfad = os.path.join(SESSIONS_DIR, name)
        try:
            with open(pfad, encoding="utf-8") as f:
                payload = json.load(f)
        except (json.JSONDecodeError, OSError):
            continue
        if payload.get("subject_id") != subject_id:
            continue
        if payload.get("session_id") == current_session_id:
            continue
        if not payload.get("modules"):
            continue
        zeitpunkt = aufnahmezeitpunkt(payload)
        if zeitpunkt is None or zeitpunkt >= aktueller_zeitpunkt:
            # Keine Voraufnahme: entweder ohne verwertbaren Aufnahmezeitpunkt oder zeitlich
            # NICHT vor der laufenden Sitzung. Eine spaetere Sitzung als "Voraufnahme"
            # auszugeben waere im Befundbericht nicht als falsch erkennbar.
            continue
        kandidaten.append((zeitpunkt, payload))

    if not kandidaten:
        return None

    # RANDNOTIZ-28: mehrere Dateien mit demselben Aufnahmezeitpunkt sind Schnappschuesse
    # EINER Sitzung -- je Zeitpunkt bleibt nur die vollstaendigste Fassung uebrig.
    kandidaten = _reichhaltigste_je_aufnahmezeitpunkt(kandidaten)

    zeitpunkt, juengste = max(kandidaten, key=lambda eintrag: eintrag[0])

    # Nach Modul und Teilaufgabe getrennt (RANDNOTIZ-26) -- NICHT flach ueber alle Module
    # gemischt. Die Paarung Wert <-> Referenz geschieht in core/wertung.py und nur innerhalb
    # derselben Sprechaufgabe.
    werte = werte_je_teilaufgabe(juengste.get("modules", {}))

    return {
        "session_id": juengste.get("session_id"),
        # Dieselbe Groesse, nach der oben ausgewaehlt wurde -- Auswahl und Anzeige duerfen
        # nicht auseinanderfallen (RANDNOTIZ-25).
        "aufgenommen_am": zeitpunkt.date().isoformat(),
        "werte_je_aufgabe": werte,
    } if werte else None
