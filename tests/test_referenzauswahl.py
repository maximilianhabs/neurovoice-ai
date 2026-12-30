"""Auswahl der Voraufnahme und Paarung der Referenzwerte (RANDNOTIZ-25, RANDNOTIZ-26).

Beide Fehler sassen in core/session_store.py::load_previous_session_values() und verfaelschten
unmittelbar den PDF-Befund -- erkennbar war das im Bericht nicht. Dass die Testsuite sie nicht
gefunden hat, lag an einer Luecke in ihrem Zuschnitt: geprueft wurden Signalverarbeitung
(tests/test_bekannte_schwaechen.py), die Parameter-Registry und die Einstufungslogik der Marker
(tests/test_wertung.py) -- aber nie, WELCHE Sitzung und WELCHE Werte ueberhaupt in diese
Einstufung hineingereicht werden. Genau diese Luecke schliesst diese Datei: sie arbeitet auf
echten Sitzungsdateien im Format von save_session_snapshot().
"""

import json
import os
from datetime import datetime, timedelta, timezone

import pytest

import core.session_store as session_store
from core.wertung import dysarthrie_marker


@pytest.fixture
def sitzungen(tmp_path, monkeypatch):
    """Legt einen leeren SESSIONS_DIR an und liefert eine Schreibfunktion dafuer.

    Geschrieben wird exakt das Format, das save_session_snapshot() erzeugt -- waere es ein
    vereinfachtes Eigenformat, pruefte der Test seine eigene Annahme statt des Codes."""
    verzeichnis = tmp_path / "_sessions"
    verzeichnis.mkdir()
    monkeypatch.setattr(session_store, "SESSIONS_DIR", str(verzeichnis))

    def schreibe(session_id, *, subject_id, created_at, updated_at, modules):
        payload = {
            "schema_version": session_store.SCHEMA_VERSION,
            "session_id": session_id,
            "subject_id": subject_id,
            "subject_age_at_session": 60,
            "recording_setup": {},
            "created_at": created_at,
            "updated_at": updated_at,
            "modules": modules,
        }
        with open(os.path.join(str(verzeichnis), f"{session_id}.json"), "w",
                  encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False)
        return payload

    return schreibe


def _take(recorded_at, **kennwerte):
    """Ein Versuch im Format der gespeicherten Sitzungen (Kennwerte in einer Gruppe,
    flatten_take() faltet sie flach)."""
    return {
        "take_id": recorded_at,
        "take_number": 1,
        "selected": True,
        "recorded_at": recorded_at,
        "recording_path": "/nicht/vorhanden.wav",
        "speech_metrics": kennwerte,
    }


def _vokal_take(recorded_at, **kennwerte):
    return {
        "take_id": recorded_at,
        "take_number": 1,
        "selected": True,
        "recorded_at": recorded_at,
        "recording_path": "/nicht/vorhanden.wav",
        "phonation": kennwerte,
    }


# ══ RANDNOTIZ-25 — eine SPAETERE Sitzung durfte "Voraufnahme" werden ═════════════════════

def test_spaeter_aufgenommene_sitzung_wird_nicht_zur_voraufnahme(sitzungen):
    """Der gemeldete Fall, der ohne die Korrektur fehlschlaegt.

    Die laufende Sitzung ist vom Juni. Es gibt eine Voraufnahme vom Mai und eine Sitzung vom
    Juli -- letztere liegt NACH der laufenden und ist damit ueberhaupt kein Kandidat. Vorher
    wurde nach `updated_at` ausgewaehlt und nur die eigene session_id ausgeschlossen; damit
    gewann die Juli-Sitzung, und ausgegeben wurde sie als "Voraufnahme vom 01.07.". Im
    Befundbericht war das nicht als falsch erkennbar."""
    sitzungen("alt", subject_id="NV-TEST",
              created_at="2026-05-01T09:00:00+00:00",
              updated_at="2026-05-01T09:00:00+00:00",
              modules={"vorlesen": {"Standardtext": [
                  _take("2026-05-01T09:00:00+00:00", net_speech_rate_wpm=150.0)]}})
    sitzungen("spaeter", subject_id="NV-TEST",
              created_at="2026-07-01T09:00:00+00:00",
              updated_at="2026-07-01T09:00:00+00:00",
              modules={"vorlesen": {"Standardtext": [
                  _take("2026-07-01T09:00:00+00:00", net_speech_rate_wpm=90.0)]}})
    sitzungen("laufend", subject_id="NV-TEST",
              created_at="2026-06-01T09:00:00+00:00",
              updated_at="2026-06-01T09:00:00+00:00",
              modules={"vorlesen": {"Standardtext": [
                  _take("2026-06-01T09:00:00+00:00", net_speech_rate_wpm=140.0)]}})

    referenz = session_store.load_previous_session_values("NV-TEST", "laufend")

    assert referenz is not None
    assert referenz["session_id"] == "alt", "eine spaetere Sitzung wurde als Voraufnahme gewaehlt"
    assert referenz["aufgenommen_am"] == "2026-05-01"


def test_auswahl_und_anzeige_beruhen_auf_demselben_zeitstempel(sitzungen):
    """Zweiter Fehler am selben Ort: ausgewaehlt wurde nach `updated_at`, angezeigt
    `created_at`. Hier liegen beide Sitzungen VOR der laufenden, die aeltere hat aber das
    juengere `updated_at` -- wer nach `updated_at` auswaehlt, nimmt die aeltere und zeigt
    dennoch deren altes Datum an."""
    sitzungen("maerz", subject_id="NV-TEST",
              created_at="2026-03-01T09:00:00+00:00",
              updated_at="2026-05-20T09:00:00+00:00",
              modules={"vorlesen": {"Standardtext": [
                  _take("2026-03-01T09:00:00+00:00", net_speech_rate_wpm=150.0)]}})
    sitzungen("april", subject_id="NV-TEST",
              created_at="2026-04-01T09:00:00+00:00",
              updated_at="2026-04-01T09:00:00+00:00",
              modules={"vorlesen": {"Standardtext": [
                  _take("2026-04-01T09:00:00+00:00", net_speech_rate_wpm=120.0)]}})
    sitzungen("laufend", subject_id="NV-TEST",
              created_at="2026-06-01T09:00:00+00:00",
              updated_at="2026-06-01T09:00:00+00:00",
              modules={"vorlesen": {"Standardtext": [
                  _take("2026-06-01T09:00:00+00:00", net_speech_rate_wpm=100.0)]}})

    referenz = session_store.load_previous_session_values("NV-TEST", "laufend")

    assert referenz["session_id"] == "april", "nicht die juengste Voraufnahme gewaehlt"
    assert referenz["aufgenommen_am"] == "2026-04-01"
    # Die angezeigte Groesse muss die sein, nach der ausgewaehlt wurde.
    assert referenz["werte_je_aufgabe"]["vorlesen"]["Standardtext"][
        "net_speech_rate_wpm"] == 120.0


def test_aufnahmezeitpunkt_kommt_aus_recorded_at_nicht_aus_updated_at(sitzungen):
    """Der Aufnahmezeitpunkt ist der frueheste `recorded_at` der Versuche. `created_at`
    (erstes Speichern) ist nur der Ersatzwert fuer Sitzungen ohne `recorded_at`."""
    payload = sitzungen("s", subject_id="NV-TEST",
                        created_at="2026-04-02T09:00:00+00:00",
                        updated_at="2026-11-11T09:00:00+00:00",
                        modules={"vorlesen": {"Standardtext": [
                            _take("2026-04-01T08:00:00+00:00", net_speech_rate_wpm=150.0),
                            _take("2026-04-01T08:05:00+00:00", net_speech_rate_wpm=151.0)]}})
    assert session_store.aufnahmezeitpunkt(payload) == datetime(
        2026, 4, 1, 8, 0, tzinfo=timezone.utc)

    ohne_takes = sitzungen("leer", subject_id="NV-TEST",
                           created_at="2026-04-02T09:00:00+00:00",
                           updated_at="2026-11-11T09:00:00+00:00", modules={})
    assert session_store.aufnahmezeitpunkt(ohne_takes) == datetime(
        2026, 4, 2, 9, 0, tzinfo=timezone.utc)


def test_ohne_datei_der_laufenden_sitzung_gelten_alle_gespeicherten_als_frueher(sitzungen):
    """Hat die laufende Sitzung noch nichts auf Platte, ist sie definitionsgemaess die
    aktuellste -- dann darf die Referenzsuche nicht leer ausgehen."""
    sitzungen("alt", subject_id="NV-TEST",
              created_at="2026-05-01T09:00:00+00:00",
              updated_at="2026-05-01T09:00:00+00:00",
              modules={"vorlesen": {"Standardtext": [
                  _take("2026-05-01T09:00:00+00:00", net_speech_rate_wpm=150.0)]}})

    referenz = session_store.load_previous_session_values("NV-TEST", "nochnichtgespeichert")
    assert referenz is not None and referenz["session_id"] == "alt"


def test_sitzung_von_jetzt_wird_nicht_als_eigene_voraufnahme_genommen(sitzungen):
    """Gegenprobe zur vorigen: eine fremde Sitzung mit Zeitstempel in der Zukunft darf auch
    dann nicht gewaehlt werden, wenn die laufende noch keine Datei hat."""
    gleich_jetzt = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    sitzungen("zukunft", subject_id="NV-TEST",
              created_at=gleich_jetzt, updated_at=gleich_jetzt,
              modules={"vorlesen": {"Standardtext": [
                  _take(gleich_jetzt, net_speech_rate_wpm=150.0)]}})

    assert session_store.load_previous_session_values("NV-TEST", "nochnichtgespeichert") is None


# ══ RANDNOTIZ-26 — die Referenzwerte vermischten Sprechaufgaben ══════════════════════════

def _sitzung_mit_vorlesen_und_spontan(reihenfolge, vorlesen_wpm, spontan_wpm, zeit):
    """Dieselben Messdaten, nur in unterschiedlicher Einfuegereihenfolge im Dictionary --
    also genau das, was sich aus der Reihenfolge ergibt, in der der Nutzer aufgenommen hat."""
    module = {
        "vorlesen": {"Standardtext": [_take(zeit, net_speech_rate_wpm=vorlesen_wpm)]},
        "spontansprache": {"Freies Erzählen": [_take(zeit, net_speech_rate_wpm=spontan_wpm)]},
    }
    return {name: module[name] for name in reihenfolge}


_VORLESEN_ZUERST = ("vorlesen", "spontansprache")
_SPONTAN_ZUERST = ("spontansprache", "vorlesen")


@pytest.mark.parametrize("reihenfolge_referenz,reihenfolge_laufend", [
    (_VORLESEN_ZUERST, _VORLESEN_ZUERST),
    (_VORLESEN_ZUERST, _SPONTAN_ZUERST),
    (_SPONTAN_ZUERST, _VORLESEN_ZUERST),
    (_SPONTAN_ZUERST, _SPONTAN_ZUERST),
])
def test_befund_haengt_nicht_an_der_aufnahmereihenfolge(
        sitzungen, reihenfolge_referenz, reihenfolge_laufend):
    """Der vom externen Review belegte Fall: aus IDENTISCHEN Messdaten liessen sich zwei
    gegensaetzliche PDF-Befunde erzeugen, je nachdem, in welcher Reihenfolge die Module
    aufgenommen wurden.

    Ursache war `werte.setdefault(k, v)` ueber alle Module hinweg -- je Kennwert gewann der
    zuerst gefundene Wert, und welcher das war, entschied allein die Einfuegereihenfolge des
    Dictionaries. Vorlesen und Spontansprache liefern beide eine Sprechrate, und freies
    Erzaehlen ist von Natur aus langsamer als Vorlesen: die Differenz zwischen beiden Aufgaben
    ist groesser als die zwischen den beiden Sitzungen. Nahm die Voraufnahme ihren Wert aus dem
    Vorlesen (160 WPM) und die laufende Sitzung ihren aus der Spontansprache (94 WPM), standen
    am Ursprungscode 2 von 2 Markern auffaellig -- bei jeder anderen Kombination 0 von 2, aus
    denselben Messdaten.

    Deshalb variiert hier die Reihenfolge je Sitzung UNABHAENGIG: eine Person nimmt im Mai
    Vorlesen zuerst auf und im Juni die Spontansprache, das ist der Normalfall und keine
    Konstruktion. Richtig ist, Vorlesen mit Vorlesen und Spontansprache mit Spontansprache zu
    vergleichen -- dann faellt in allen vier Kombinationen derselbe Befund: beide Aufgaben
    unveraendert, also kein Marker."""
    sitzungen("alt", subject_id="NV-TEST",
              created_at="2026-05-01T09:00:00+00:00",
              updated_at="2026-05-01T09:00:00+00:00",
              modules=_sitzung_mit_vorlesen_und_spontan(
                  reihenfolge_referenz, vorlesen_wpm=160.0, spontan_wpm=95.0,
                  zeit="2026-05-01T09:00:00+00:00"))
    laufende_module = _sitzung_mit_vorlesen_und_spontan(
        reihenfolge_laufend, vorlesen_wpm=158.0, spontan_wpm=94.0,
        zeit="2026-06-01T09:00:00+00:00")
    sitzungen("laufend", subject_id="NV-TEST",
              created_at="2026-06-01T09:00:00+00:00",
              updated_at="2026-06-01T09:00:00+00:00", modules=laufende_module)

    referenz = session_store.load_previous_session_values("NV-TEST", "laufend")
    aktuell = laufende_module
    from core.interpretation import werte_je_teilaufgabe

    ergebnis = dysarthrie_marker(werte_je_teilaufgabe(aktuell),
                                 referenz["werte_je_aufgabe"])

    assert ergebnis["marker_auffaellig"] == 0, (
        "Reihenfolge der Module hat den Befund veraendert: "
        f"{[(m['label'], m.get('modul'), m['stufe']) for b in ergebnis['boxen'] for m in b['marker']]}"
    )
    # Beide Aufgaben muessen auch wirklich geprueft worden sein -- waere eine stillschweigend
    # weggefallen, waere "0 auffaellig" wertlos.
    geprueft = {(m["modul"], m["key"]) for b in ergebnis["boxen"] for m in b["marker"]}
    assert ("vorlesen", "net_speech_rate_wpm") in geprueft
    assert ("spontansprache", "net_speech_rate_wpm") in geprueft


def test_referenz_einer_anderen_aufgabe_wird_nicht_ersatzweise_verwendet(sitzungen):
    """Fehlt in der Voraufnahme der Wert DERSELBEN Aufgabe, darf nicht auf eine andere Aufgabe
    ausgewichen werden -- und die Luecke muss sichtbar bleiben, statt wie "unauffaellig"
    auszusehen.

    Hier hat die Voraufnahme nur Vorlesen, die laufende Sitzung nur Spontansprache. Vorher
    wurde die Sprechrate aus dem Vorlesen (160 WPM) gegen die Spontansprache (94 WPM) gehalten
    und als Marker "hoch" gemeldet -- eine Auffaelligkeit, die es nicht gab."""
    sitzungen("alt", subject_id="NV-TEST",
              created_at="2026-05-01T09:00:00+00:00",
              updated_at="2026-05-01T09:00:00+00:00",
              modules={"vorlesen": {"Standardtext": [
                  _take("2026-05-01T09:00:00+00:00", net_speech_rate_wpm=160.0)]}})
    sitzungen("laufend", subject_id="NV-TEST",
              created_at="2026-06-01T09:00:00+00:00",
              updated_at="2026-06-01T09:00:00+00:00",
              modules={"spontansprache": {"Freies Erzählen": [
                  _take("2026-06-01T09:00:00+00:00", net_speech_rate_wpm=94.0)]}})

    referenz = session_store.load_previous_session_values("NV-TEST", "laufend")
    from core.interpretation import werte_je_teilaufgabe

    aktuell = werte_je_teilaufgabe({"spontansprache": {"Freies Erzählen": [
        _take("2026-06-01T09:00:00+00:00", net_speech_rate_wpm=94.0)]}})
    ergebnis = dysarthrie_marker(aktuell, referenz["werte_je_aufgabe"])

    assert ergebnis["marker_auffaellig"] == 0
    assert ergebnis["marker_gesamt"] == 0
    assert ergebnis["marker_ohne_referenz"] == 1, "fehlende Referenz bleibt nicht sichtbar"
    luecke = [o for b in ergebnis["boxen"] for o in b["ohne_referenz"]]
    assert luecke[0]["key"] == "net_speech_rate_wpm"
    assert luecke[0]["modul"] == "spontansprache"


def test_phonationswerte_werden_nicht_aus_der_fliessprache_bezogen(sitzungen):
    """Dieselbe Vermischung ueber die Aufgabentypen hinweg: Jitter wird in jedem Modul
    berechnet, gilt aber nur am gehaltenen Vokal. Die Vokalisations-Marker duerfen deshalb nur
    Vokalisations-Takes gegeneinander halten."""
    sitzungen("alt", subject_id="NV-TEST",
              created_at="2026-05-01T09:00:00+00:00",
              updated_at="2026-05-01T09:00:00+00:00",
              modules={
                  "vorlesen": {"Standardtext": [
                      _vokal_take("2026-05-01T09:00:00+00:00", jitter_local_pct=0.20)]},
                  "vokalisation": {"/a/": [
                      _vokal_take("2026-05-01T09:01:00+00:00", jitter_local_pct=0.60)]},
              })
    sitzungen("laufend", subject_id="NV-TEST",
              created_at="2026-06-01T09:00:00+00:00",
              updated_at="2026-06-01T09:00:00+00:00", modules={})

    referenz = session_store.load_previous_session_values("NV-TEST", "laufend")
    from core.interpretation import werte_je_teilaufgabe

    aktuell = werte_je_teilaufgabe({"vokalisation": {"/a/": [
        _vokal_take("2026-06-01T09:00:00+00:00", jitter_local_pct=0.62)]}})
    ergebnis = dysarthrie_marker(aktuell, referenz["werte_je_aufgabe"])

    # Gegen 0,60 (Vokalisation) unauffaellig; gegen 0,20 (Vorlesen) waere es "hoch" gewesen.
    assert ergebnis["marker_auffaellig"] == 0
    jitter = [m for b in ergebnis["boxen"] for m in b["marker"]
              if m["key"] == "jitter_local_pct"]
    assert len(jitter) == 1
    assert jitter[0]["referenz"] == pytest.approx(0.60)


# ══ RANDNOTIZ-28 — Fragmente DERSELBEN Sitzung als "Voraufnahme" ═════════════════════════

def _fragmente_schreiben(sitzungen, zeitpunkt="2026-05-01T09:00:00+00:00"):
    """Eine Referenzsitzung in zwei Fassungen, wie sie vor der RANDNOTIZ-28-Korrektur auf
    Platte landete: identischer Aufnahmezeitpunkt, die zweite enthaelt die erste.

    `arm` kennt nur die Vokalisation, `reich` zusaetzlich das Vorlesen -- genau das
    Schachtelungsmuster, das die Vermessung des Bestands in allen fuenf echten Sitzungen
    gefunden hat."""
    vokal = {"vokalisation": {"/a/": [_vokal_take(zeitpunkt, jitter_local_percent=0.4)]}}
    sitzungen("arm", subject_id="NV-TEST",
              created_at=zeitpunkt, updated_at=zeitpunkt, modules=vokal)
    sitzungen("reich", subject_id="NV-TEST",
              created_at=zeitpunkt, updated_at="2026-05-01T09:05:00+00:00",
              modules={**vokal, "vorlesen": {"Standardtext": [
                  _take(zeitpunkt, net_speech_rate_wpm=150.0)]}})
    sitzungen("laufend", subject_id="NV-TEST",
              created_at="2026-06-01T09:00:00+00:00",
              updated_at="2026-06-01T09:00:00+00:00",
              modules={"vorlesen": {"Standardtext": [
                  _take("2026-06-01T09:00:00+00:00", net_speech_rate_wpm=140.0)]}})


def _listdir_reihenfolge(monkeypatch, *namen):
    """Erzwingt eine Lesereihenfolge im Sitzungsverzeichnis.

    Ohne das haengt das Ergebnis an der Reihenfolge von os.listdir() -- die ist je Dateisystem
    verschieden, und ein Test, der nur eine Reihenfolge durchspielt, sieht genau die
    Reihenfolgeabhaengigkeit nicht, um die es hier geht (Lehre aus Etappe 7)."""
    monkeypatch.setattr(session_store.os, "listdir", lambda pfad: [f"{n}.json" for n in namen])


def test_ohne_filter_gewinnt_das_aermere_fragment(sitzungen, monkeypatch):
    """Der Nachweis, dass der Filter wirklich gebraucht wird -- nicht angenommen, sondern
    gezeigt: mit ausgeschaltetem Filter und `arm` zuerst gelesen wird `arm` die Referenz.

    `max()` liefert bei Gleichstand das ERSTE groesste Element, und gleich sind hier beide:
    Fragmente derselben Sitzung tragen denselben Aufnahmezeitpunkt. Damit entschied die
    Reihenfolge im Verzeichnis, welche Fassung zur Voraufnahme wurde."""
    _fragmente_schreiben(sitzungen)
    _listdir_reihenfolge(monkeypatch, "arm", "reich", "laufend")
    monkeypatch.setattr(session_store, "_reichhaltigste_je_aufnahmezeitpunkt", lambda k: k)

    referenz = session_store.load_previous_session_values("NV-TEST", "laufend")

    assert referenz is not None
    assert referenz["session_id"] == "arm"
    assert "vorlesen" not in referenz["werte_je_aufgabe"], (
        "ohne Filter fehlt der Voraufnahme ein Modul, das sie in Wahrheit hat"
    )


@pytest.mark.parametrize("reihenfolge", [
    ("arm", "reich", "laufend"),
    ("reich", "arm", "laufend"),
])
def test_filter_waehlt_die_vollstaendigste_fassung(sitzungen, monkeypatch, reihenfolge):
    """Mit dem Filter gewinnt in BEIDEN Lesereihenfolgen dieselbe, vollstaendigste Fassung --
    die Auswahl haengt nicht mehr am Dateisystem."""
    _fragmente_schreiben(sitzungen)
    _listdir_reihenfolge(monkeypatch, *reihenfolge)

    referenz = session_store.load_previous_session_values("NV-TEST", "laufend")

    assert referenz is not None
    assert referenz["session_id"] == "reich"
    assert set(referenz["werte_je_aufgabe"]) == {"vokalisation", "vorlesen"}


@pytest.mark.parametrize("reihenfolge", [
    ("aaa", "bbb", "laufend"),
    ("bbb", "aaa", "laufend"),
])
def test_gleichstand_wird_deterministisch_entschieden(sitzungen, monkeypatch, reihenfolge):
    """Gleich reichhaltige Fassungen desselben Zeitpunkts: zwei Laeufe muessen dieselbe
    Referenz liefern, sonst schwankt der Befund ohne Zutun der Daten."""
    zeitpunkt = "2026-05-01T09:00:00+00:00"
    for name, wert in (("aaa", 150.0), ("bbb", 120.0)):
        sitzungen(name, subject_id="NV-TEST", created_at=zeitpunkt, updated_at=zeitpunkt,
                  modules={"vorlesen": {"Standardtext": [_take(zeitpunkt, net_speech_rate_wpm=wert)]}})
    sitzungen("laufend", subject_id="NV-TEST",
              created_at="2026-06-01T09:00:00+00:00", updated_at="2026-06-01T09:00:00+00:00",
              modules={"vorlesen": {"Standardtext": [
                  _take("2026-06-01T09:00:00+00:00", net_speech_rate_wpm=140.0)]}})
    _listdir_reihenfolge(monkeypatch, *reihenfolge)

    referenz = session_store.load_previous_session_values("NV-TEST", "laufend")

    assert referenz is not None
    assert referenz["session_id"] == "bbb"  # groessere session_id bei Gleichstand


def test_echte_frueher_liegende_sitzung_bleibt_unberuehrt(sitzungen):
    """Der Normalfall darf sich nicht aendern: zwei Sitzungen mit VERSCHIEDENEN
    Aufnahmezeitpunkten sind zwei Gruppen -- es gewinnt weiterhin die juengste fruehere,
    auch wenn sie die aermere von beiden ist."""
    sitzungen("maerz", subject_id="NV-TEST",
              created_at="2026-03-01T09:00:00+00:00", updated_at="2026-03-01T09:00:00+00:00",
              modules={"vokalisation": {"/a/": [_vokal_take("2026-03-01T09:00:00+00:00",
                                                            jitter_local_percent=0.4)]},
                       "vorlesen": {"Standardtext": [
                           _take("2026-03-01T09:00:00+00:00", net_speech_rate_wpm=150.0)]}})
    sitzungen("mai", subject_id="NV-TEST",
              created_at="2026-05-01T09:00:00+00:00", updated_at="2026-05-01T09:00:00+00:00",
              modules={"vorlesen": {"Standardtext": [
                  _take("2026-05-01T09:00:00+00:00", net_speech_rate_wpm=145.0)]}})
    sitzungen("laufend", subject_id="NV-TEST",
              created_at="2026-06-01T09:00:00+00:00", updated_at="2026-06-01T09:00:00+00:00",
              modules={"vorlesen": {"Standardtext": [
                  _take("2026-06-01T09:00:00+00:00", net_speech_rate_wpm=140.0)]}})

    referenz = session_store.load_previous_session_values("NV-TEST", "laufend")

    assert referenz is not None
    assert referenz["session_id"] == "mai"
