"""Modul 2 von 4: Vorlesen — Standardtext, siehe docs/backlog.md "Konzept: Modul-basierte,
gefuehrte Analyse", P3. Baut auf dem Vokalisation-Muster (views/vokalisation.py) auf, inkl.
Take-Management (core/module_state.py).

Reihenfolge einfach->schwer: nach Vokalisation, da Vorlesen zwar Artikulationskoordination
braucht, aber (anders als Spontansprache) keine eigene Sprachformulierung -- nur Reproduktion
eines vorgegebenen Textes.

Zwei Kennwert-Ebenen: (1) rein akustisch, sofort nach der Aufnahme verfuegbar (Artikulation,
Formant-Dynamik, Prosodie, CPP, MFCC); (2) transkript-basiert (Sprechrate, Pausen,
Lexikalische Diversitaet + der transkribierte Text selbst), braucht einen expliziten
Transkriptions-Schritt (WhisperX, dauert spuerbar auf diesem Server -- siehe
docs/bugtracker.md zur bekannten Blockier-Problematik waehrend der Transkription).
"""

import os
import random

import pandas as pd
import parselmouth
import streamlit as st

from core.audio import (
    articulation_features,
    cpp_features,
    formant_dynamics_features,
    intonation_contour_features,
    prosody_features,
    recording_quality_features,
    save_uploaded_wav,
    spectral_tilt_features,
)
from core.interpretation import AUFGABE_FLIESSSPRACHE, build_glossary_entries, build_rows, build_tiles, flatten_take
from core.module_state import add_take, delete_take, get_takes, select_take
from core.plots import (
    articulation_pause_bar_figure,
    intensity_figure,
    pause_timeline_figure,
    radar_figure,
    spectrogram_figure,
    waveform_figure,
    word_duration_histogram_figure,
)
from core.reference_ranges import speech_rate_zones
from core.shared import (
    SPECTROGRAM_LEGEND_CAPTION,
    instruction_text_scale_control,
    kpi_tile,
    quality_tiles,
    recording_duration_feedback_style,
    recording_start_blip,
    render_glossary,
    render_interpretation_table,
    render_transcription_job,
)
from core.subject_store import require_subject_or_stop
from core.versioning import take_provenance_caption

require_subject_or_stop()
recording_start_blip()

DERIVED_DIR = os.environ.get("NEUROVOICE_DERIVED_DIR", "/derived")
MODULE = "vorlesen"
SUBTASK = "lesetext"

# Mehrere Lesetext-Varianten (Nutzer-Feedback 2026-08-15, Bucket B): vermeidet, dass bei
# wiederholten Sitzungen (Verlaufskontrolle, seit P10 moeglich) immer derselbe Satz vorgelesen
# wird. WICHTIG: nur "Nordwind und Sonne" ist ein etablierter IPA-Referenztext (docs/
# lesetext_nordwind_sonne.md) -- die beiden anderen sind bewusst NUR praktische, vergleichbar
# lange/neutrale Alternativtexte (je 27 Woerter, Hauptsatz+Nebensatz-Struktur wie das Original),
# KEINE gleichwertig validierten phonetischen Referenztexte. Bei Bedarf spaeter gegen echte
# etablierte deutsche Alternativtexte austauschen, siehe docs/backlog.md P... (offene Recherche).
LESETEXTE = {
    "nordwind": (
        "Einst stritten sich Nordwind und Sonne, wer von ihnen beiden wohl der Stärkere "
        "wäre, als ein Wanderer, der in einen warmen Mantel gehüllt war, des Weges daherkam."
    ),
    "bauer": (
        "Ein Bauer ging jeden Morgen früh hinaus aufs Feld, um nach seinen Tieren zu sehen, "
        "bevor die Sonne über den Hügeln aufging und der Tag richtig begann."
    ),
    "wald": (
        "Am Ende des Sommers zog eine Familie mit ihrem alten Hund durch den Wald, um Pilze "
        "zu sammeln, während der Wind leise durch die hohen Bäume strich."
    ),
}
LESETEXT_LABELS = {
    "nordwind": "Nordwind und Sonne (Standard-IPA-Referenztext)",
    "bauer": "Der Bauer und die Tiere",
    "wald": "Der Waldspaziergang",
}

if "lesetext_choice" not in st.session_state:
    st.session_state["lesetext_choice"] = random.choice(list(LESETEXTE.keys()))
CONFIDENCE_WARN_THRESHOLD = 0.75


def _fmt(value, decimals=1):
    """Sicheres Formatieren -- siehe views/vokalisation.py fuer den Bugfix-Kontext (ein echter
    Test deckte auf, dass mehrere zusammengehoerige Werte UNABHAENGIG voneinander None sein
    koennen)."""
    return f"{value:.{decimals}f}" if value is not None else "–"


st.markdown(
    """
    <div class="dw-eyebrow">Modul 2 von 4 · Guide</div>
    <div class="dw-hero-title">Vorlesen</div>
    <div class="dw-subtitle">Standardtext — Artikulationskoordination ohne eigene Sprachformulierung</div>
    """,
    unsafe_allow_html=True,
)

chosen_key = st.session_state["lesetext_choice"]
instr_col, scale_col = st.columns([4, 1])
with instr_col:
    st.markdown(
        f'<div class="dw-card-subtle">'
        f'<span class="dw-instruction-meta">Lies den folgenden Satz laut und in normalem Tempo vor:</span>'
        f'<span class="dw-instruction-target">„{LESETEXTE[chosen_key]}“</span>'
        f'</div>',
        unsafe_allow_html=True,
    )
with scale_col:
    instruction_text_scale_control(key="lesetext")

with st.expander("Anderen Text wählen"):
    new_key = st.selectbox(
        "Lesetext", list(LESETEXTE.keys()), format_func=lambda k: LESETEXT_LABELS[k],
        index=list(LESETEXTE.keys()).index(chosen_key),
    )
    if new_key != chosen_key:
        st.session_state["lesetext_choice"] = new_key
        st.rerun()
    st.caption(
        "„Nordwind und Sonne“ ist ein etablierter IPA-Referenztext. Die anderen beiden sind "
        "praktische, vergleichbar lange Alternativtexte (kein gleichwertig validierter "
        "phonetischer Standard) — für Verlaufskontrollen gedacht, damit nicht immer derselbe "
        "Satz vorgelesen wird."
    )
st.write("")

takes = get_takes(MODULE, SUBTASK)

add_label = "Weiteren Versuch aufnehmen" if takes else "Aufnahme starten"
source_mode = st.radio("Quelle", ["Mikrofon aufnehmen", "Datei hochladen (WAV)"], horizontal=True)
if source_mode == "Mikrofon aufnehmen":
    recording_duration_feedback_style(green_s=10, orange_s=15, red_s=25, key="lesetext")
    uploaded = st.audio_input(add_label, sample_rate=48000, key=f"mic_lesetext_{len(takes)}")
    filename = "lesetext.wav"
else:
    uploaded = st.file_uploader("WAV-Datei (max. 25 MB)", type=["wav"], key=f"file_lesetext_{len(takes)}")
    filename = uploaded.name if uploaded is not None else None

if uploaded is not None:
    try:
        recording = save_uploaded_wav(DERIVED_DIR, filename, uploaded.getvalue(), task="lesetext")
    except ValueError as exc:
        st.error(str(exc))
        recording = None
    if recording is not None:
        add_take(MODULE, SUBTASK, {
            "recording_path": recording.path,
            "filename": recording.filename,
            "audio_bytes": uploaded.getvalue(),
            "lesetext_key": chosen_key,  # Reproduzierbarkeit: welcher Text wurde vorgelesen?
            "articulation": articulation_features(recording.path),
            "formant_dynamics": formant_dynamics_features(recording.path),
            "prosody": prosody_features(recording.path),
            "cpp": cpp_features(recording.path),
            "spectral_tilt": spectral_tilt_features(recording.path),
            "intonation": intonation_contour_features(recording.path),
        })
        st.success(f"Aufgenommen: {recording.filename}")
        st.rerun()

if not takes:
    st.info("Diese Aufgabe ist die Pflichtaufgabe des Moduls.")
else:
    st.divider()
    st.markdown(f"**{len(takes)} Versuch(e) aufgenommen** — bester Versuch fließt in den Gesamtbericht ein.")

    take_labels = [f"Versuch {t['take_number']}" for t in takes]
    selected_idx = next((i for i, t in enumerate(takes) if t.get("selected")), 0)
    chosen_idx = st.radio(
        "Bester Versuch", range(len(takes)), format_func=lambda i: take_labels[i],
        index=selected_idx, horizontal=True,
    )
    if chosen_idx != selected_idx:
        select_take(MODULE, SUBTASK, chosen_idx)
        st.rerun()

    take = takes[chosen_idx]
    st.audio(take["audio_bytes"], format="audio/wav")
    st.caption(f"Vorgelesener Text: **{LESETEXT_LABELS.get(take.get('lesetext_key', 'nordwind'), '–')}**")

    q = recording_quality_features(take["recording_path"])
    quality_tiles(q)

    with st.expander("Visualisierungen (Wellenform, Lautstärke, Spektrogramm)", expanded=True):
        sound = parselmouth.Sound(take["recording_path"])
        st.pyplot(waveform_figure(sound), width="stretch")
        st.pyplot(intensity_figure(sound), width="stretch")
        st.pyplot(spectrogram_figure(sound), width="stretch")
        st.caption(SPECTROGRAM_LEGEND_CAPTION)

    st.subheader("Ergebnisse")
    flat = flatten_take(take)
    tile_keys = [
        "mean_burst_sharpness_db_s", "cpps_db", "monoloudness_intensity_sd_db",
        "f1_iqr_hz", "f2_iqr_hz", "n_phrases",
    ]
    tiles = build_tiles({k: flat[k] for k in tile_keys if k in flat}, aufgabe=AUFGABE_FLIESSSPRACHE)
    tile_rows = [tiles[i:i + 3] for i in range(0, len(tiles), 3)]
    for row in tile_rows:
        cols = st.columns(3)
        for col, tile in zip(cols, row):
            with col:
                kpi_tile(tile["label"], tile["value_text"], tile["sub_text"], tile["zone"], tile["description"], tile.get("range_text"))

    # --- Transkript-basierte Kennwerte + der transkribierte Text selbst ---
    st.divider()
    st.subheader("Transkription, Sprechrate & Pausen")

    try:
        import whisperx  # noqa: F401 -- nur fuer die Verfuegbarkeitspruefung, siehe unten

        import core.transcription

        transcription_available = True
        TRANSCRIPTION_MODEL = core.transcription.DEFAULT_MODEL
    except ImportError:
        transcription_available = False

    if not transcription_available:
        st.info("Transkription (WhisperX) ist auf diesem Server nicht installiert.")
    else:
        transcript = render_transcription_job(take["recording_path"])
        if transcript is not None:
            take["transcript"] = transcript

        if transcript:
            # --- Transkribierter Text mit Konfidenz-Hervorhebung (war im alten Testdaten-Modus
            # vorhanden, beim Modul-Umbau versehentlich weggelassen -- Nutzer-Feedback 2026-08-15) ---
            words_html = []
            for w in transcript["words"]:
                score = w.get("score")
                if score is not None and score < CONFIDENCE_WARN_THRESHOLD:
                    words_html.append(
                        f'<span style="background:#fde68a;border-bottom:2px solid #d97706;'
                        f'padding:0 2px;border-radius:2px;" '
                        f'title="Konfidenz {score:.2f} — unsicher erkannt">{w["word"]}</span>'
                    )
                else:
                    words_html.append(w["word"])
            st.markdown(
                f'<div class="dw-card">'
                f'<div style="font-size:11px;text-transform:uppercase;letter-spacing:0.02em;'
                f'color:var(--dw-text-secondary);font-weight:600;margin-bottom:8px;">'
                f'Transkription: WhisperX (Modell {TRANSCRIPTION_MODEL})</div>'
                f'<div style="font-size:1.2rem;line-height:1.7;">'
                f'{" ".join(words_html)}</div></div>',
                unsafe_allow_html=True,
            )
            st.caption("Gelb unterstrichene Wörter: Erkennungs-Konfidenz unter 75%.")

            from core.linguistics import lexical_diversity_features
            from core.audio import pausen_aus_signal
            from core.speech_metrics import compute_speech_metrics
            import soundfile as sf

            duration_s = sf.info(take["recording_path"]).duration
            # Pausen aus dem SIGNAL, nicht aus den Wortzeitstempeln (RANDNOTIZ-17):
            # WhisperX' Alignment dehnt die Wortgrenzen aneinander, die Luecken werden
            # dadurch systematisch null.
            speech_metrics = compute_speech_metrics(
                transcript["words"], total_duration_s=duration_s,
                pausen_aus_audio=pausen_aus_signal(take["recording_path"]),
            )
            lexical = lexical_diversity_features(transcript["words"])
            take["speech_metrics"] = speech_metrics
            take["lexical"] = lexical

            # --- Erkennungs-Konfidenz (war im alten Testdaten-Modus vorhanden, beim
            # Modul-Umbau versehentlich weggelassen -- Nutzer-Feedback 2026-08-15) ---
            scores = [w["score"] for w in transcript["words"] if w.get("score") is not None]
            mean_confidence = sum(scores) / len(scores) if scores else None
            low_confidence_count = sum(1 for s in scores if s < CONFIDENCE_WARN_THRESHOLD)

            kc1, kc2 = st.columns(2)
            kc1.metric("Ø Erkennungs-Konfidenz", f"{mean_confidence:.0%}" if mean_confidence is not None else "–")
            kc2.metric("Unsichere Wörter (<75%)", low_confidence_count)

            # Sprachverstaendlichkeit ueber ASR-Erkennungsguete (Nutzer-Idee 2026-08-17,
            # core/speech_intelligibility.py): der Referenztext ist bei diesem Task bekannt --
            # ein Vergleich der Transkription dagegen liefert eine objektive Naeherung, wie gut
            # das Sprachmodell verstanden hat, was gesagt wurde.
            from core.speech_intelligibility import compute_intelligibility_score

            reference_text = LESETEXTE.get(take.get("lesetext_key", chosen_key), LESETEXTE["nordwind"])
            intelligibility = compute_intelligibility_score(reference_text, transcript["words"])
            take["intelligibility"] = intelligibility

            ic1, ic2 = st.columns(2)
            ic1.metric(
                "Wortfehlerrate (WER)",
                f"{intelligibility['wer_pct']:.0f} %" if intelligibility["wer_pct"] is not None else "–",
            )
            ic2.metric(
                "Zeichenfehlerrate (CER)",
                f"{intelligibility['cer_pct']:.0f} %" if intelligibility["cer_pct"] is not None else "–",
            )
            st.caption(
                "Vergleich der Transkription mit dem bekannten Lesetext (Editierdistanz). "
                "Näherung an Sprachverständlichkeit — erfasst auch reine ASR-Erkennungsfehler "
                "(Hintergrundgeräusch, Betonung), nicht nur artikulatorische Präzision. "
                "Literaturbasierte Orientierung: gesunde Sprache je nach ASR-System ~6–27 % "
                "WER, dysarthrische Sprache deutlich höher (~62–135 %, bei schwerer Ausprägung "
                "auch über 100 % durch Einfügungsfehler). Kein fester Normbereich hinterlegt — "
                "die Streubreite zwischen Studien/Systemen ist dafür zu groß."
            )

            def _tile_group(title: str, keys: list[str], source: dict) -> None:
                group_tiles = build_tiles({k: source[k] for k in keys if k in source}, aufgabe=AUFGABE_FLIESSSPRACHE)
                if not group_tiles:
                    return
                st.markdown(f"**{title}**")
                rows = [group_tiles[i:i + 3] for i in range(0, len(group_tiles), 3)]
                for row in rows:
                    cols = st.columns(3)
                    for col, t in zip(cols, row):
                        with col:
                            kpi_tile(t["label"], t["value_text"], t["sub_text"], t["zone"], t["description"], t.get("range_text"))

            _tile_group(
                "Sprechrate", ["n_words", "net_speech_rate_wpm", "articulation_rate_wpm",
                               "fluency_score", "mean_word_duration_s"],
                speech_metrics,
            )
            if speech_metrics.get("articulation_span_s"):
                st.pyplot(
                    articulation_pause_bar_figure(
                        speech_metrics["articulation_span_s"], speech_metrics.get("total_pause_time_s", 0.0),
                    ),
                    width="stretch",
                )
                st.caption(
                    "Wie viel der Sprechspanne (erstes bis letztes Wort) tatsächlich Sprechzeit "
                    "vs. Pausenzeit ist — macht den Unterschied zwischen Netto- und "
                    "Artikulationsrate direkt sichtbar, statt zwei Zahlen gedanklich in Bezug "
                    "setzen zu müssen."
                )
            _tile_group(
                "Pausen", ["pause_count", "mean_pause_duration_s", "max_pause_duration_s",
                           "rhythm_npvi", "micro_pause_count", "mean_micro_pause_duration_s",
                           "macro_pause_count", "mean_macro_pause_duration_s"],
                speech_metrics,
            )
            _tile_group("Lexik", ["ttr", "mtld"], lexical)

            with st.expander("Profil auf einen Blick (Radar)"):
                lo, hi, _ = speech_rate_zones()
                radar_axes, radar_values = [], []
                if speech_metrics["net_speech_rate_wpm"] is not None:
                    radar_axes.append("Sprechrate")
                    radar_values.append(max(0.0, min(1.0, (speech_metrics["net_speech_rate_wpm"] - lo) / (hi - lo))))
                if speech_metrics["fluency_score"] is not None:
                    radar_axes.append("Flüssigkeit")
                    radar_values.append(max(0.0, min(1.0, speech_metrics["fluency_score"])))
                if speech_metrics["rhythm_npvi"] is not None:
                    radar_axes.append("Rhythmus")
                    radar_values.append(max(0.0, min(1.0, speech_metrics["rhythm_npvi"] / 100)))
                if lexical["ttr"] is not None:
                    radar_axes.append("Lexik. Diversität")
                    radar_values.append(max(0.0, min(1.0, lexical["ttr"])))
                if len(radar_axes) >= 3:
                    st.pyplot(radar_figure(radar_axes, radar_values), width="content")
                    st.caption(
                        "Zusätzliche, rein visuelle Verdichtung der Werte oben (normalisiert 0–1) "
                        "— ersetzt nicht die genauen Zahlen/Status in den Kacheln, nur eine "
                        "zusätzliche Muster-Wahrnehmung auf einen Blick. Keine Diagnose."
                    )
                else:
                    st.caption("Noch zu wenige Werte für ein aussagekräftiges Profil.")

            st.markdown("**Sprechfluss-Zeitstrahl**")
            st.pyplot(pause_timeline_figure(transcript["words"], duration_s), width="stretch")
            st.caption(
                "Blaue Segmente = Sprechen, grün = kurze Pause (250–500ms, meist normale "
                "Atem-/Wortgrenzen), orange = längere Pause (≥500ms, eher auffällige "
                "Zögerung/Wortsuche) — macht sichtbar, WO im Text Pausen liegen und ob sie "
                "gleichmäßig verteilt oder geklumpt sind."
            )

            with st.expander("Verteilung der Wortdauern (Histogramm)"):
                st.pyplot(word_duration_histogram_figure(transcript["words"]), width="stretch")
                st.caption(
                    "Zeigt die Streuung der einzelnen Wortdauern — ein Mittelwert allein kann "
                    "z.B. viele kurze Wörter mit wenigen sehr langen Ausreißern verdecken."
                )

            with st.expander("Wort-Zeitstempel (Detailtabelle)"):
                words_df = pd.DataFrame(transcript["words"])
                if {"start", "end"}.issubset(words_df.columns):
                    words_df["duration_s"] = words_df["end"] - words_df["start"]
                st.dataframe(words_df, width="stretch", hide_index=True)

            st.caption(
                "Sprechrate/Pausen basieren auf Wort-Zeitstempeln aus der Transkription "
                "(WhisperX), nicht auf reiner akustischer Stille-Erkennung. Mikro-/"
                "Makropausen (Schwelle 500ms) können auf unterschiedliche Ursachen "
                "hindeuten — Mikropausen eher normale Atem-/Wortgrenzen, Makropausen eher "
                "auffällige Zögerungen."
            )

    st.divider()
    flat = flatten_take(take)
    with st.expander("Alle Werte im Detail"):
        rows = build_rows(flat, aufgabe=AUFGABE_FLIESSSPRACHE)
        if rows:
            render_interpretation_table(rows)

    with st.expander("Glossar & Literatur"):
        glossary_entries = build_glossary_entries(flat, aufgabe=AUFGABE_FLIESSSPRACHE)
        if glossary_entries:
            render_glossary(glossary_entries)

    with st.expander(f"Alle {len(takes)} Versuche verwalten"):
        for i, t in enumerate(takes):
            dcol1, dcol2, dcol3 = st.columns([2, 3, 1])
            dcol1.write(f"Versuch {t['take_number']}" + (" · ausgewählt" if t.get("selected") else ""))
            dcol2.caption(take_provenance_caption(t))
            if dcol3.button("Löschen", key=f"del_lesetext_{i}", icon=":material/delete:"):
                delete_take(MODULE, SUBTASK, i)
                st.rerun()

st.divider()
st.caption("Pflichtaufgabe des Moduls — du kannst jederzeit weiter zum nächsten Modul, ohne etwas zu verlieren.")
