"""Welche Sitzungs-ID die laufende Sitzung fuehrt (RANDNOTIZ-28).

Der Fehler: die Links von `st.navigation()` zeigen auf den nackten Seitenpfad, ohne
`?session=`. `get_session_id()` fand nach jedem Seitenwechsel keinen Parameter mehr vor und
legte eine NEUE ID an -- die Aufnahmesitzung zerfiel in mehrere Dateien, und als "Voraufnahme"
fuer die Dysarthrie-Marker konnte ein Fragment derselben Sitzung gewaehlt werden.

Warum das bisher kein Test gefunden hat: `get_session_id()` las ausschliesslich
`st.query_params`, war also nur mit laufender Oberflaeche pruefbar -- die Luecke, die Etappe 7
in docs/konzept_zuverlaessigkeit.md als offenen Punkt nennt. Die Entscheidung steckt jetzt in
der reinen Funktion `bestimme_session_id()`; der Streamlit-Mantel wird mit einem Doppel
geprueft, das `query_params`/`session_state` nachbildet (streamlit selbst bleibt aus
tests/requirements.txt heraus, siehe dortiger Kommentar).
"""

import sys
import types

import pytest

import core.session_store as session_store
from core.session_store import SESSION_ID_KEY, bestimme_session_id


# --- Die reine Entscheidung ---------------------------------------------------------------

def test_parameter_vorhanden_gewinnt():
    """Harter Reload / weitergegebene URL: der Zustand ist leer, die URL traegt die Sitzung."""
    assert bestimme_session_id("abc123", None, "neu") == "abc123"


def test_kein_parameter_aber_zustand_behaelt_die_sitzung():
    """DER Fehlerfall. Nach einem Seitenwechsel fehlt der Parameter -- vorher entstand hier
    eine neue ID, obwohl dieselbe Sitzung weiterlief."""
    assert bestimme_session_id(None, "abc123", "neu") == "abc123"


def test_weder_noch_beginnt_eine_neue_sitzung():
    assert bestimme_session_id(None, None, "neu") == "neu"


def test_leerer_parameter_gilt_als_nicht_vorhanden():
    """`st.query_params.get()` liefert bei `?session=` eine leere Zeichenkette."""
    assert bestimme_session_id("", "abc123", "neu") == "abc123"


def test_abweichender_parameter_gewinnt_gegen_den_zustand():
    """URL gewechselt = Absicht. Sonst liesse sich eine andere Sitzung nicht mehr oeffnen,
    solange im selben Tab noch eine laeuft."""
    assert bestimme_session_id("andere", "abc123", "neu") == "andere"


# --- Der Streamlit-Mantel ------------------------------------------------------------------

class _StreamlitDoppel(types.ModuleType):
    """Nur das, was get_session_id()/reset_session_id() anfassen: `query_params` und
    `session_state`, beide dict-artig wie in Streamlit."""

    def __init__(self, query_params=None, session_state=None):
        super().__init__("streamlit")
        self.query_params = dict(query_params or {})
        self.session_state = dict(session_state or {})


@pytest.fixture
def st_doppel(monkeypatch):
    """Schiebt ein streamlit-Doppel in sys.modules -- get_session_id() importiert streamlit
    erst IN der Funktion (Regel aus Etappe 7), deshalb greift das."""
    def _bauen(query_params=None, session_state=None):
        doppel = _StreamlitDoppel(query_params, session_state)
        monkeypatch.setitem(sys.modules, "streamlit", doppel)
        return doppel

    return _bauen


def test_seitenwechsel_behaelt_id_und_traegt_sie_in_die_url_zurueck(st_doppel):
    """Der reproduzierte Ablauf aus dem Bugtracker, Schritt fuer Schritt:
    ?session=02922078acef oeffnen, dann Seite wechseln (Parameter weg, Zustand bleibt)."""
    st = st_doppel({"session": "02922078acef"})

    assert session_store.get_session_id() == "02922078acef"
    assert st.session_state[SESSION_ID_KEY] == "02922078acef"

    # Seitenwechsel: st.navigation() verlinkt den nackten Pfad, der Parameter faellt weg.
    del st.query_params["session"]

    assert session_store.get_session_id() == "02922078acef"
    # ... und die Adresszeile nennt die Sitzung wieder, die wirklich laeuft (Folge 1).
    assert st.query_params["session"] == "02922078acef"


def test_mehrere_seitenwechsel_erzeugen_keine_neuen_ids(st_doppel):
    """Folge 2: jeder Snapshot nach einem Seitenwechsel schrieb unter eine neue ID -- eine
    Sitzung zerfiel in mehrere Dateien (im Bestand bei NV-A4DQ in vier)."""
    st = st_doppel()

    erste = session_store.get_session_id()
    gesehen = {erste}
    for _ in range(4):
        st.query_params.pop("session", None)
        gesehen.add(session_store.get_session_id())

    assert gesehen == {erste}


def test_harter_reload_findet_die_sitzung_weiterhin(st_doppel):
    """P4 darf nicht verlorengehen: ein Reload erzeugt eine neue WebSocket-Sitzung, der
    Zustand ist leer -- gefunden wird die Sitzung dann allein ueber die URL."""
    st = st_doppel({"session": "02922078acef"}, {})
    session_store.get_session_id()

    nach_reload = st_doppel({"session": "02922078acef"}, {})
    assert session_store.get_session_id() == "02922078acef"
    assert nach_reload.session_state[SESSION_ID_KEY] == "02922078acef"


def test_reset_beginnt_wirklich_eine_neue_sitzung(st_doppel):
    """views/start.py "Neue:r Proband:in" muss BEIDE Quellen leeren -- nur die URL zu leeren
    liesse den Zustand die alte Sitzung festhalten."""
    st = st_doppel({"session": "02922078acef"})
    session_store.get_session_id()

    session_store.reset_session_id()
    assert SESSION_ID_KEY not in st.session_state
    assert "session" not in st.query_params

    neue = session_store.get_session_id()
    assert neue != "02922078acef"
    assert st.query_params["session"] == neue


def test_neue_id_wird_sofort_in_die_url_eingetragen(st_doppel):
    st = st_doppel()
    neue = session_store.get_session_id()
    assert st.query_params["session"] == neue
    assert len(neue) == 12
