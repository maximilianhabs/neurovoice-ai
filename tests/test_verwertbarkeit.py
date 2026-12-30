"""Perturbationsmasse brauchen genug Phonation -- RANDNOTIZ-29.

Jitter, Shimmer und HNR messen die Schwankung von Periode zu Periode. Auf einem sehr kurzen
stimmhaften Abschnitt messen sie im Wesentlichen den Ein- und Ausschwingvorgang. Die Zahlen
hier stammen aus den echten Messwerten der fuenf gesunden Sitzungen derselben Person, an denen
der Fehler aufgefallen ist (Vokal /u/, 2026-08-16 gegen 2026-08-23): Jitter 0,212 -> 0,817 ist
Faktor 3,85, Shimmer 2,23 -> 9,15 ist Faktor 4,10 -- beides weit ueber der "hoch"-Schwelle von
3,0, bei einer klinisch voellig unveraenderten gesunden Stimme.
"""
import pytest

from core.interpretation import MIN_PHONATION_S, nicht_verwertbar_grund
from core.wertung import bewerte_box

# Die echten Werte des kurzen /u/ (Phonation 1,05 s) und seiner Referenz (2,78 s).
KURZ = {"jitter_local_pct": 0.817, "shimmer_local_pct": 9.147, "hnr_mean_db": 18.167,
        "mpt_s": 1.05}
REFERENZ_LANG = {"jitter_local_pct": 0.212, "shimmer_local_pct": 2.228, "hnr_mean_db": 28.633,
                 "mpt_s": 2.78}


def test_zu_kurze_phonation_erzeugt_keinen_marker():
    """Der Kern: aus 3,85-fachem Jitter wird KEIN Befund, wenn die Grundlage zu duenn ist."""
    erg = bewerte_box("vokalisation", KURZ, REFERENZ_LANG, modul="vokalisation",
                      teilaufgabe="vokalu")
    assert erg["auffaellig"] == 0, (
        "Eine Phonation von 1,05 s darf keinen Perturbationsmarker erzeugen -- ohne die "
        "Grenze entstuenden hier Jitter 'hoch' (3,85x) und Shimmer 'hoch' (4,10x) bei einer "
        "gesunden Stimme."
    )


def test_die_luecke_bleibt_sichtbar():
    """Nicht verwertbar heisst benannt, nicht weggelassen -- sonst liest es sich wie
    'unauffaellig' (dieselbe Regel wie bei ohne_referenz, RANDNOTIZ-26)."""
    erg = bewerte_box("vokalisation", KURZ, REFERENZ_LANG)
    keys = {nv["key"] for nv in erg["nicht_verwertbar"]}
    assert {"jitter_local_pct", "shimmer_local_pct", "hnr_mean_db"} <= keys
    for nv in erg["nicht_verwertbar"]:
        assert "1.05" in nv["grund"] and nv["wert"] is not None


def test_auch_eine_zu_kurze_REFERENZ_macht_den_vergleich_wertlos():
    """Die Richtung, aus der die falschen Marker tatsaechlich kamen: der Messwert war in
    Ordnung, die Voraufnahme stammte vom kurzen /u/."""
    erg = bewerte_box("vokalisation", REFERENZ_LANG, KURZ)
    assert erg["auffaellig"] == 0
    seiten = {nv["seite"] for nv in erg["nicht_verwertbar"]}
    assert seiten == {"referenz"}, "Als Ursache muss die Referenzseite erkennbar bleiben"


def test_ausreichende_phonation_wird_weiter_bewertet():
    """Die Grenze darf nicht alles abschalten: zwei lange Messungen werden verglichen."""
    lang = dict(REFERENZ_LANG, jitter_local_pct=0.9, mpt_s=3.2)
    erg = bewerte_box("vokalisation", lang, REFERENZ_LANG)
    assert erg["nicht_verwertbar"] == []
    assert erg["geprueft"] >= 3
    assert erg["auffaellig"] >= 1, "0,212 -> 0,9 ist Faktor 4,2 und muss weiter anschlagen"


@pytest.mark.parametrize("dauer,verwertbar", [
    (0.61, False), (1.05, False), (MIN_PHONATION_S - 0.01, False),
    (MIN_PHONATION_S, True), (2.78, True), (3.19, True),
])
def test_grenze_greift_genau_an_der_schwelle(dauer, verwertbar):
    grund = nicht_verwertbar_grund("jitter_local_pct", {"mpt_s": dauer})
    assert (grund is None) is verwertbar


def test_nur_perturbationsmasse_sind_betroffen():
    """MPT selbst, Formantmasse und f0 bleiben unberuehrt -- sie brauchen keine Periodenfolge."""
    kurz = {"mpt_s": 0.5}
    for key in ("mpt_s", "fcr", "f0_mean_hz", "net_speech_rate_wpm"):
        assert nicht_verwertbar_grund(key, kurz) is None


def test_fehlende_dauer_schliesst_nicht_aus():
    """Eine fehlende Dauer ist kein Beleg fuer eine kurze Phonation. Aeltere Versuche ohne
    mpt_s bleiben bewertbar, sonst wuerde die Regel Daten ausschliessen, die sie nie gemessen
    hat."""
    assert nicht_verwertbar_grund("jitter_local_pct", {}) is None
    assert nicht_verwertbar_grund("jitter_local_pct", {"mpt_s": None}) is None
