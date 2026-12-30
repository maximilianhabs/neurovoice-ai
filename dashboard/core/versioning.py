"""Feature-/Algorithmus-Versionierung je Messung (Nutzer-Wunsch 2026-08-20, aus dem zweiten
externen KI-Review, siehe docs/backlog.md "Externes KI-Review 2026-08-20" -- berechtigter
Punkt: `core/session_store.py::SCHEMA_VERSION` versioniert nur das SITZUNGS-Speicherformat,
nicht die eigentliche Analyse. Ohne das laesst sich in sechs Monaten nicht mehr sicher sagen,
ob zwei "Jitter 0,72%"-Werte aus derselben Berechnungslogik stammen -- fuer longitudinale
Vergleiche (das erklaerte Kernziel des Projekts) fundamental.

FEATURE_SCHEMA_VERSION ist eine bewusst simple, manuell gepflegte Versionsnummer (kein
automatisches Ableiten aus Git-Commits -- das Docker-Image enthaelt kein .git-Verzeichnis,
siehe Dockerfile). MUSS von Hand erhoeht werden, wann immer sich eine Berechnungsformel in
core/audio.py inhaltlich aendert (nicht bei reinem Refactoring ohne Wertaenderung). Ohne
Erhoehung waere die Versionsnummer wertlos -- Disziplin bei kuenftigen Aenderungen an
core/audio.py noetig, siehe CONTRIBUTING.md."""

from __future__ import annotations

from datetime import datetime, timezone

import soundfile as sf

# Historie (bei jeder inhaltlichen Aenderung an core/audio.py-Berechnungen erhoehen):
# 1.0.0 (2026-08-20): Erstversion, deckt den Stand aller bis dahin vorhandenen Features ab
#                      (Jitter/Shimmer/HNR/CPPS/Formanten/DDK/Sprechrate/WER-CER/Alpha Ratio/
#                      Hammarberg-Index/Geschlechtsschaetzung/...).
# 1.1.0 (2026-08-21): Pausenmasse kommen aus dem Signal statt aus WhisperX-Wortzeitstempeln
#                      (core/audio.py::pausen_aus_signal(), RANDNOTIZ-17). Betrifft
#                      pause_count, micro-/macro_pause_count, mean-/max_pause_duration_s,
#                      total_pause_time_s und fluency_score. Fuer DIESELBE Audiodatei ergeben
#                      sich damit andere Werte als unter 1.0.0 -- Aufnahmen aus beiden
#                      Versionen duerfen bei diesen Kennwerten nicht direkt verglichen werden.
#                      Alle uebrigen Kennwerte sind unveraendert.
# 1.2.0 (2026-08-22): SNR-Schaetzung wird nur noch berechnet, wenn die Aufnahme einen
#                      ausreichend leisen Abschnitt als Rauschreferenz enthaelt
#                      (RANDNOTIZ-15). Betrifft `snr_estimate_db`: fuer gehaltene Vokale
#                      steht dort jetzt None statt eines strukturell zu niedrigen Werts.
#                      Alle uebrigen Kennwerte unveraendert; Aufnahmen mit ausreichender
#                      Referenz bekommen denselben Wert wie unter 1.1.0.
# 1.3.0 (2026-08-24): CPPS wird ohne die Sprechpausen berechnet (RANDNOTIZ-21). Stille
#                      enthaelt keine Periodizitaet und zog den Mittelwert nach unten -- umso
#                      staerker, je mehr Pausen die Aufgabe hat. Betrifft `cpps_db`: bei
#                      gehaltenen Vokalen praktisch unveraendert (+0,1 dB), bei Fliessprache
#                      +0,6 bis +2,6 dB. Ausserdem gilt der Normbereich jetzt NUR beim
#                      gehaltenen Vokal; bei Fliessprache wird keiner mehr behauptet.
# 1.4.0 (2026-12-29): Die DDK-Rate wird ueber das tatsaechliche Sprechintervall berechnet
#                      (erster bis letzter erkannter Zyklus) statt ueber die gesamte
#                      Dateidauer (RANDNOTIZ-27). Betrifft `ddk_rate_hz`: jede Sekunde Stille
#                      vor oder nach dem Sprechen senkte den Wert vorher sichtbar -- an 30
#                      gleichmaessigen Silben mit echten 6 Silben/s von 5,47 Hz (ohne
#                      Randstille) bis 3,12 Hz (je 2 s Rand). Neu liegt der Wert in allen
#                      diesen Faellen bei 6,0 Hz. Fuer DIESELBE Audiodatei ergeben sich damit
#                      andere Werte als unter 1.3.0, in aller Regel hoehere; DDK-Raten aus
#                      beiden Versionen duerfen nicht direkt verglichen werden. Neu ausgewiesen
#                      wird ausserdem `cycle_span_s` (die Zeitbasis der Rate). Alle uebrigen
#                      Kennwerte sind unveraendert, auch `n_cycles` und `cycle_interval_cv`.
FEATURE_SCHEMA_VERSION = "1.4.0"


def build_analysis_metadata(recording_path: str | None) -> dict:
    """Baut die Provenienz-Metadaten fuer EINEN Take -- wird zentral in
    core/module_state.py::add_take() aufgerufen, damit jede Aufnahme aus jedem der 4 Module
    automatisch dieselben Metadaten bekommt, ohne die einzelnen Modul-Seiten anfassen zu
    muessen.

    `analysis_timestamp` ist bewusst NICHT dasselbe wie `recorded_at` (Zeitpunkt der Aufnahme
    selbst, siehe add_take()) -- falls Aufnahmen spaeter re-analysiert werden (z.B. nach einem
    Bugfix), koennen beide Zeitpunkte auseinanderfallen.

    `audio_sampling_rate_hz` direkt aus der Datei gelesen statt angenommen -- wichtig, weil
    unsere eigenen Aufnahmen 48kHz nutzen, aber z.B. importierte externe Referenzdateien (SVD:
    50kHz, TORGO: 16kHz, siehe docs/externe_testdaten.md) davon abweichen koennen und das
    Ergebnisse beeinflussen kann."""
    metadata = {
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "analysis_timestamp": datetime.now(timezone.utc).isoformat(),
        "audio_sampling_rate_hz": None,
    }
    if recording_path:
        try:
            metadata["audio_sampling_rate_hz"] = sf.info(recording_path).samplerate
        except Exception:
            pass  # Datei (noch) nicht lesbar -- Metadaten bleiben unvollstaendig, kein Absturz
    return metadata


def take_provenance_caption(take: dict) -> str:
    """Einzeilige Herkunftsangabe fuer die Take-Verwaltung in den 4 Modul-Seiten. Takes aus
    Sitzungen vor Einfuehrung der Versionierung haben kein `analysis_metadata` -- dann nur der
    Dateiname, statt eine Version vorzutaeuschen, die nicht bekannt ist."""
    parts = [take.get("filename", "–")]
    meta = take.get("analysis_metadata") or {}
    if meta.get("feature_schema_version"):
        parts.append(f"Analyse v{meta['feature_schema_version']}")
    if meta.get("audio_sampling_rate_hz"):
        parts.append(f"{meta['audio_sampling_rate_hz']} Hz")
    return " · ".join(parts)
