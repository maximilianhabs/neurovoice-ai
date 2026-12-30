# NeuroVoice AI — Bug-/Problem-Tracker

Jedes aufgetretene Problem wird hier festgehalten, auch wenn es klein wirkt oder schon
behoben ist — damit nichts durchrutscht und die Historie nachvollziehbar bleibt.
Format: Status, Root Cause, Fix/Empfehlung, Datum.

---

## BUG-11 — Monoloudness/Lautstärkekurve durch Praat-Sentinel-Wert (-300 dB) verzerrt ✅ BEHOBEN

**Symptom:** Erster Monoloudness-Wert (Stufe 4, Intensitäts-SD) für Take 3 war **26,18 dB** —
unplausibel hoch für eine reine Sprachmodulations-Kennzahl.

**Root Cause:** Praat markiert Zeitpunkte ohne definierte Intensität (Stille am Anfang/Ende
der Aufnahme) mit dem Sentinel-Wert **-300 dB**, kein echter Messwert. `~np.isnan()` filtert
das nicht raus (es ist kein NaN, sondern eine gültige aber bedeutungslose Zahl) — dieselbe
Fehlerklasse wie beim HNR-Sentinel (-200), der in `phonation_features()` bereits korrekt
behandelt wird, hier aber übersehen wurde. Dieselbe Verzerrung steckte auch unbemerkt im
Lautstärke-Diagramm (`plots.py`, `intensity_figure()`) — die Kurve wäre durch die -300dB-Spitzen
an den Rändern gestaucht dargestellt worden.

**Fix:** Beide Stellen filtern jetzt `values > -300` zusätzlich zu NaN. Ergebnis nach Fix:
12,75 dB (Take 3) — durchgehend plausibel über alle drei Testaufnahmen (10,9-12,7 dB).

**Lehre**: Bei jedem neuen Parselmouth-Kennwert prüfen, ob die zugrundeliegende
Praat-Funktion einen Sentinel-/Platzhalterwert für "undefiniert" verwendet (bekannt: HNR=-200,
Intensität=-300) — `NaN`-Filterung allein reicht nicht.

---

## BUG-12 — Formant-Tracker "springt" auf physiologisch unmögliche Werte ✅ BEHOBEN

**Symptom:** Erste Version von `formant_dynamics_features()` zeigte F1-Range bis 1837-1917 Hz
über die drei Testaufnahmen — physiologisch unmöglich für einen einzelnen Sprecher (F1 liegt
für erwachsene Stimmen praktisch nie über ~1000-1100 Hz). F1-Geschwindigkeit bis 180.000 Hz/s
war ebenfalls absurd hoch.

**Root Cause:** Praats `to_formant_burg()`-Tracker "springt" bei ca. 10% der stimmhaften Frames
auf einen falschen Spektralpeak (bekanntes Verhalten bei Burg-LPC-basiertem Formant-Tracking,
v.a. bei Rauschen/Übergängen) — verifiziert an Take 3: 95. Perzentil von F1 lag bei 1415 Hz,
99. Perzentil bei 1735 Hz, klar erkennbare Tracking-Fehler statt echter Sprachwerte.

**Fix:** Physiologisch plausible Wertebereiche als Filter ergänzt (F1: 150-1100 Hz,
F2: 500-3500 Hz), Frames außerhalb werden verworfen. Nach dem Fix: F1-Range konsistent bei
930-945 Hz über alle 3 Takes (vorher 1799-1917 Hz, stark streuend durch die Ausreißer).

**Lehre**: Bei jeder neuen zeitaufgelösten Parselmouth-Kennzahl (nicht nur Sentinel-Werte wie
bei BUG-11) auch auf physiologisch unplausible Werte prüfen, nicht nur auf NaN/Sentinel —
Formant-Tracker können "falsche aber gültige" Zahlen liefern, die kein Filter automatisch fängt.

---

## BUG-13 — Prosodische Entropie durch Fließkomma-Rundungsrauschen verzerrt ✅ BEHOBEN

**Symptom:** Beim Testen mit einer synthetischen Wortliste aus **identischen** Wortdauern
(erwartete Entropie: 0.0) lieferte `_shannon_entropy_bits()` fälschlich 1,295 bit.

**Root Cause:** Wortdauern wurden aus `start`/`end`-Fließkommazahlen berechnet
(`i*0.5+0.3 - i*0.5`), die bei eigentlich identischen Werten durch Rundung um ~1e-16
voneinander abwichen. Der exakte Vergleich `hi <= lo` griff deshalb nicht, die Funktion
teilte die (eigentlich identischen) Werte per Histogramm mit einer astronomisch kleinen
Bin-Breite auf viele Klassen auf — numerisch instabil, künstlich hohe Entropie.

**Fix:** Toleranzschwelle (`hi - lo < 1e-6`) statt exaktem Vergleich — 1 Mikrosekunde liegt
weit unter jeder sinnvollen Wort-Zeitstempel-Präzision aus WhisperX.

**Verifiziert:** Identische Dauern → 0.0 (korrekt), variierte Dauern → 2.12 (unverändert
korrekt), echte Take-3-Daten → 2.50 bit.

**Lehre**: Bei jedem neuen Vergleich von Fließkomma-Werten, die aus unabhängig berechneten
Differenzen stammen (hier: `end - start` für viele verschiedene Wörter), auf Rundungsrauschen
prüfen — exakte Gleichheits-/Ordnungsvergleiche (`==`, `<=`) sind dafür ungeeignet, eine
Toleranzschwelle ist nötig. Gefunden durch bewusstes Testen eines Edge-Case (identische
Werte), nicht durch Zufall — solche Tests lohnen sich.

---

## RANDNOTIZ-10 — Transkript-Cache-Dateien gehören `root` ⚠️ OFFEN (kosmetisch)

**Symptom:** Neu angelegte `/derived/<patient_id>/*.transcript.json`-Dateien gehören auf dem
Host `root:root`, nicht `maximilian:maximilian` — der Nutzer kann sie lesen, aber nicht ohne
`sudo`/Hilfscontainer löschen.

**Root Cause:** Der Dashboard-Container läuft ohne explizites `USER`, also als `root` — alles,
was er neu anlegt, gehört root, egal welcher Host-User das Volume gemountet hat.

**Empfehlung (nicht dringend)**: Falls das je störend wird, `USER`-Direktive mit passendem
PUID/PGID im Dockerfile ergänzen (wie z.B. beim Syncthing-Setup mit `PUID=1000`/`PGID=1000`).
Aktuell keine funktionale Einschränkung, nur beim manuellen Aufräumen etwas umständlicher.

---

## BUG-14 — Upload-Größenlimit: Fehlermeldung zeigt falsche Einheit (MiB vs. MB) ✅ BEHOBEN

**Symptom:** `save_uploaded_wav()` (neue Upload-Funktion, Phase A Schritt 1, 2026-08-14)
definierte `MAX_UPLOAD_BYTES = 25 * 1024 * 1024` (25 MiB = 26.214.400 Bytes), die
Fehlermeldung rechnete das aber mit `/1_000_000` (dezimal) um — bei einer 26MB-Testdatei
zeigte die Meldung fälschlich "Limit 26 MB" statt der beworbenen 25 MB.

**Root Cause:** Einheiten-Mismatch zwischen Binärpräfix (1024²) für die Konstante und
Dezimalpräfix (1000²) für die Anzeige — beim Test mit einer knapp über dem Limit liegenden
Datei fiel die Diskrepanz auf.

**Fix:** Konstante auf dezimal `25 * 1_000_000` umgestellt, passt jetzt exakt zur
Anzeige/zum UI-Label ("max. 25 MB"). Gefunden beim gezielten Testen der Fehlerfälle
(leere Datei, ungültiges WAV, Pfad-Traversal-Dateiname, Überschreitung des Limits) vor
dem Deploy — keine Auswirkung auf echte Nutzer, da noch nicht live genutzt.

---

## BUG-15 — Mikrofonaufnahme (`st.audio_input`) schlug fehl: App lief nur über HTTP ✅ BEHOBEN

**Symptom:** Beim echten Test durch den Nutzer im Browser (2026-08-15, erste Nutzung von P0
"Mikrofonaufnahme im Browser") erschien beim Klick auf den Aufnahme-Button "An error has
occurred, please try again" — keine Aufnahme möglich, auch keine sichtbare
Mikrofon-Berechtigungsabfrage.

**Root Cause:** Browser (Chrome/Firefox/Safari gleichermaßen) verweigern den Zugriff auf
`getUserMedia` (die zugrunde liegende Web-API für Mikrofon-/Kamerazugriff) grundsätzlich auf
unverschlüsselten Origins — Ausnahme ist nur `localhost`. Unser Dashboard lief bisher
ausschließlich über `http://<TAILSCALE-IP>:8501` (kein HTTPS), eine private Tailscale-IP zählt
dabei NICHT als "sicherer Kontext". Kein App-Bug im engeren Sinn, sondern eine
Browser-Sicherheitsrichtlinie, die erst beim echten Mikrofon-Testversuch sichtbar wurde
(automatisierte Tests/AppTest können das nicht abdecken, da sie keinen echten Browser
verwenden).

**Fix:** `tailscale serve --bg http://<TAILSCALE-IP>:8501` — stellt automatisches, gültiges
HTTPS innerhalb des eigenen Tailnets bereit (Zertifikat via Tailscale selbst, kein Public-
Internet-Zugriff, kein eigenes Zertifikats-Handling). Neue App-Adresse:
`https://<TAILSCALE-HOSTNAME>`. Setup brauchte zwei einmalige Freischaltungen:
(1) `sudo tailscale set --operator=maximilian` auf dem Server (NOPASSWD-freundlich, analog
zum Stromspar-Timer-Setup), (2) "Serve" im Tailscale-Admin-Konto bestätigen
(login.tailscale.com, nur mit Nutzer-Login möglich, einmalig pro Tailnet).

**Lehre für künftige Browser-Feature-Integrationen**: Mikrofon/Kamera/Standort/Clipboard-
Zugriff (alle `getUserMedia`-artigen Browser-APIs) brauchen einen sicheren Kontext (HTTPS
oder localhost) — bei jeder neuen Browser-API-Funktion vorher prüfen, ob die App aktuell
über HTTPS erreichbar ist, nicht erst beim ersten fehlgeschlagenen Nutzertest merken.

---

## RANDNOTIZ-12 — `st.audio_input`: kosmetische Fehlermeldung nach erfolgreicher Aufnahme ⚠️ OFFEN (nicht blockierend)

**Symptom:** Nach Testen der echten Mikrofonaufnahme über die neue HTTPS-Adresse (siehe
BUG-15) meldet der Nutzer: Aufnahme, Anzeige und Auswertung funktionieren einwandfrei
(Qualität "hervorragend"), aber am ENDE der Aufnahme erscheint zusätzlich zweimal "An error
has occurred, please try again". App bleibt voll funktional — eine neue Aufnahme lässt sich
direkt danach starten, keine Daten gehen verloren.

**Vermutete Ursache (nicht verifiziert, nur Recherche-Indiz)**: Mehrere ähnliche
GitHub-Issues zu `st.audio_input` beschreiben Fehler nach Aufnahmeende speziell bei
Deployments HINTER EINEM REVERSE-PROXY (genau das haben wir seit BUG-15 mit
`tailscale serve`) bzw. bei Aufnahmen über einer gewissen Länge. Nicht selbst reproduziert/
debuggt — kein Zugriff auf Browser-Konsole der echten Nutzer-Session.

**Status**: Bewusst zurückgestellt, da nicht blockierend. Wird im Zuge der UI-Überarbeitung
(Recorder aus der Sidebar in den Hauptbereich, siehe docs/backlog.md) im Auge behalten — falls
der Fehler dabei verschwindet oder sich auf bestimmte Aufnahmelängen/Browser eingrenzen lässt,
hier nachtragen.

---

## BUG-16 — Modul-Ergebnisse "verschwanden" beim Navigieren zwischen Seiten ✅ BEHOBEN

**Symptom:** Nutzer meldet beim Testen von Modul 1+2 (Vokalisation/Vorlesen, siehe P2/P3 in
docs/backlog.md): beim Hin- und Herspringen zwischen Modul-Seiten "gehen Dateien verloren" —
bereits aufgenommene/analysierte Vokale/Lesetexte sind nach dem Zurückkommen nicht mehr
sichtbar.

**Root Cause:** Die Ergebnis-Anzeige (Gauges/Metriken) wurde in `views/vokalisation.py` und
`views/vorlesen.py` NUR gerendert, wenn der Aufnahme-/Upload-Widget (`st.audio_input`/
`st.file_uploader`) in DIESEM Rerun einen frischen Rückgabewert hatte (`if uploaded is not
None:`). Beim Navigieren zu einer anderen Seite und zurück wird die Seite neu gemountet — der
Widget-Rückgabewert ist dann wieder `None` (Streamlits Upload-Widgets behalten ihren Wert
nicht dauerhaft über Remounts), obwohl die Datei auf der Platte UND die Analyse in
`st.session_state` nach wie vor vorhanden waren. Kein echter Datenverlust, nur eine UI, die
vorhandene Daten fälschlich nicht mehr anzeigte.

**Fix:** Neues Modul `core/module_state.py` — Ergebnisse werden ab sofort IMMER aus
`st.session_state["module_results"]` gerendert, nie in Abhängigkeit vom aktuellen
Widget-Rückgabewert. Gleichzeitig als Take-Management ausgebaut (P1 aus dem Umsetzungsplan,
vorgezogen, weil es genau diesen Bug behebt): mehrere Versuche pro Teilaufgabe möglich,
manuelle Auswahl des "besten" Versuchs (radio), Löschen einzelner Versuche (entfernt Eintrag
UND Datei von der Platte, da es sich um Session-Uploads in `derived/_uploads/` handelt, keine
geschützten Rohdaten). Nach jeder neuen Aufnahme `st.rerun()` mit hochgezähltem Widget-Key,
damit der Recorder danach sauber leer ist statt den alten Blob erneut zu verarbeiten.

**Verifiziert**: Session-State vor `AppTest.run()` mit vorhandenen Versuchen vorbelegt (simuliert
"von einer anderen Seite zurückkommen") — Ergebnisse erscheinen jetzt korrekt ohne dass der
Widget einen Wert haben muss. Auswahl-Radio + Lösch-Button per `AppTest` durchgeklickt:
Auswahl wechselt korrekt, Löschen entfernt Eintrag UND Datei von der Platte (verifiziert mit
`os.path.exists()`).

---

## BUG-17 — Absturz bei unabhängig fehlenden Formant-/Voice-Breaks-Teilwerten ✅ BEHOBEN

**Symptom:** Beim gezielten Testen des BUG-16-Fixes (Session-State mit echten Analyseergebnissen
vorbelegt) stürzte `views/vokalisation.py` mit `TypeError: unsupported format string passed to
NoneType.__format__` ab, sobald `voice_breaks_count` einen Wert hatte, aber
`voice_breaks_degree_pct` `None` war.

**Root Cause:** `f"{dyn['voice_breaks_count']} · {dyn['voice_breaks_degree_pct']:.1f}%"` wurde
nur durch `if dyn["voice_breaks_count"] is not None else "–"` abgesichert — das prüft aber nur
EINEN der beiden Werte, während `phonation_dynamics_features()` (`core/audio.py`) beide
unabhängig voneinander aus separaten Regex-Treffern parst und daher unabhängig `None` sein
können. Derselbe Fehlerklasse fand sich auch bei den einzelnen Formantwerten (F1/F2/F3, nur
F1 wurde geprüft) in `vokalisation.py` und bei der Formant-Streuung (F1/F2-IQR, nur F1
geprüft) in `views/vorlesen.py`. Der bereits existierende Testdaten-Modus (`views/
testdaten.py`) hatte dieses Problem nicht, weil er konsequent den sicheren `_fmt()`-Helper
nutzt — beim Neubau der Module-Seiten wurde dieses Muster übersehen.

**Fix:** `_fmt()`-Helper (identisch zum bereits bewährten Muster aus `testdaten.py`) in beide
Dateien ergänzt, alle betroffenen Formatierungen darauf umgestellt — jeder Wert wird jetzt
unabhängig sicher formatiert, nicht mehr über einen "verwandten" Wert mitabgesichert.

**Lehre**: Wenn ein Kennwert aus mehreren Regex-/Parsing-Treffern zusammengesetzt wird
(wie bei `phonation_dynamics_features()`), NIE annehmen, dass "wenn Wert A da ist, ist Wert B
auch da" — jeden Teilwert einzeln auf `None` prüfen. Durch gezieltes Testen mit echten
Analyseergebnissen (nicht nur mit leerem Ausgangszustand) gefunden, bevor der Nutzer erneut
darüber gestolpert wäre.

---

## RANDNOTIZ-13 — App reagiert während WhisperX-Transkription nicht ✅ BEHOBEN (durch P9-Umbau)

**Symptom:** Nutzer meldet, dass die App beim Transkribieren in Modul 2 (Vorlesen) für die
Dauer der Transkription "hängen" blieb/nicht mehr reagierte.

**Einordnung**: Kein neuer Bug, sondern eine bereits aus früheren Sessions bekannte
Eigenschaft von WhisperX `large-v3` auf diesem Server (Beelink N150, 4 Kerne) — die
Transkription ist ein blockierender, rechenintensiver Aufruf innerhalb des synchronen
Streamlit-Skriptlaufs; für die Dauer (laut früheren Messungen ~1-2 Minuten) reagiert die
betroffene Browser-Sitzung nicht, und da die Transkription alle verfügbaren CPU-Kerne des
Containers beansprucht, kann sich das auch auf andere gleichzeitige Anfragen auf demselben
Server auswirken.

**Sofort-Maßnahme**: Button-Text in `views/vorlesen.py` und Spinner-Text setzen jetzt explizit
die Erwartung ("App reagiert währenddessen nicht, das ist normal" / "bitte nicht wegnavigieren,
sonst geht der Fortschritt verloren"), damit es nicht wie ein Absturz wirkt. Transkript-Cache
(bereits vorhanden) sorgt dafür, dass das pro Aufnahme nur EINMAL passiert.

**Echte Lösung wäre größerer Umbau** (nicht jetzt): Transkription als Hintergrund-Job statt
blockierendem Aufruf (z.B. eigener Worker-Prozess/Queue) — bewusst zurückgestellt, kein
kleiner Schritt. Als Backlog-Punkt vermerkt.

**✅ NACHTRAG 2026-08-20 — genau dieser Umbau ist längst erfolgt und der Eintrag war nur nie
geschlossen worden.** P9 (`docs/konzept_p9_hintergrundjob_lokal.md`) hat die Transkription in
einen getrennten Worker-Prozess verlagert: `core/job_queue.py` (dateibasierte Queue),
`worker.py` (eigener Container mit eigenem 7GB-Limit) und
`core/shared.py::render_transcription_job()` (Fortschritt per `st.fragment`, Seite bleibt
bedienbar, Modulwechsel während des Laufs möglich). Das im Symptom beschriebene Blockieren
tritt nicht mehr auf.

Gefunden beim Erstellen von `docs/konzept_zuverlaessigkeit.md` — ein als offen geführter,
tatsächlich erledigter Eintrag ist genau der Grund, warum der Tracker als Index unzuverlässig
geworden war.

---

## BUG-18 — Recording-Quality-Check zählte reine Stille fälschlich als 0% ✅ BEHOBEN (vor Deploy gefunden)

**Symptom:** Beim Testen der neuen `recording_quality_features()` (P6) mit einer
synthetischen Testdatei (1s Stille + 1s Ton + 1s geklipptes Signal) zeigte die
Stille-Quote 0% statt der erwarteten ~33%.

**Root Cause:** Fenster mit RMS exakt 0 (reine Digitalstille) wurden VOR der
Stille-Berechnung per `frame_rms[frame_rms > 0]` herausgefiltert (um `log(0)` zu
vermeiden) — dadurch flossen sie gar nicht mehr in die Stille-Prozent-Rechnung ein.

**Fix:** Zwei getrennte Fenster-Reihen — `frame_db_all` (epsilon-geflooert mit
`np.maximum(frame_rms, 1e-10)`, zählt ALLES für die Stille-Quote) vs. `frame_rms_nonzero`
(nur für die SNR-Schätzung, da reine Digital-Nullen kein realer Rauschboden sind und die
Schätzung sonst absurd aufblähen würden — mit echtem Mikrofon-Grundrauschen praktisch nie
exakt Null, betrifft also v.a. synthetische Randfälle/angehängte Stille).

**Lehre**: Vor dem Deploy mit gezielt konstruierten synthetischen Testfällen (reine Stille,
reines Clipping, Mischfall) statt nur echten Aufnahmen getestet — echte Aufnahmen allein
hätten diesen Bug nicht zwingend aufgedeckt, da sie selten exakte Digitalstille enthalten
(Mikrofon-Grundrauschen). Deckt sich mit [[feedback_signalverarbeitung_kennwerte]]: gezielt
Grenzfälle/Sentinel-Werte testen, nicht nur den Regelfall.

---

## BUG-19 — Transkript-Detailinformationen beim Modul-Umbau versehentlich weggelassen ✅ BEHOBEN

**Symptom:** Nutzer-Feedback (2026-08-15): Im ursprünglichen Testdaten-Modus (vor dem
Guide-Umbau P1–P6) gab es beim Transkribieren deutlich mehr Information — Wort-Konfidenz,
Wortdauer, Sprechrate, Pausenstruktur etc. In `views/vorlesen.py` und
`views/spontansprache.py` war davon nach dem Umbau nur noch eine Sprechrate-Gauge +
2 Metriken übrig.

**Root Cause:** Beim Bau der 4 Guide-Module (P2/P3) wurde offenbar nur ein Ausschnitt der
alten `testdaten.py`-Anzeigelogik übernommen, nicht die vollständige
`compute_speech_metrics()`/`lexical_diversity_features()`-Auswertung samt Wort-Zeitstempel-
Tabelle — kein Datenverlust (die zugrundeliegenden Funktionen lieferten die Werte immer
schon), reines Anzeige-Regressionsproblem.

**Fix:** Vollständige Metrik-Anzeige in beiden Modul-Seiten wiederhergestellt + erweitert um
Ø Erkennungs-Konfidenz, Anzahl unsicherer Wörter und eine neu berechnete `duration_s`-Spalte
in der Wort-Zeitstempel-Tabelle (auch in `testdaten.py` ergänzt). Details siehe
`docs/backlog.md` (Nachbesserung zu P5/P6, 2026-08-15).

**Lehre**: Bei größeren Struktur-Umbauten (hier: Single-Page → Guided-Module) reicht ein
"Seite läuft ohne Exception"-Regressionstest nicht aus, um stille Funktions-/
Informationsverluste zu erkennen — die alte Version bleibt der Referenzmaßstab für
Vollständigkeit, nicht nur für Fehlerfreiheit. Deckt sich mit
[[feedback_neue_sicht_findet_datenfehler]] (aus dem CWCMS-Projekt): nach einem UI-Umbau aktiv
durchklicken und mit dem Vorzustand vergleichen.

---

## BUG-20 — Sidebar-Proband:innen-Badge im Testdaten-Modus beim ersten Aufruf leer ✅ BEHOBEN

**Symptom:** Beim Testen von P10 (Proband:innen-Erfassung, `views/testdaten.py` weist
automatisch eine `TEST-XXXX`-ID zu) blieb `core/shared.py::render_subject_badge()` in der
Sidebar beim allerersten Seitenaufruf leer, obwohl die ID korrekt in `st.session_state`
gesetzt wurde.

**Root Cause:** `render_subject_badge()` läuft zentral in `app.py`, VOR `pg.run()`. Die
automatische ID-Zuordnung passiert aber INNERHALB von `views/testdaten.py`, also erst
WÄHREND `pg.run()` — die Badge hatte den frisch gesetzten Wert beim erstmaligen Rendern also
noch nicht gesehen.

**Fix:** `st.rerun()` direkt nach der automatischen Zuordnung in `testdaten.py`. Kein
Endlosschleifen-Risiko, da der umgebende `if not st.session_state.get("subject_id")`-Guard
nach dem Rerun nicht mehr greift.

**Lehre**: Zentral VOR `pg.run()` gerenderte Sidebar-Elemente sehen Zustandsänderungen, die
erst INNERHALB der Seite selbst passieren, immer erst einen Rerun später — bei jeder
automatischen (nicht durch einen Button ausgelösten) State-Änderung in einer View explizit
prüfen, ob ein zentral gerendertes Element dadurch veraltet sein könnte.

---

## RANDNOTIZ-11 — WhisperX glättet Füllwörter aus erster Spontansprache-Testaufnahme weg ⚠️ OFFEN (Befund, kein Bug)

**Symptom:** Erste echte Spontansprache-Testaufnahme (2026-07-24, "Wandertour"-Beschreibung,
~11s) transkribiert sauber und vollständig ("Wir planen für unser Wochenende eine Wandertour...
Mit Pausen für Verpflegung, Essen und Trinken.") — OHNE jedes Füllwort wie "äh"/"ähm", obwohl
Spontansprache erfahrungsgemäß fast nie komplett füllwortfrei ist.

**Einordnung:** Bestätigt exakt den bereits im Backlog vorab notierten Vorbehalt (Stufe 3,
"Filled Pauses"): WhisperX/Whisper-Modelle sind darauf trainiert, Transkripte zu glätten, und
lassen Disfluencies bekanntermaßen oft weg. Aus dieser einen Aufnahme lässt sich nicht sicher
unterscheiden, ob (a) tatsächlich keine Füllwörter gesprochen wurden oder (b) welche gesprochen,
aber vom Modell verschluckt wurden — ohne Referenz-Höraufnahme nicht auflösbar.

**Konsequenz für Stufe 3 "Filled Pauses"**: Feature bleibt vorerst zurückgestellt. Bevor es
umgesetzt wird, müsste entweder (a) eine Aufnahme mit bewusst deutlich übertriebenen Füllwörtern
gemacht werden (Testfall: erkennt WhisperX sie überhaupt, wenn sie eindeutig da sind?), oder
(b) ein WhisperX-Parameter/Prompt geprüft werden, der Disfluency-Glättung reduziert.

---

## PROZESS-NOTIZ-08 — Docker-Testcontainer ohne Namen sorgen für Verwirrung ✅ ERLEDIGT (Vorsatz)

**Symptom:** Ein isolierter WhisperX-Testcontainer (`docker run --rm ...` ohne `--name`) bekam
von Docker automatisch den zufälligen Namen `strange_curran` zugewiesen — sorgte für Verwirrung
("was ist das für ein Programm?").

**Klärung:** `strange_curran` war kein Programm, sondern Dockers eingebauter Zufallsname
(Adjektiv + Nachname, z.B. von bekannten Informatiker:innen) für Container ohne expliziten
`--name`. Container war ohnehin ein `--rm`-Wegwerf-Container und hat sich nach Abschluss selbst
entfernt — nichts umzubenennen nötig.

**Vorsatz für künftige Testcontainer:** Immer explizit `--name` vergeben (z.B.
`--name neurovoice-test-<zweck>`), damit `docker ps`/Logs auf Anhieb erkennbar bleiben.
Falls doch mal ein unbenannter Container stehen bleibt: `docker rename <alt> <neu>` funktioniert
jederzeit nachträglich, auch bei laufenden Containern, ohne Neustart/Datenverlust.

---

## INFRA-BEFUND-09 — WhisperX im Produktions-Dashboard: OOM-Kill beim ersten Lauf ✅ BEHOBEN

**Symptom:** Erster Live-Test von WhisperX im echten `neurovoice-dashboard`-Container (nach
Chunk-5-Deploy) brach ohne sichtbaren Fehler ab — die Python-Ausgabe endete nach dem VAD-Start-
Log, keine finalen Ergebnisse. `docker inspect` zeigte `OOMKilled: true`.

**Root Cause:** Der isolierte Vorab-Test (siehe Chunk-5-Performance-Check) lief in einem leeren
Container NUR mit WhisperX. Im echten Dashboard-Container läuft WhisperX aber zusätzlich zur
bereits aktiven Streamlit-App (Parselmouth/Matplotlib/Pandas-Grundlast) — beide teilen sich
dasselbe Speicher-Cgroup-Limit. Das gesetzte `mem_limit: 5g` reichte dafür nicht, vermutlich
verschärft durch gleichzeitiges Herunterladen mehrerer Modelle (VAD, wav2vec2-Alignment,
large-v3) im allerersten Lauf (leerer Modell-Cache).

**Fix:** `mem_limit` auf `7g` erhöht (`dashboard/docker-compose.yml`). Wiederholungstest danach
erfolgreich: 27/27 Wörter korrekt, nur 576,9 MiB tatsächlich benutzt (weit unter dem Limit) —
die Modelle waren durch den ersten (abgebrochenen) Versuch bereits teilweise im
Cache-Volume vorhanden, kein erneuter Download nötig.

**Nebenbeobachtung:** Laufzeit sank von 544,5s (isolierter Vortest, System noch mit 99% vollem
Swap) auf 96,1s (nach der AnythingLLM/Ollama-Speicherbereinigung, RESSOURCEN.md) — starkes Indiz,
dass Swap-Thrashing die eigentliche Vortest-Laufzeit deutlich verlangsamt hatte, nicht die reine
Rechenleistung der N150-CPU.

**Lehre**: Speicherlimits, die in einem isolierten/leeren Testcontainer erfolgreich sind, gelten
NICHT automatisch für den produktiven Container mit bereits laufender Anwendung daneben — die
Grundlast der Hauptanwendung muss mit eingerechnet werden.

---

## BUG-01 — Dashboard: falsche Lautstärke-/Bittiefen-Werte ✅ BEHOBEN

**Symptom:** Erste Version zeigte `bit_depth=64`, `peak_dbfs=180.67` (physikalisch unmöglich,
müsste ≤0 dBFS sein).

**Root Cause:** `scipy.io.wavfile.read()` liefert bei Stereo-Dateien ein 2D-Array. Der Code
rief `data.mean(axis=1)` auf, **bevor** Bittiefe/Normalisierung bestimmt wurden — `np.mean()`
auf einem Integer-Array liefert automatisch `float64` zurück. Dadurch wurde (a) die Bittiefe
anhand des NEUEN float64-dtype berechnet (64 statt 24 bit) und (b) die Normalisierungsprüfung
(`np.issubdtype(..., np.integer)`) schlug fehl, sodass rohe Integer-Sample-Werte (bis
~1,7 Milliarden) ungeteilt als bereits normalisierte Samples im Bereich [-1,1] behandelt wurden.

**Fix:** Wechsel von `scipy.io.wavfile` auf `soundfile` (liest 24-bit-PCM korrekt, normalisiert
automatisch bei `dtype='float64'`). Normalisierung passiert jetzt vor jeder Kanalmittelung.
Siehe `dashboard/core/audio.py`, Commit vom 2026-07-21.

**Verifiziert:** Werte nach Fix plausibel (24 bit, 2 Kanäle, -6 dBFS Peak).

---

## BEFUND-02 — Erste Testaufnahme war AAC statt ALAC ✅ BEHOBEN

**Symptom:** `ffprobe` zeigte `codec_name=aac` statt des erwarteten ALAC für die erste
Testaufnahme — widerspricht der Projektannahme "iPhone liefert verlustfreies ALAC".

**Root Cause:** iPhone-Einstellung „Voice Memos → Audioqualität" stand auf „Komprimiert",
nicht „Verlustfrei". Kein Software-Bug, sondern eine falsche Ausgangseinstellung.

**Fix:** Nutzer hat die Einstellung umgestellt (zusätzlich Stereo statt Mono gewählt, 3D Audio
war nicht verfügbar). Take 2 bestätigt: `codec_name=alac`, `bits_per_raw_sample=24`.

**Empfehlung:** Bei jeder neuen Aufnahme-Charge (nicht nur beim ersten Test) den Codec der
Originaldatei per `ffprobe` verifizieren, nicht nur die App-Einstellung als gegeben annehmen —
genau dieser Bug hätte sich sonst unbemerkt durch die ganze Testdatenbank gezogen.

---

## BEFUND-03 — ALAC-Dekodierwarnung bei Take 2 ✅ GEKLÄRT, KEIN DATENVERLUST

**Symptom:** `ffmpeg` meldete beim Konvertieren von Take 2: `invalid samples per frame: 0` /
`Decoding error: Invalid data found when processing input`. Konvertierte WAV war 11,52s lang,
Original-Container meldete 11,61s — 85ms "Differenz".

**Untersuchung:** `ffprobe -show_packets` zeigt, dass das letzte Paket der Datei nur 8 Bytes
groß ist (praktisch leer) — eine reine Auffüll-Frame. Der `iTunSMPB`-Metadaten-Tag der Datei
(Standard-Apple-Tag für Gapless-Playback) bestätigt: Feld 3 = `0x1000` (4096 = exakt eine
ALAC-Frame-Länge an "remainder"-Padding), Feld 4 = `0x87000` = 552.960 Samples = genau die
11,52s der validen Audio-Samples. ALAC codiert in festen 4096-Sample-Frames; die letzte Frame
der Originalaufnahme war nicht vollständig gefüllt und wurde vom Encoder mit Stille auf die
volle Framegröße aufgefüllt — dieses Padding ist laut `iTunSMPB` ausdrücklich zum Verwerfen
gedacht (Gapless-Playback-Standard), enthält keine echten Audiodaten.

**Ergebnis:** Die 85ms sind **keine verlorenen Audiodaten**, sondern korrekt verworfenes
Auffüll-Padding. Die Warnung ist harmlos, aber im Skript-Output irreführend/beunruhigend.

**Empfehlung (offen, niedrige Priorität):** `scripts/convert_and_verify.sh` könnte diese
spezifische Warnung abfangen/kommentieren, damit sie nicht bei jeder zukünftigen Konvertierung
wieder wie ein echter Fehler aussieht. Nicht dringend, da rein kosmetisch.

---

## PROZESS-RISIKO-04 — Voice-Memos-Dateinamen weichen vom Schema ab ⚠️ OFFEN

**Symptom:** Beide bisherigen Testaufnahmen kamen NICHT im erwarteten Schema
(`<patient_id>_task-<typ>_take<n>`) an:
- Take 1: `Selbst Aufnahme vokal take 01.m4a`
- Take 2: `Selbst Aufnahme Aufgabe zwei Lese Text Nordwind und Sonne take zwei.m4a`

**Root Cause:** Kein iOS-Bug — der Nutzer tippt beim Umbenennen natürlichsprachige Titel statt
des exakten Schemas. `scripts/convert_and_verify.sh` erkennt Abweichungen zwar (Warnung +
Überspringen), aber jede Aufnahme musste bisher manuell nachbenannt werden, bevor die
Konvertierung lief.

**Risiko:** Bei mehr Aufnahmen (oder falls später andere Personen aufnehmen) wird manuelles
Nachbenennen fehleranfällig und skaliert nicht — Kernprinzip aus docs/dashboard_konzept.md
("skalierbar") wird hier unterlaufen.

**Empfehlung (offen):** Entweder (a) das Skript tolerant genug machen, um auch aus
Freitext-Titeln automatisch zu erkennen, welcher Task gemeint ist (Schlüsselwort-Suche nach
"vokal"/"lesetext"/"freisprache" im Dateinamen), oder (b) eine feste Kurzform in Voice Memos
als Vorlage/Kopiervorlage bereitstellen (z.B. iOS-Textersetzung/Shortcut), damit der Nutzer
nicht jedes Mal frei tippen muss. Noch nicht entschieden.

---

## PROZESS-RISIKO-05 — Task-Label und tatsächlicher Aufnahmeinhalt liefen auseinander ✅ KORRIGIERT (Einzelfall), Risiko bleibt

**Symptom:** Take 1 wurde als `task-vokal` benannt/konvertiert, tatsächlich eingesprochen
wurde aber der Nordwind-Lesetext.

**Root Cause:** Menschlicher Fehler beim Betiteln der Aufnahme in Voice Memos, nicht direkt
erkennbar ohne Rückfrage.

**Fix (Einzelfall):** Nutzer hat auf Nachfrage den tatsächlichen Inhalt bestätigt, Datei wurde
umbenannt (`task-lesetext`).

**Risiko, das bleibt:** Falsches Task-Label hätte unbemerkt zu einer ungültigen Jitter/Shimmer-
Interpretation führen können (nur bei Task „vokal" verlässlich, siehe
docs/literatur_review.md). Das Dashboard warnt zwar bei Nicht-Vokal-Tasks (`app.py`), aber nur
wenn das Label korrekt gesetzt ist — bei falschem Label greift die Warnung nicht.

**Empfehlung (offen):** Kein technischer Fix vorgesehen — bleibt ein Prozess-Risiko, das durch
sorgfältiges Betiteln beim Aufnehmen entschärft wird, nicht durch Software.

---

## INFRA-BEFUND-06 — Syncthing-Pairing schlug zunächst zweifach fehl ✅ BEHOBEN

**Symptom 1:** iPhone zeigte „Disconnected", diverse Timeouts/Connection-Refused-Meldungen.
**Root Cause 1:** Globale Discovery/Relay sind auf dem Server bewusst deaktiviert (Datenschutz)
— dadurch funktioniert die Standard-Adresse „dynamic" nicht, das iPhone konnte den Server nicht
finden. **Fix:** Statische Adresse `tcp://<TAILSCALE-IP>:22000` im iPhone-Client hinterlegt.

**Symptom 2:** Danach Server-Log `Connection rejected ... error="unknown device"`.
**Root Cause 2:** iPhone war nur einseitig (auf dem iPhone selbst) als Remote-Device
eingetragen, dem Server aber nicht bekannt/freigegeben.
**Fix:** iPhone-Device-ID per REST-API zum Server hinzugefügt, Ordner `raw-inbox` explizit mit
dieser Device-ID geteilt.

**Verifiziert:** `GET /rest/system/connections` zeigt stabile Verbindung, Nutzer bestätigt
"Up to Date" mit grünem Haken. Volle Doku: homeserver-Repo `services/syncthing/README.md`.

---

## SICHERHEITSVORFALL-07 — Passwort-Weitergabe versucht, Klartext-Passwort in alter Memory gefunden ✅ BEHOBEN

**Symptom:** Bei einer sudo-Passwortsperre hat der Nutzer wiederholt angeboten, das Passwort
im Chat zu teilen bzw. es "speichern" zu lassen — musste mehrfach klar abgelehnt werden (feste
Regel, keine Ausnahme). Dabei zusätzlich entdeckt: Eine ältere Memory-Datei
(`project_homeserver_beelink.md`, aus einer früheren Session) enthielt bereits ein
Klartext-Passwort.

**Fix:** Passwort wurde nie verwendet/gespeichert. Alte Memory-Datei bereinigt (Passwort
entfernt, Verweis auf Passwort-Manager stattdessen). Neue Feedback-Memory
(`feedback_keine_passwoerter.md`) angelegt, damit künftige Sessions das nicht wiederholen.

**Kein technischer Bug im Projekt selbst**, aber sicherheitsrelevant genug, um hier
mitzuführen.

---

## BUG-21 — Normbereich-Anzeige zeigte Gauge-Achse statt echter Zonengrenze, Werte weit "im Rahmen" trotzdem als auffällig markiert ✅ BEHOBEN

**Symptom (Nutzer-Feedback 2026-08-16):** Mehrere konkrete Beispiele beim Testen: Voice Breaks
(Anteil) zeigte Normbereich „0–30 %", ein gemessener Wert von 12 % wurde trotzdem als
„auffällig" (rot) gewertet. Shimmer (local) zeigte „0–20 %", 5,2 % wurde als „grenzwertig"
gewertet. CPPS zeigte „0–20 dB", 6,81 dB wurde als „auffällig" (rot) gewertet. DDK-Rate zeigte
„0–8 Hz", 2,2 Hz wurde als „auffällig" gewertet — in allen vier Fällen erschien der jeweilige
Wert dem Nutzer weit innerhalb des angezeigten "Normbereichs" zu liegen.

**Root Cause:** `core/interpretation.py::interpret()` berechnete den angezeigten
"Normbereich"-Text bisher direkt aus `lo`/`hi` der jeweiligen `*_zones()`-Funktion
(`f"{lo:.0f}–{hi:.0f} {unit}"`) — das ist aber nur die GESAMTE GAUGE-ACHSE (0 bis zum
Skalenmaximum), nicht die tatsächliche "gut/im Normbereich"-Zone. Die echte GOOD-Zone ist bei
allen betroffenen Parametern viel enger: Voice Breaks GOOD nur ≤2 %, Shimmer GOOD nur ≤5 %,
CPPS GOOD nur ≥14,45 dB, DDK-Rate GOOD nur ≥5 Hz (siehe core/reference_ranges.py). Die
Verdict-Berechnung (`verdict_for_value()`/`zone_for_value()`) nutzte dagegen schon immer die
korrekten Zonengrenzen — Anzeigetext und tatsächliche Bewertung liefen also strukturell
auseinander, unabhängig vom konkreten Parameter (alle Parameter mit `zones_func`, deren
GOOD-Zone nicht die volle Achse abdeckt, waren betroffen).

**Fix:** Neue Funktion `core/reference_ranges.py::good_range_text()` liest die GOOD-Segmente
direkt aus denselben `zones`-Tupeln, die auch `verdict_for_value()` auswertet, und baut daraus
den Anzeigetext (`"≤5 %"` / `"≥14.45 dB"` / `"140–220 WPM"` je nachdem, ob die GOOD-Zone eine
Achsenkante berührt oder eine mittlere Bande ist). `interpret()` nutzt das jetzt statt der
rohen Achsenwerte — Text und Bewertung können dadurch nicht mehr auseinanderlaufen, weil beide
aus derselben Datenquelle kommen. Wirkt sich auf ALLE Ansichten aus, die `interpret()`/
`build_rows()`/`build_tiles()` nutzen (Modul-Seiten + Gesamtbericht + Reports), da es an der
gemeinsamen Quelle behoben wurde.

**Verifiziert:** Lokales Skript prüft alle vier vom Nutzer genannten Beispiele plus vier
weitere Parameter — angezeigter Normbereich und Status stimmen jetzt für alle überein (z.B.
Shimmer 5,2 % → Anzeige „≤5 %", Status „grenzwertig", korrekt konsistent). Regression über
alle 40 `PARAMETER_INFO`-Einträge mit mehreren Testwerten lief ohne Fehler durch. **Zusätzlich
2026-08-16 direkt im deployten Produktiv-Container erneut bestätigt** (alle vier Beispiele
laufen dort identisch konsistent durch).

**Noch offen (siehe docs/backlog.md P15):** Die zugrunde liegenden Zonengrenzen selbst sind
für einige Parameter weiterhin pragmatische Näherungen/Sekundärquellen statt harter,
primärliteratur-belegter Cutoffs (im Kontext-Text jeweils dokumentiert) — dieser Fix behebt
die DARSTELLUNGS-Inkonsistenz, nicht die grundsätzliche Unsicherheit mancher Schwellenwerte.

---

## BUG-22 — Aufnahme-Start-Piepton verstummte nach der ersten Aufnahme dauerhaft ✅ BEHOBEN

**Symptom (Nutzer-Feedback 2026-08-16):** Der dezente Audio-Piep beim Start einer Aufnahme
(`core/shared.py::recording_start_blip()`, P-Feature vom 2026-08-15) funktionierte laut Nutzer
nur beim allerersten Test (Vokalisation-Modul), bei allen späteren Aufnahmeversuchen —
insbesondere im Vorlesen-Modul — blieb er stumm.

**Root Cause (zwei unabhängige Ursachen, beide behoben):**
1. Der JS-Code trug jeden gesehenen Button-DOM-Knoten dauerhaft in ein `WeakSet` ein und
   spielte den Ton nie wieder für denselben Knoten. `st.audio_input()` scheint aber denselben
   Button-Knoten über mehrere Start/Stop-Zyklen hinweg wiederzuverwenden (nur das
   `aria-label`-Attribut wechselt zwischen "Start"/"Stop") — dadurch war der Ton nach der
   allerersten Aufnahme dieses Widgets für den Rest der Sitzung stumm.
2. Für jeden Ton wurde ein komplett neuer `AudioContext` erzeugt und danach geschlossen.
   Wiederholtes Neu-Erzeugen eines `AudioContext` ohne direkten Klick-Kontext (der
   MutationObserver-Callback läuft asynchron NACH dem Klick, nicht darin) kann von Browsern ab
   dem zweiten Mal als "kein Nutzer-Gesture" gewertet und der Context dauerhaft im
   "suspended"-Zustand belassen werden — eine mögliche zusätzliche/alternative Erklärung für
   das beobachtete Verhalten.

**Fix:** (1) Jeder Button-Knoten trägt jetzt selbst ein "scharf/entschärft"-Flag, das
zurückgesetzt wird, sobald das `aria-label` wieder auf "Start" wechselt — dadurch kann jede
neue Aufnahme wieder auslösen. (2) Ein einziger `AudioContext` wird einmalig erzeugt, dauerhaft
auf `document` gehalten und bei Bedarf per `ctx.resume()` reaktiviert statt bei jedem Ton neu
gebaut und geschlossen.

**Wiring-Check:** `recording_start_blip()` wird identisch (ein Aufruf pro Seite, direkt nach
den Imports) in allen fünf Aufnahme-Seiten aufgerufen — `vokalisation.py`, `vorlesen.py`,
`spontansprache.py`, `ddk.py`, `testdaten.py`. Kein modul-spezifischer Wiring-Unterschied
gefunden; das vom Nutzer beschriebene "nur Vokalisation funktioniert"-Muster passt eher zum
"nur beim ersten Mal insgesamt"-Bug oben (Vokalisation zufällig zuerst getestet) als zu einer
fehlenden Einbindung im Vorlesen-Modul.

**NICHT auditiv verifizierbar** im Sandbox-Browser (kein Mikrofonzugriff) — Code ist seit
2026-08-16 auf dem Produktiv-Container deployt, aber bitte beim nächsten echten Test auf dem
Server bestätigen, dass der Ton jetzt bei jeder Aufnahme (nicht nur der ersten) und in jedem
Modul zuverlässig kommt.

**Nachtrag 2026-08-17: Diese Diagnose war UNVOLLSTÄNDIG.** Nutzer bestätigte beim nächsten
Test: weiterhin nur bei Vokalisation ein Ton. Der tatsächliche Root Cause + Fix steht in
BUG-24.

---

## BUG-24 — Piepton wirklich nur bei der zuerst besuchten Seite: Iframe-Observer stirbt beim Seitenwechsel ✅ BEHOBEN

**Symptom:** Nachtrag zu BUG-22 — auch nach dem dortigen Fix (WeakSet-Bug + AudioContext-
Wiederverwendung) UND einer ersten Härtung (2026-08-16, zusätzlicher `setInterval`-Poll als
Netz zum `MutationObserver`) blieb der Piepton bei Vorlesen/Spontansprache/DDK stumm,
funktionierte laut Nutzer weiterhin nur zuverlässig auf der zuerst besuchten Seite
(Vokalisation).

**Root Cause (gefunden 2026-08-17 per Live-DOM-Inspektion im lokalen Docker-Stack, Browser-
Tool, `document.__nvBlipObserver`-Zustand nach echtem Seitenwechsel geprüft):**
`recording_start_blip()` rendert pro Seite ein eigenes `<iframe>` mit dem Beep-Skript. Der
bisherige "schon installiert"-Schutz (`doc.__nvBlipInstalled`) lag auf dem ÄUSSEREN,
über Seitenwechsel hinweg bestehenden Streamlit-Dokument (Streamlit ist eine Single-Page-App,
`window.parent.document` bleibt dasselbe Objekt) — der eigentliche `MutationObserver`/
`setInterval` lief aber IM IFRAME SELBST. Beim Seitenwechsel zerstört Streamlit das alte
Iframe (das der zuerst besuchten Seite) samt seinem Observer/Timer. Das neue Iframe auf der
neuen Seite sieht `doc.__nvBlipInstalled === true` und registriert deshalb GAR NICHTS Neues.
Ab dem ersten Seitenwechsel lauschte nirgendwo mehr ein lebender Observer — exakt das
gemeldete Muster.

**Fix (`core/shared.py::recording_start_blip()`):** kein dauerhaftes "schon installiert"-Flag
mehr. Stattdessen wird bei JEDEM Iframe-Lauf (Seitenwechsel UND normale Streamlit-Reruns auf
derselben Seite) ein evtl. vorhandener alter (möglicherweise bereits toter) Observer/Timer
zuerst abgemeldet (`disconnect()`/`clearInterval()`, No-Op falls schon tot) und danach ein
frischer, garantiert an DIESES lebende Iframe gebundener installiert.

**Verifiziert OHNE echtes Mikrofon**, per DOM-Simulation im lokalen Docker-Stack: nach echtem
Seitenwechsel (Vokalisation → Vorlesen → Spontansprache) ein `<button aria-label="Stop
recording">` per JS injiziert und geprüft, dass `playBlip()` tatsächlich feuert
(`document.__nvBlipCtx`-AudioContext wird erzeugt bzw. läuft, Button wird korrekt als
"armed" markiert) — auf beiden Seiten nach echter Navigation erfolgreich. **Vom Nutzer im
echten Browser auf allen 4 Modulen gegengetestet und bestätigt (2026-08-17): Piepton kommt
jetzt überall.**

---

## BUG-25 — Proband:innen-Wechsel konnte alte Aufnahme-Ergebnisse unter neuer ID zeigen ✅ BEHOBEN

**Symptom (Nutzer-Verdacht 2026-08-17):** Nach dem Anlegen einer zweiten, neuen Proband:in
(für einen Vorher/Nachher-Vergleich zweier Aufnahme-Sessions) war der "Excel-Report
erstellen"-Button auf dem Gesamtbericht schon verfügbar, obwohl für die neue ID noch nichts
aufgenommen worden war — Verdacht auf dieselbe Fehlerklasse wie frühere "Report zeigt alte
Daten"-Probleme.

**Root Cause:** `core/subject_store.py::bind_subject_to_session()` speicherte `subject_id`/
`subject_age` in `st.session_state`, ließ `st.session_state["module_results"]` (die
eigentlichen Aufnahme-/Analyse-Ergebnisse) dabei aber UNANGETASTET. `views/gesamtbericht.py`
zeigt den Export-Button, sobald `module_results` nicht leer ist — unabhängig davon, ob diese
Ergebnisse tatsächlich zur AKTUELL gebundenen `subject_id` gehören. Der neue "Neue:r
Proband:in"-Verwerfen-Dialog (P J5, 2026-08-16) löscht `module_results` zwar explizit, aber
NICHT jeder Weg zu einer neuen ID lief über diesen Dialog (z.B. direkt über die Start-Tabs
"Neue:r Proband:in"/"Bekannte:r Proband:in fortsetzen") — auf diesen Wegen blieben alte
Ergebnisse potenziell bestehen.

**Gegenprobe am konkreten Fall:** der tatsächlich exportierte PDF-Report zur neuen ID zeigte
plausible, klar UNTERSCHIEDLICHE Werte (nicht dupliziert) — die Daten waren also zum
Export-Zeitpunkt korrekt. Das gemeldete Symptom war vermutlich ein kurzzeitig sichtbarer,
potenziell riskanter Zwischenzustand, kein bereits eingetretener Datenfehler — trotzdem ein
echter, im Code nachvollziehbarer Fehlerpfad, der bei anderer Klickreihenfolge zu echter
Datenvermischung hätte führen können.

**Fix:** `bind_subject_to_session()` bekommt ein Sicherheitsnetz: wird auf eine ANDERE
`subject_id` gebunden als zuvor in `st.session_state` stand, wird `module_results` gelöscht —
unabhängig davon, über welchen der 4 Aufrufwege (`views/start.py` Neu-Tab, Bekannt-Tab,
Bearbeiten-Speichern, `views/testdaten.py`) das passiert. Neuer Parameter `is_rename: bool =
False` schaltet das für den Bearbeiten/Umbenennen-Fall (`core/subject_store.py::
rename_subject()`) gezielt aus, da dort dieselbe Person nur umbenannt wird und ihre Ergebnisse
erhalten bleiben sollen.

**Verifiziert** per gezieltem `AppTest`-Logiktest (3 Fälle: ID-Wechsel löscht
`module_results`, Rename behält sie, erneutes Binden derselben ID behält sie ebenfalls) —
alle drei bestanden. Deployed.

**Zum ebenfalls gemeldeten Zeitstempel-Verdacht**: die Aufnahme-Zeitstempel beider Sessions
(`09:04:58–09:08:01` bzw. `09:10:21–09:13:23`) waren beim Nachprüfen tatsächlich lückenlos
chronologisch — kein Fehler gefunden. Falls beim nächsten Mal wieder ein falscher Zeitstempel
auffällt, bitte den genauen Wert + erwarteten Wert nennen, damit gezielt nachvollzogen werden
kann.

---

## BUG-23 — Docker-Image zog trotz "CPU-only Torch"-Fix noch die komplette NVIDIA/CUDA-Kette mit ✅ BEHOBEN

**Symptom (Nutzer-Auftrag 2026-08-16, "Cleanup-Konzept, unnötige NVIDIA-Pakete löschen"):**
Nach dem ersten arm64-Fix (Torch über PyTorch-CPU-Index installieren, siehe P9-Eintrag oben)
zeigte eine Kontrolle des bereits deployten Server-Images (`pip list | grep nvidia`) trotzdem
13 `nvidia-*-cu12`-Pakete plus `triton` — mehrere GB reine GPU-Bibliotheken auf einem Server
komplett ohne GPU. Der erste Fix hatte das Problem also nur TEILWEISE behoben.

**Root Cause:** `whisperx` verlangt zusätzlich zu `torch` auch `torchaudio`/`torchvision`.
Die wurden vom ersten Fix NICHT mit über das CPU-Index-Repository installiert — nur `torch`
allein. Beim nachfolgenden `pip install -r requirements.txt` löste pip `torchaudio`/
`torchvision` deshalb ganz normal über den STANDARD-PyPI-Index auf, und deren Standard-Wheels
für Linux hängen ihrerseits von den `nvidia-*-cu12`-Paketen ab (PyTorch linkt CUDA seit
einigen Versionen dynamisch über separate pip-Pakete statt es einzubauen) — die komplette
CUDA-Kette kam so durch die Hintertür zurück, obwohl `torch` selbst korrekt CPU-only
installiert war.

**Fix:** `torch`, `torchaudio` UND `torchvision` gemeinsam, mit zu whisperx' eigenen
Anforderungen passenden Versions-Pins (`~=2.8.0`/`~=2.8.0`/`~=0.23.0`), über das
CPU-Index-Repository installieren (`dashboard/Dockerfile`). Per `pip install --dry-run`
vorab gegenverifiziert: liefert ausschließlich CPU-Pakete, kein einziges `nvidia-*` mehr.

**Verifiziert (Server, 2026-08-16):** `pip list | grep -iE 'nvidia|cuda'` im neu gebauten
Image liefert NICHTS mehr. Image-Größe sank von 15,1GB auf 5,22GB. Ein Rest bleibt bewusst
bestehen: `triton` (722,9MB) — das ist KEIN Nachzieh-Effekt wie oben, sondern eine direkte,
nicht-optionale Abhängigkeit von `whisperx` selbst (`pip show triton` → `Required-by:
whisperx`), zieht selbst aber nur reine Python-Pakete nach (kein weiteres CUDA). Bewusst nicht
weiter entfernt — ein `--no-deps`-Patch um eine fremde Bibliothek herum wäre riskanter als die
eingesparte Größe wert. AppTest-Smoke-Test + HTTP 200 nach dem Rebuild bestätigt. Zusätzlich
~42GB an altem, durch die mehreren Fehlversuche angesammeltem Docker-Build-Cache auf dem
Server bereinigt (`docker builder prune`).

**Zusätzlich verifiziert (lokal, Apple Silicon arm64, 2026-08-16)**: kompletter Neubau ohne
Cache (`--no-cache`) erfolgreich, `pip list | grep -iE 'nvidia|cuda'` liefert NICHTS —
arm64 hatte nicht einmal `triton` (dessen Abhängigkeitsmarker schließt arm64 offenbar
automatisch aus, `triton` ist primär für x86-GPU-Setups gedacht). Image-Größe 3,84GB
(vorher, vor diesem Fix: 4,69GB). Bauzeit ca. 14 Minuten (schneller als der allererste
arm64-Build mit 21 Minuten, da keine großen CUDA-Wheels mehr heruntergeladen werden mussten —
die Parselmouth-Kompilierung bleibt der dominante Zeitfaktor). `torch`/`whisperx`/
`parselmouth`/`core.job_queue` alle im fertigen Image funktionsfähig bestätigt. Test-Image
und zugehöriger Build-Cache nach der Verifikation wieder entfernt.

**Lehre für künftige Dependency-Änderungen**: Wenn ein Paket über ein alternatives
Index-Repository installiert wird, um eine bestimmte Variante zu erzwingen (hier: CPU-only),
reicht das NICHT automatisch für Pakete, die DAVON ABHÄNGEN — die müssen explizit im selben
Schritt über dasselbe Repository mitinstalliert werden, sonst kann der nächste `pip install`
die eigentlich vermiedene Variante durch die Hintertür zurückholen. Verifikations-Routine
nach jeder Torch/WhisperX-Änderung: `docker exec <container> pip list | grep -i nvidia`
sollte leer sein.

---

## Offene Punkte (Zusammenfassung, damit nichts vergessen wird)

**Diese Tabelle ist die einzige Wahrheit über den offenen Bestand.** Wer einen Eintrag oben
anlegt oder schließt, pflegt sie hier mit. Stand 2026-08-20 vollständig neu aufgebaut: sie
listete zuvor 3 Punkte, tatsächlich offen waren 11 — ein Tracker, der nicht sagt, was offen
ist, kann nicht abgearbeitet werden (siehe `docs/konzept_zuverlaessigkeit.md`, Ursache C).

### Messwert-Korrektheit — höchste Priorität, weil falsche Zahlen angezeigt werden

| # | Thema | Status |
|---|---|---|
| RANDNOTIZ-17 | Pausen-/Flüssigkeitsmaße | ✅ behoben 2026-08-21 — `pausen_aus_signal()` arbeitet am Signal statt an Wortzeitstempeln. Trennt beim Lesetext deutlich (Flüssigkeit 0,973 vs. 0,794), bei Spontansprache nicht |
| RANDNOTIZ-15 | SNR-Schätzung bei gehaltenen Vokalen | ✅ behoben 2026-08-22 — wird nur noch bei ausreichender Rauschreferenz berechnet, sonst ehrliche Fehlanzeige mit Verweis auf den HNR |
| RANDNOTIZ-18 | DDK-Rate/CV | **Zählfrage beantwortet** (Etappe 2): `n_cycles` = Silben−1, also Silbenrate. **Neuer Befund**: CV hat Eigenstreuung 0,15–0,28 bei perfekt regelmäßiger Eingabe → nicht zur Beurteilung heranziehen |

### Zuverlässigkeit

| # | Thema | Status |
|---|---|---|
| RANDNOTIZ-16 | Transkript-Cache-Pfad + Code-Duplikat | ✅ behoben 2026-08-20 (Etappe 1) |
| RANDNOTIZ-10 | Cache-Dateien gehören `root` | offen, kosmetisch |

### Datenintegrität / Prozess

| # | Thema | Status |
|---|---|---|
| PROZESS-RISIKO-04 | Freitext-Dateinamen aus Sprachmemos | offen; 2026-08-20 erneut eingetreten. Soll über den M4A-Upload in der App entfallen (Etappe 4) |
| PROZESS-RISIKO-05 | Task-Label kann inhaltlich falsch gesetzt werden | offen; bisher nur manuelle Prüfung. Automatische Plausibilitätsprüfung in Etappe 4 vorgesehen |

### Kosmetik / niedrige Priorität

| # | Thema | Status |
|---|---|---|
| RANDNOTIZ-11 | WhisperX glättet Füllwörter weg | offen, Befund statt Bug |
| RANDNOTIZ-12 | `st.audio_input`: kosmetische Fehlermeldung | offen, nicht blockierend |
| RANDNOTIZ-14 | Export-Button-Verdacht trotz BUG-25-Fix | offen, Ursache nicht abschließend geklärt |
| BEFUND-03 | Kosmetische ALAC-Warnung im Skript-Output | offen, rein kosmetisch |

## RANDNOTIZ-18 — Reproduzierbarkeitstest deckt zwei ungeklärte, aber konsistente Auffälligkeiten auf (⚠️ NICHT behoben, NICHT als Bug bestätigt — Beobachtung dokumentiert)

> **Hinweis zur Nummer**: Dieser Eintrag hieß bis 2026-08-20 versehentlich ebenfalls
> RANDNOTIZ-13 — dieselbe Nummer war doppelt vergeben. Umbenannt auf 18; die ältere
> RANDNOTIZ-13 (blockierende Transkription) behält ihre Nummer und ist inzwischen erledigt.

**✅ ZÄHLFRAGE BEANTWORTET 2026-08-20 (Etappe 2, Ground-Truth-Tests).** An konstruierten
Silbenfolgen mit bekannter Silbenzahl und Rate ergab sich durchgehend `n_cycles` = n−1
(20→19, 30→29, 15→14, 40→39). **Gezählt werden die Zwischenräume zwischen Silben.**
`ddk_rate_hz` ist damit eine **Silbenrate**, keine „pa-ta-ka“-Gruppenrate — die Ambiguität ist
aufgelöst. Die Erkennung ist bis mindestens 7 Silben/s zuverlässig; die niedrigen Werte an
echten Aufnahmen (Kontrolle 3,47 Hz) sind daher vermutlich echt und kein Zählfehler.

**NEUER BEFUND — der Variationskoeffizient hat eine Eigenstreuung.** Bei exakt gleichmäßig
konstruierten Silben liefert `cycle_interval_cv` **0,15–0,28** statt ~0. Er misst damit
überwiegend die Streuung der eigenen Erkennung, nicht die Regelmäßigkeit des Sprechens. Das
erklärt, warum er im iPhone-Paar-Durchlauf nichts unterschied (0,41 gesund vs. 0,40
mittelgradig-schwer simuliert): der echte Unterschied liegt unter der Eigenstreuung des
Verfahrens. **Konsequenz: DDK-Regelmäßigkeit vorerst nicht zur Beurteilung heranziehen.**

**Dokumentierte Grenze**: bei digitaler Stille (kein Rauschteppich) findet die Erkennung
**null** Zyklen — das Intensitätstal ist dann ein spitzes V statt eines Plateaus, die gemessene
Verschlussdauer wird 0 und der Plausibilitätsfilter (0,01–0,3 s) verwirft alle Kandidaten.
Betrifft nur synthetisches oder geschnittenes Material. Beide Befunde als Tests festgehalten.

**Kontext:** Zweiter "Normalbefund" (NV-Z8YW, 2026-08-17) desselben Nutzers, andere
Lesetext-Variante, zum Test der Reproduzierbarkeit gegen den ersten Normalbefund (NV-BFU8).
Die meisten Parameter reproduzierten sich gut (Jitter, F0-Tremor, Sprechrate Vorlesen,
DDK-Rate selbst). Zwei Muster sind in BEIDEN unabhängigen "gesunden" Sessions reproduzierbar
"auffällig" — ungewöhnlich für echte Normalbefunde, daher dokumentationswürdig.

**1) CPPS bei Fließsprache (Vorlesen/Spontansprache) ~5,6-6,7dB, beide Male "auffällig".**
Kein Cutoff-Fehler: der Fließsprache-spezifische, literaturbasierte Cutoff (9,33dB statt
14,45dB) ist in `core/reference_ranges.py::cpps_zones()` UND im User-facing Kontext-Text
(`core/interpretation.py`, Parameter `cpps_db`) bereits korrekt hinterlegt. Die gemessenen
Werte liegen aber selbst UNTER diesem lockereren Cutoff — reproduzierbar, kein Einzelausreißer.
Offene Frage: echte Stimmqualitäts-Eigenschaft dieses Sprechers bei Fließsprache, oder ein
Unterschied zwischen unserer CPPS-Berechnung (deutsche Lesetexte/Spontansprache) und der
Referenzstudie (Rainbow-Passage, Englisch)? Nicht geklärt, nur dokumentiert.

**2) DDK-Rate "gemischt" (pa-ta-ka) ~1,84-1,92 Hz, beide Male "auffällig"** (Cutoff ≥5Hz aus
`ddk_rate_zones()`, Literatur nennt 6,57 Silben/s (SD 0,84) fuer SMR bei Gesunden).
`core/audio.py::ddk_rate_features()` zaehlt einzelne Verschlusslaute (Taeler in der
Intensitaetskontur) als "Zyklen" -- bei korrekter Einzellaut-Erkennung waere das Ergebnis
direkt in Silben/Sekunde und mit der Literatur vergleichbar. Reproduzierbare ~1,9 Hz liegt
verdaechtig nah an einer "kompletter pa-ta-ka-Dreiklang pro Sekunde"-Rate (was bei ~5,7
Einzellauten/Sekunde umgerechnet WIEDER im Normbereich läge) statt einer echten
Einzellaut-Rate. **Hypothese, NICHT verifiziert**: die Verschluss-Erkennung koennte bei
schnell aufeinanderfolgenden UNTERSCHIEDLICHEN Konsonanten (p→t→k) pro Dreiklang nur EINEN
statt DREI Taeler finden, waehrend sie bei einzelsilbiger Wiederholung (pa-pa-pa, wo dieselbe
Erkennung urspruenglich kalibriert wurde) zuverlaessiger 3 separate Taeler pro Sekunde findet.

**Bewusst NICHT als Bug gefixt:** `ddk_rate_features()` teilt sich die Verschluss-Erkennung mit
`articulation_features()` und ist laut eigenem Docstring "an gesunden Aufnahmen kalibriert,
bewusst unangetastet gelassen" -- passend zur allgemeinen Projekt-Vorsichtsregel bei bereits
verifizierter Signal-Erkennung. Eine Aenderung braucht echte Audio-Inspektion (zaehlt der
Algorithmus bei einer bekannten "pa-ta-ka"-Aufnahme wirklich nur 1-2 statt 3 Taeler pro
Dreiklang?), nicht nur eine Report-Zahlen-Analyse. **Nächster Schritt**: bei Gelegenheit eine
DDK-Aufnahme mit bekannter, bewusst langsam gezaehlter Wiederholungszahl (z.B. "10x pa-ta-ka
in 5 Sekunden nachzaehlen") aufnehmen und `cycle_times`/Anzahl der erkannten Zyklen manuell
gegenpruefen.

---

## RANDNOTIZ-14 — Export-Button-Verdacht (BUG-25) trotz Fix ein weiteres Mal beobachtet (⚠️ Ursache nicht abschließend geklärt)

**Kontext:** Nutzer berichtete am 2026-08-17 ein drittes Mal (nach dem BUG-25-Fix, verifiziert
live auf dem Server vorhanden) denselben Eindruck: nach dem Anlegen einer neuen Proband:in
wirkte der "Excel-Report erstellen"-Button, als sei er schon vorher da gewesen.

**Gegenprobe:** der tatsächlich exportierte Report (NV-VAE5) zeigt erneut plausible, klar von
den vorherigen Sessions unterscheidbare Werte, keine Duplikate — wie schon beim ersten
gemeldeten Fall. Die Zeitstempel sind lückenlos chronologisch zur vorherigen Session (NV-Z8YW
endete 10:02 UTC, NV-VAE5 begann 10:04 UTC).

**Aktuelle Einschätzung**: der BUG-25-Fix (`bind_subject_to_session()` löscht `module_results`
bei ID-Wechsel) ist nachweislich im Server-Container vorhanden (per `docker exec grep`
geprüft). Da die exportierten Daten beide Male nach dem gemeldeten Verdacht korrekt waren,
liegt der Verdacht nahe, dass es sich um einen rein KOSMETISCHEN Render-Zeitversatz handelt
(kurzes Nachwirken der alten Seite im Browser, bevor Streamlit den Rerun nach dem
Proband:innen-Wechsel vollständig abgeschlossen hat) -- NICHT um echte Datenvermischung.
**Nicht abschließend bewiesen** -- dafür müsste das Verhalten live im Browser mit
Developer-Tools (Netzwerk-Tab/Timing) beobachtet werden, was bisher nicht gemacht wurde.

**Nächster Schritt (laut Nutzer nicht dringend, "irgendwann bereinigen")**: beim nächsten Mal,
wenn der Effekt auftritt, VOR dem Klick auf "Export" einmal die Seite manuell neu laden und
prüfen, ob der Button dann verschwindet (Beleg für reinen Render-Zeitversatz) oder bestehen
bleibt (Beleg für einen noch nicht gefundenen echten State-Bug).

---

## RANDNOTIZ-15 — SNR-Schätzung (`recording_quality_features()`) ungeeignet für gehaltene Vokale ✅ BEHOBEN

**Kontext:** Beim Bewerten externer SVD-Referenzdateien (Parkinson/ALS/Bulbärparalyse, alle
gehaltene Vokale /a/) fiel auf, dass ALLE Dateien einen sehr niedrigen "SNR"-Wert zeigten
(1,2–5,4 dB) — verdächtig konsistent über 5 verschiedene Fälle, unterschiedliche Diagnosen,
unterschiedliche Aufnahmejahre hinweg.

**Root Cause gefunden**: `core/audio.py::recording_quality_features()` berechnet die
"SNR"-Schätzung als 90.–10. Perzentil der Fenster-Lautstärke (Naeherung fuer "lauter Sprach-
Anteil minus leiser Rausch-Anteil", siehe eigener Docstring — bewusst als grobe Heuristik
gekennzeichnet, kein echtes messtechnisches SNR). Das ist eine **Lautstärke-Dynamikspannen-
Schätzung**, keine echte Rauschboden-Referenz. Ein gehaltener Vokal SOLL laut Aufgabenstellung
eine MOEGLICHST KONSTANTE Lautstaerke haben — die Dynamikspanne ist bei einem gut gehaltenen
Vokal also von Natur aus klein, unabhaengig von der tatsaechlichen Aufnahmequalitaet.

**Verifiziert per synthetischem Gegenbeweis**: ein technisch PERFEKTER, rauschfreier
synthetischer gehaltener Vokal (konstante Lautstaerke, nur minimales realistisches
Grundrauschen) bekommt von unserer eigenen Formel nur **0,2dB "SNR"** — obwohl er technisch
exzellent ist. Das beweist: die Metrik ist fuer gehaltene Vokale (Vokalisation-Modul) NICHT
aussagekraeftig, funktioniert aber vermutlich sinnvoll fuer Woerter/Saetze/Spontansprache (wo
echte Lautstaerke-Kontraste zwischen Sprache und Pausen/leisen Konsonanten natuerlich
vorkommen).

**NICHT behoben** — betrifft die Kachel "SNR (geschätzt)" in `core/shared.py::quality_tiles()`,
die aktuell in ALLEN 4 Modulen inkl. Vokalisation dieselbe Formel nutzt. Moegliche Fixes fuer
spaeter (noch nicht entschieden/umgesetzt):
1. Fuer Vokalisation eine ECHTE Rauschboden-Referenz nutzen (z.B. die ersten/letzten ~100ms vor
   Stimmeinsatz, falls vorhanden) statt Perzentil-Spanne.
2. Den Kontext-Text der SNR-Kachel um einen Hinweis ergaenzen ("bei gehaltenen Vokalen mit
   Vorsicht interpretieren, niedrige Werte koennen auch stabile Phonation bedeuten").
3. Die Kachel im Vokalisation-Modul ausblenden/anders labeln.

**✅ QUANTITATIV BESTÄTIGT 2026-08-20 (Etappe 2).** Derselbe konstruierte Rauschabstand von
25 dB, einmal auf einen gehaltenen Vokal und einmal auf Sprache mit Pausen gelegt: Sprache
**27,3 dB** (korrekt), gehaltener Vokal **1,0 dB** (24 dB daneben). Der Mangel ist damit nicht
mehr nur plausibel, sondern beziffert. Beide Fälle als Tests festgehalten, der Vokal-Fall als
`xfail(strict=True)`.

**✅ BEHOBEN 2026-08-22.** Die entscheidende Einsicht kam beim Bauen: das Verfahren ist
**nicht per se falsch**, es braucht nur einen leisen Abschnitt, in dem das 10. Perzentil landen
kann. Ein Gegentest mit realistisch aufgebauten Aufnahmen (Rand-Stille vorhanden) zeigte, dass
die alte Formel dort den konstruierten Rauschabstand durchaus trifft — bei 25 dB kamen 25,5 dB
heraus. Die eigenen Vokalaufnahmen enthalten aber nur **0,09–0,42 s** leisen Abschnitt,
Sprechaufgaben derselben Sitzung dagegen 4,2–10,4 s. Ohne Referenz misst die Formel die
fehlende Lautstärke-Dynamik statt des Rauschens.

**Ein Zwischenweg wurde verworfen**: eine echte, stille-referenzierte SNR-Berechnung (Praats
Stille-Erkennung, Rauschleistung aus den stillen Abschnitten) traf an konstruierten Signalen
zwar exakt, war an den echten Vokalaufnahmen aber unbrauchbar instabil — 29,2 dB und 50,1 dB
für zwei Takes desselben Vokals derselben Person, weil die Referenz nur ~0,1 s lang ist. Ein
instabiler Ersatz wäre keine Verbesserung gewesen, nur ein anderer Fehler.

**Umgesetzt wurde deshalb die ehrliche Fehlanzeige**: `recording_quality_features()` berechnet
den SNR nur noch, wenn mindestens `MIN_RAUSCHREFERENZ_S` (0,5 s) an leisen Fenstern vorliegt.
Sonst `snr_estimate_db = None` plus Begründung in `snr_unavailable_reason`, die in der Kachel
angezeigt wird und auf den HNR verweist. Das Kriterium fragt bewusst nach einer Eigenschaft der
**Aufnahme**, nicht nach dem Aufgabentyp: eine Vokalaufnahme mit ordentlicher Anlauf-/
Schlussstille bekommt sehr wohl einen Wert.

**Die Marge von 15 dB ist empirisch bestimmt**, nicht geraten — sie ist der einzige Wert, der
drei Anforderungen gleichzeitig erfüllt (geprüft an 16 eigenen Aufnahmen plus konstruierten
Signalen):

| Marge | Problem |
|---|---|
| 20–25 dB | findet bei verrauschtem Signal gar keine Referenz — ausgerechnet dort, wo der Wert am wichtigsten wäre |
| 10–12 dB | eine echte Vokalaufnahme kam fälschlich auf 3,96 s bzw. 1,05 s Referenz |
| **15 dB** | trennt sauber: Vokale 0,09–0,42 s, Sprech-/DDK-Aufgaben 4,17–10,41 s |

**Praktische Wirkung**: Der SNR-Wert speist die Gesamtbewertung im Qualitäts-Block. Vorher löste
damit **jede einwandfreie Vokalaufnahme** fälschlich die Empfehlung „Aufnahme wiederholen" aus.
Jetzt steht dort „nicht bestimmbar" in neutraler Zone, und der HNR — für genau diese Aufnahmen
17,5–28,3 dB — belegt, dass sie in Ordnung sind. Werte für Sprechaufgaben bleiben unverändert
(30,0–39,6 dB wie zuvor).

`FEATURE_SCHEMA_VERSION` auf 1.2.0 erhöht.

**Fund entstand als Nebenprodukt** der externen Referenzdaten-Bewertung (siehe
`docs/externe_testdaten.md`), nicht durch gezielte Suche danach.

---

## RANDNOTIZ-16 — `transcript_cache_path()` schreibt neben die Audiodatei und stürzt auf `/data` ab (read-only) ✅ BEHOBEN

**Symptom:** Beim Transkribieren einer Aufnahme aus dem Rohdaten-Korpus
(`/data/IPH-KTRL-01/...`) bricht der Lauf ab:

```
OSError: [Errno 30] Read-only file system:
'/data/IPH-KTRL-01/2026-08-20_1909_task-lesetext_take1.transcript.json'
```

**Ursache:** `core/transcription.py::transcript_cache_path()` legt den Cache direkt neben die
Audiodatei (`os.path.splitext(recording_path)[0] + ".transcript.json"`). `/data` ist laut
`docker-compose.yml` bewusst **read-only** gemountet („das Dashboard liest nur, es schreibt/
löscht keine Rohdaten"). Für Uploads unter `/derived/_uploads/` funktioniert das, für den
eigentlichen Korpus nicht.

**Zusätzlich — die Zentralisierung ist unvollständig:** Der Docstring über der Funktion sagt
ausdrücklich, sie sei zentral, „damit views/*.py UND worker.py garantiert denselben Pfad
lesen/schreiben". Tatsächlich hat `views/testdaten.py` weiterhin eine **eigene, abweichende**
Implementierung (`_transcript_cache_path()`), die nach `/derived/<patient_id>/` schreibt — also
genau dorthin, wo es auch für `/data`-Dateien funktioniert. Es existieren damit zwei
konkurrierende Pfad-Formeln; die dokumentierte Absicht ist verletzt, und je nach Aufrufweg
landet der Cache an unterschiedlichen Orten oder gar nicht.

**Auswirkung heute:** begrenzt, weil der Worker praktisch nur Upload-Pfade verarbeitet und
`testdaten.py` seine eigene (funktionierende) Variante nutzt. Sobald aber ein Job für eine
Korpus-Datei über `worker.py` läuft, schlägt er fehl.

**✅ BEHOBEN 2026-08-20 (Etappe 1, `docs/konzept_zuverlaessigkeit.md`):**

- `transcript_cache_path()` nutzt jetzt einheitlich `<derived>/<ordnername>/<datei>.transcript.json`
  — dieselbe Formel, die `views/testdaten.py` schon immer verwendet hat. Für Uploads unter
  `/derived/_uploads/` ergibt sie unverändert denselben Pfad, **bestehende Caches bleiben also
  gültig**; nur für `/data`-Dateien wandert der Ort von „unschreibbar" nach „schreibbar". Die
  befürchtete Cache-Invalidierung tritt damit nicht ein.
- Die Duplikat-Implementierung in `views/testdaten.py` ist entfernt; beide Aufrufwege gehen
  über dieselbe Funktion.
- `save_transcript_cache()` schreibt **atomar** (temporäre Datei + `os.replace`) und gibt
  `True`/`False` zurück, statt zu werfen.
- `worker.py` ruft jetzt **erst** `mark_done()` und **danach** den Cache auf. Damit kann ein
  Schreibfehler eine fertig berechnete Transkription nicht mehr vernichten — der Kern des
  Problems: die teure Arbeit war erbracht und wurde weggeworfen, weil die Beschleunigung
  fehlschlug.

**Fund entstand als Nebenprodukt** der WER/CER-Auswertung des iPhone-Paar-Durchlaufs
(siehe `docs/externe_testdaten.md`), nicht durch gezielte Suche.

---

## RANDNOTIZ-17 — Pausen-/Flüssigkeitsmaße reagieren gar nicht (fluency_score 1,00 in allen Aufnahmen) ⚠️ OFFEN — Ursache seit 2026-08-20 BEWIESEN, Fix ausstehend

**Beobachtung:** Im iPhone-Paar-Durchlauf (Kontrolle vs. mittelgradig-schwer simulierte
Dysarthrie, je Lesetext + Spontansprache) liefern die Pausenmaße in **allen vier** Aufnahmen
exakt dieselben Werte:

```
pause_count: 0    micro_pause_count: 0    macro_pause_count: 0
total_pause_time_s: 0.00                  fluency_score: 1.00
```

Das ist nicht plausibel. Ein 15-sekündiger Lesetext mit Komma enthält praktisch sicher Pausen,
und eine als „mittelgradig bis schwer" simulierte Dysarthrie, die die Sprechrate von 149 auf
94 WPM drückt und die Wortdauer von 0,33 s auf 0,56 s fast verdoppelt, sollte sich in
irgendeiner Form auch im Pausenverhalten zeigen.

**Verdacht (nicht verifiziert):** `core/speech_metrics.py` leitet Pausen aus den Lücken
zwischen aufeinanderfolgenden WhisperX-Wortzeitstempeln ab (Schwelle
`DEFAULT_PAUSE_THRESHOLD_S = 0.25`). WhisperX' Forced Alignment dehnt Wortgrenzen jedoch
tendenziell so, dass sie aneinander anschließen — die Lücken werden dadurch systematisch
~0, unabhängig davon, ob real eine Sprechpause vorliegt. Die Pausenmaße würden dann nicht die
Sprechweise messen, sondern ein Artefakt des Alignment-Verfahrens.

**Konsequenz für die Interpretation:** `fluency_score`, `pause_count`, `total_pause_time_s`
und die Mikro-/Makropausen-Aufteilung sollten vorerst **nicht** als Unterscheidungsmerkmale
herangezogen werden, solange nicht geklärt ist, ob sie überhaupt reagieren.

**✅ URSACHE BEWIESEN 2026-08-20 (Etappe 2, Ground-Truth-Tests).** Der Prüfschritt wurde
durchgeführt — nicht über eine Aufnahme, sondern direkter: `compute_speech_metrics()` wurde mit
einer konstruierten Wortliste gefüttert, die exakt drei Lücken von je 2 s enthält.

| Eingabe | `pause_count` | `fluency_score` |
|---|---|---|
| Wortliste mit 3 konstruierten Lücken à 2 s | **3** (korrekt, `total_pause_time_s` = 6,00 s) | 0,333 |
| Lückenlose Wortliste (das WhisperX-Muster) | **0** | 1,00 |

**Die Funktion rechnet also richtig.** Der Fehler liegt ausschließlich in ihrer EINGABE: das
Forced Alignment von WhisperX dehnt die Wortgrenzen aneinander, sodass die abgeleiteten Lücken
systematisch null werden — unabhängig davon, ob tatsächlich pausiert wurde. Damit ist die
Hypothese bestätigt und zugleich eingegrenzt: `core/speech_metrics.py` braucht **keine**
Änderung.

**Fix-Richtung (noch nicht umgesetzt):** Pausen energiebasiert direkt aus dem Audiosignal
bestimmen statt aus Wortzeitstempeln. Beide Tests stehen bereits in
`tests/test_bekannte_schwaechen.py`; der geforderte Zielzustand ist dort als
`xfail(strict=True)` formuliert und wird automatisch rot, sobald eine Funktion
`core.audio.pausen_aus_signal()` existiert und die drei konstruierten Stillen findet.

**Fund entstand als Nebenprodukt** des iPhone-Paar-Durchlaufs, nicht durch gezielte Suche.

---

## RANDNOTIZ-19 — Transkription bleibt für immer hängen, wenn der Worker neu startet ✅ BEHOBEN

**Symptom (Nutzer, lokale Umgebung 2026-08-23):** Beim Vorlesen erst eine kurze Fehlermeldung,
beim zweiten Klick „transkribiert im Hintergrund", aber die Prozentzahl bewegte sich nicht;
später startete es stark verzögert und lief doch noch durch. Bei der Spontansprache blieb die
Anzeige bei 8 % stehen und bewegte sich nicht mehr.

**Ursache:** Der Worker-Prozess startete mitten in der Verarbeitung neu (`RestartCount: 1`).
Der Job blieb dadurch auf `status: running` stehen — und `list_pending_jobs()` liefert
ausschließlich Jobs mit `status: pending`. Der neu gestartete Worker sah ihn also nie wieder an.
Die Oberfläche zeigte einen Fortschrittsbalken, der sich nie mehr bewegen konnte.

**Warum der Heartbeat aus Etappe 1 hier nicht half:** Er beantwortet die Frage „läuft der Worker
gerade?". Nach dem Neustart lautet die Antwort korrekt „ja" — `worker_alive()` ist True, die
Oberfläche sieht keinen Grund für eine Warnung. Abgedeckt war „Worker ist tot", nicht **„Worker
war tot und ist zurück"**. Eine echte Lücke im eigenen Fix.

**Wie lange unbemerkt:** In den Jobdateien fand sich ein solcher Waisenjob vom **2026-08-16** —
sieben Tage alt, `running`, `progress: 60`.

**Fix:** `core/job_queue.py::reclaim_stale_jobs()`, aufgerufen beim Worker-Start. Grundlage ist
eine explizite Annahme: es gibt genau EINEN Worker-Prozess (ein Container), also kann beim Start
dieses Prozesses kein Job legitim `running` sein — wer ihn bearbeitet hätte, existiert nicht
mehr. Solche Jobs werden auf `pending` zurückgesetzt und normal erneut bearbeitet.

**Schutz gegen Endlosschleife:** Nach `MAX_RECLAIMS` (2) Versuchen wird der Job stattdessen als
Fehler markiert, mit einem Hinweis auf zu wenig Arbeitsspeicher. Ohne diese Grenze entstünde bei
einer Datei, die den Worker reproduzierbar zu Fall bringt: Absturz → Neustart → derselbe Job →
Absturz, und die/der Nutzende bekäme nie eine Fehlermeldung zu sehen.

**Verifiziert an den echten hängengebliebenen Jobs**: beide wurden beim Worker-Start
zurückgeholt (`reclaim_count: 1`) und liefen vollständig durch — auch der sieben Tage alte.
Vier Tests in `tests/test_job_queue.py`, darunter die Endlosschleifen-Sicherung.

**Offen bleibt die Frage, WARUM der Worker neu startete.** Exit-Code 0, kein OOM-Kill laut
Docker. Auf dem lokalen Rechner steht Docker nur begrenzt Speicher zur Verfügung, WhisperX
`large-v3` ist dafür grenzwertig dimensioniert. Der Fix macht das Symptom folgenlos, beseitigt
aber nicht die Ursache.

---

## RANDNOTIZ-20 — Versteckte Dateien im Datenordner ließen die Testdaten-Seite abstürzen ✅ BEHOBEN

**Symptom:** Nach dem Kopieren eines Datenordners von macOS auf die lokale Instanz stürzte die
Testdaten-Seite komplett ab: `Error opening '/data/.../._1999-02-17_0000_task-lesetext_take1.wav':
Format not recognised.`

**Ursache:** macOS-`tar` legt zu jeder Datei eine AppleDouble-Metadatei `._name.wav` an. Die
endet auf `.wav`, ist aber kein Audio. `list_recordings()` nahm sie auf, `soundfile` warf beim
Öffnen — und die ganze Seite ging mit, statt die eine Datei zu überspringen.

**Fix:** `list_recordings()` überspringt alles, was mit einem Punkt beginnt. Betrifft genauso
`.DS_Store`-artige Reste. Mit Test.

**Einordnung:** Kein exotischer Fall — er trifft jeden, der Daten von Hand einspielt statt über
`scripts/convert_and_verify.sh`.

---

## RANDNOTIZ-21 — CPPS wird bei Fließsprache mit dem Vokal-Cutoff bewertet ✅ BEHOBEN

**Beobachtung (Nutzer, 2026-08-23):** CPPS ist „relativ oft auffällig, weil sie doch unter
diesen vierzehn Dezibel liegt" — besonders in der Spontansprache.

**Bestätigt, und die Ursache stand schon im Code.** `core/reference_ranges.py::cpps_zones()`
nutzt den Cutoff **14,45 dB**, der für den **gehaltenen Vokal** gilt. Der eigene Docstring
benennt den Konflikt bereits ausdrücklich:

> Dieselbe Quelle nennt für Fließsprache (Rainbow Passage, Praat) einen NIEDRIGEREN Cutoff von
> 9,33 dB — CPPS bei gehaltenem Vokal liegt systematisch höher als bei Fließsprache. […] Bei
> Fließsprache fällt der Wert dadurch systematisch „strenger" aus als literaturbasiert
> gerechtfertigt.

Konkret: Werte zwischen **9,33 und 14,45 dB** werden als „grenzwertig" angezeigt, obwohl sie
bei Fließsprache literaturbasiert **unauffällig** sind. Genau dieses Band trifft die
Spontansprache-Aufnahmen.

**Einordnung:** Kein Rechenfehler — die Berechnung stimmt, die Zone passt nicht zur Aufgabe.
Derselbe Fehlertyp wie RANDNOTIZ-15 (SNR bei gehaltenen Vokalen): eine Referenz, die für einen
Aufgabentyp gilt, wird auf alle angewandt. Der Vorbehalt war dokumentiert, aber die Anzeige
richtete sich nicht danach — und ein Vorbehalt im Docstring hilft niemandem, der auf eine
orange Kachel schaut.

**✅ BEHOBEN 2026-08-24 — aber anders als zunächst geplant.** Der naheliegende Fix wäre
gewesen, für Fließsprache den publizierten Cutoff 9,33 dB zu nehmen. Beim Nachmessen an den
eigenen Aufnahmen zeigte sich: **das hätte nicht gereicht.** Auch gegen 9,33 dB lagen die
gesunden Fließsprache-Aufnahmen durchgehend darunter (Lesetext 7,46 dB, Spontansprache 6,14 dB).

**Zwei getrennte Ursachen, beide gefunden:**

**1. Stille verunreinigte den Wert.** CPPS wurde über die GESAMTE Datei gemittelt, Sprechpausen
eingeschlossen. In der Stille gibt es keine Periodizität und damit keinen cepstralen Gipfel —
der Mittelwert wurde nach unten gezogen, umso stärker, je mehr Pausen die Aufgabe enthält:

| Aufgabe | Stille-Anteil | Korrektur |
|---|---|---|
| gehaltener Vokal | 1–2 % | +0,03 bis +0,12 dB |
| Lesetext | 15–28 % | +0,76 bis +2,24 dB |
| Spontansprache | 30–32 % | +1,47 bis +2,66 dB |
| DDK | 44–49 % | +1,06 bis +1,57 dB |

Dieselbe Fehlermechanik wie bei RANDNOTIZ-15 (SNR) und RANDNOTIZ-17 (Pausen): Stille
verunreinigt einen Kennwert, der nur für Phonation gedacht ist. `cpp_features()` schneidet die
Pausen jetzt heraus (`_nur_sprechabschnitte()`, dieselbe Praat-Stille-Erkennung wie bei den
Pausenmaßen). **Wichtig: beim gehaltenen Vokal ändert sich praktisch nichts — die dort
kalibrierte Literaturschwelle bleibt gültig.**

**2. Auch der Fließsprache-Cutoff ist nicht übertragbar.** Nach der Pausenbereinigung liegt die
gesunde Lesetext-Aufnahme bei 8,07 dB, die Spontansprache bei 7,50 dB — weiterhin unter 9,33 dB.
Der eigene Docstring der Berechnung warnte bereits generell davor, CPPS-Zahlen aus anderen Tools
ungeprüft zu übernehmen („stark parameterabhängig").

**Dazu ein Befund, der die Verwendung bei Fließsprache grundsätzlich infrage stellt**: Im
einzigen vorliegenden Paarvergleich lief CPPS in die **falsche Richtung** — die simulierte
Dysarthrie erreichte 11,05 dB (Lesetext) und 11,84 dB (Spontansprache) gegenüber 8,07 und
7,50 dB bei der gesunden Kontrolle, also scheinbar bessere Stimmwerte. Plausible Erklärung:
langsameres, gedehnteres Sprechen enthält mehr gehaltene Phonation. CPPS ist bei Fließsprache
damit von der Sprechgeschwindigkeit überlagert.

**Umgesetzt wurde deshalb**: Der Normbereich gilt **nur beim gehaltenen Vokal**. Bei
Fließsprache wird der Wert angezeigt, aber ohne Ampel und mit Begründung („kein Normbereich bei
fließender Sprache — Cutoff gilt nur für gehaltenen Vokal"). Keinen Normbereich zu behaupten ist
besser, als einen falschen anzuzeigen.

**Mechanik:** neues optionales Feld `zones_nur_bei_aufgabe` in `PARAMETER_INFO`, plus ein
`aufgabe`-Kontext, der durch `interpret()`/`build_rows()`/`build_tiles()`/
`build_glossary_entries()` gereicht wird. Ohne angegebenen Kontext gilt bewusst KEIN
Normbereich — im Zweifel lieber keine Einordnung als eine falsche.

**Wirkung an den echten Aufnahmen:**

| Aufnahme | vorher | jetzt | Status vorher | Status jetzt |
|---|---|---|---|---|
| gesund, Vokal | 17,87 | 18,09 | im Normbereich | im Normbereich |
| gesund, Lesetext | 7,46 | 8,07 | **auffällig** | kein Normwert |
| gesund, Spontansprache | 6,14 | 7,50 | **auffällig** | kein Normwert |
| gesund, DDK | 4,99 | 6,01 | **auffällig** | kein Normwert |

`FEATURE_SCHEMA_VERSION` auf 1.3.0.

---

## RANDNOTIZ-22 — DDK-Rate: Zählung validiert, Wert ist echt; „DDK einzeln" ist als Einzelrate ungeeignet

**Beobachtung (Nutzer, 2026-08-23):** DDK-Rate „häufig auffällig, zu niedrig und selten über
fünf Hertz".

**Validierung der Zählung (2026-08-23):** an konstruierten Silbenfolgen geprüft, ob die
Erkennung bei realistischer Koartikulation Silben verliert — die naheliegende Erklärung für zu
niedrige Raten.

| Prüfung | Ergebnis |
|---|---|
| Lückenanteil 5 % bis 70 % (30 Silben @ 6 Hz) | **29/29 erkannt, durchgehend korrekt** |
| Sprechrate 3, 4, 5, 6, 7 Silben/s | **29/29 erkannt, durchgehend korrekt** |
| Verdünnung durch Anlauf-/Schlussstille (echte Aufnahmen) | vernachlässigbar, ~2 % (3,47 → 3,55) |

**Die Zählung ist also nicht das Problem — die gemessenen ~3,5 Silben/s sind real.** Ob die
Person tatsächlich langsamer ist als die Literaturreferenz (SMR im Mittel 6,57 Silben/s) oder
ob die Referenz nicht übertragbar ist, lässt sich aus den Daten nicht entscheiden. Die
Literaturwerte stammen aus instruierten Maximaltempo-Aufgaben mit geschulter Anleitung.

**Entscheidender Test, den nur der Nutzer durchführen kann:** eine bewusst maximal schnelle
„pa-ta-ka"-Aufnahme. Zeigt die Messung dann 6+ Silben/s, ist alles in Ordnung und die
bisherigen Aufnahmen waren schlicht nicht am Tempolimit. Bleibt sie bei ~3,5, liegt es doch an
der Messung.

**Eigenständiger Befund — „DDK einzeln" liefert keine gültige Rate.** Die Aufgabe nimmt
„pa-pa-pa…", „ta-ta-ta…" und „ka-ka-ka…" mitsamt den Pausen dazwischen in EINER Datei auf. Eine
einzelne Rate über die Gesamtdauer mischt drei Teilaufgaben und zwei Pausen — sie ist mit
keinem Literaturwert vergleichbar (die gelten je einzelner AMR-Sequenz). Gemessen wurden 2,64
bzw. 1,78 Silben/s, was den Effekt zeigt. **Für diese Teilaufgabe sollte entweder keine Rate
angezeigt werden oder die drei Sequenzen müssten getrennt ausgewertet werden.**

---

## RANDNOTIZ-23 — Transkription auf der Testdaten-Seite „hängt bei 90 %" ✅ URSACHE BEHOBEN, Folgepunkt offen

**Symptom (Nutzer, lokal 2026-10-07):** Transkription einer Probedatei (SVD-Parkinson-Satz,
2,3 s) über die Testdaten-Seite gestartet. Die Fortschrittsanzeige bleibt bei 90 % stehen, es
entsteht kein Transkript.

**Zwei Dinge dahinter, keins davon ein Hänger:**

**1. Die 90 % sind Absicht.** `core/shared.py::transcribe_with_progress()` deckelt die
Schätzung bei `min(frac, 0.9)` — ausdrücklich, um keinen falschen „100 %, läuft aber noch"-
Eindruck zu erzeugen. Bei einer 2,3-s-Datei ist die geschätzte Gesamtdauer wenige Sekunden,
der Balken steht also nach Sekunden bei 90 % und bleibt dort, solange die echte Arbeit läuft.
Die Anzeige war korrekt, nur nicht aussagekräftig.

**2. Die echte Arbeit war ein 2,9-GB-Download.** Der **Dashboard**-Container hatte den
Modell-Cache nicht als Volume gemountet, der Worker schon:

```
dashboard: /data /derived
worker:    /data /derived /root/.cache   <- whisperx-models
```

Nachgewiesen: im Worker lag das vollständige Modell (2,9 GB, `model.bin`, keine
`.incomplete`-Dateien), im Dashboard eine **1,2 GB große `.incomplete`-Datei** — ein laufender
Teildownload. CPU bei 15 %, also netzgebunden, nicht rechnend. Kein OOM, kein Neustart.

Das trat auf, weil `views/testdaten.py` **synchron im UI-Prozess** transkribiert
(`transcribe_with_progress()`) statt über `worker.py` — die Modul-Seiten nutzen seit dem
P9-Umbau die Job-Queue. Dadurch braucht der Dashboard-Container das Modell überhaupt, und ohne
Cache-Volume lud er es nach **jedem** Container-Neuaufbau komplett neu.

**Fix:** Modell-Cache-Volume auch am Dashboard-Dienst, in `docker-compose.local.yml` UND
`docker-compose.yml`. Geteiltes Volume mit dem Worker — das Modell ist dort ohnehin vorhanden
und wird nicht zweimal geladen.

**Verifiziert** an genau der gemeldeten Datei im Dashboard-Container: 42,3 s, Transkript
„Guten Morgen, wie geht es Ihnen?", 6 Wörter, mittlere Konfidenz 0,865.

**Offener Folgepunkt — die eigentliche Inkonsistenz:** `views/testdaten.py` sollte ebenfalls
über die Job-Queue laufen. Dann bräuchte der Dashboard-Container das Modell gar nicht, die
Seite würde während der Transkription nicht blockieren, und hängengebliebene Aufträge würden
vom Reclaim-Mechanismus (RANDNOTIZ-19) mit abgedeckt — der greift derzeit nur für
Worker-Jobs, nicht für diesen synchronen Pfad.

**Zweiter Nebenbefund:** `core/transcription.py::transcribe()` lädt das Modell bei JEDEM Aufruf
neu (`whisperx.load_model`). Deshalb 42 s für eine 2,3-s-Datei — fast alles davon ist Laden.
Ein im Prozess gehaltenes Modell würde Folge-Transkriptionen drastisch beschleunigen; dagegen
steht der Speicherbedarf. Nicht entschieden.

---

## RANDNOTIZ-24 — Sprechrate in „Werte auf einen Blick" blieb nach frischer Transkription leer ✅ BEHOBEN

**Symptom (Nutzer, 2026-10-07):** Transkription auf der Testdaten-Seite lief erfolgreich durch,
das Transkript war unten sichtbar — aber die Sprechrate-Kachel oben in „Werte auf einen Blick"
zeigte weiterhin „noch nicht transkribiert".

**Ursache — eine Reihenfolgefrage im Skriptlauf, kein Rechenfehler.** Streamlit führt die Seite
von oben nach unten aus:

| Zeile | was passiert |
|---|---|
| ~281 | `cached_transcript = _load_cached_transcript(recording)` → **None** |
| ~284–322 | „Werte auf einen Blick" wird gebaut; ohne Transkript bekommt die Sprechrate den Platzhalter „noch nicht transkribiert — siehe unten" |
| ~545 | Klick auf „Transkription starten" → transkribiert, Cache wird geschrieben |
| — | **kein `st.rerun()`** |

In genau dem Durchlauf, in dem transkribiert wird, war die Kachel oben also längst gerendert.
Sie hätte erst bei der nächsten Interaktion aufgefrischt — was von außen wie ein Fehler in der
Sprechrate-Berechnung aussieht, obwohl die Berechnung nie aufgerufen wurde.

**Die Modul-Seiten hatten das Problem nie**: `render_transcription_job()` ruft bei
`STATUS_DONE` von sich aus `st.rerun()` auf. Nur der synchrone Pfad der Testdaten-Seite fehlte —
derselbe Pfad, der schon in RANDNOTIZ-23 auffiel. Das ist jetzt der zweite Fehler, der
ausschließlich an dieser Sonderbehandlung hängt, und ein weiteres Argument für Maßnahme 1 aus
Etappe 6 (`docs/konzept_zuverlaessigkeit.md`): **alles über die Job-Queue, diesen Pfad
abschaffen.**

**Fix:** `st.rerun()` direkt nach dem Schreiben des Caches, für beide Schaltflächen
(„Transkription starten" und „Neu transkribieren") über eine gemeinsame Hilfsfunktion.

**Verifiziert** an der gemeldeten Datei (SVD-Parkinson-Satz): Cache angelegt, danach liefert der
obere Block „Sprechrate 156,11 WPM — im Normbereich" statt des Platzhalters. Alle 7 Seiten
laden fehlerfrei.

**Nebenbefund, nicht behoben:** Diese Sprechrate stammt aus 6 Wörtern in 2,31 s. Die Rechnung
ist korrekt, aussagekräftig ist sie nicht — die hinterlegte Referenz (IReST, ~179 WPM) gilt für
einen vorgelesenen Standardtext, nicht für einen Kurzsatz. Für die SVD-Satzdateien (alle
2,2–2,3 s) sollten Sprechrate und Pausenmaße entweder unterdrückt oder mit einem
Mindestdauer-Hinweis versehen werden. Siehe auch den gleichartigen Fall bei RANDNOTIZ-22
(„DDK einzeln" liefert keine gültige Einzelrate).

---

## RANDNOTIZ-25 — Eine SPÄTERE Sitzung konnte zur „Voraufnahme" werden ✅ BEHOBEN

**Gemeldet** im externen Review zur geplanten DGKN-Einreichung, am Stand `1f40556` im Code
nachgeprüft und bestätigt. Betrifft `core/session_store.py::load_previous_session_values()`.

**Ursache — zwei Fehler an derselben Stelle, beide um Zeitstempel:**

1. Die Referenz wurde mit `max(kandidaten, key=lambda p: p.get("updated_at") or "")` gewählt,
   ausgeschlossen war nur die laufende `session_id`. Ein Vergleich gegen den Zeitpunkt der
   **laufenden** Sitzung fand nirgends statt — eine zeitlich spätere Sitzung konnte damit als
   „Voraufnahme" gelten.
2. Ausgewählt wurde nach `updated_at` (letztes **Speichern**), ausgegeben als
   `aufgenommen_am` aber `created_at` (erstes Speichern). Auswahl und Anzeige beruhten also
   auf verschiedenen Größen.

**Wirkung.** Eine alte Sitzung, die nur einmal erneut geöffnet und gespeichert wurde, bekam
dadurch das jüngste `updated_at`, wurde zur Referenz — und zeigte im Befund trotzdem ihr altes
Aufnahmedatum. Alle Dysarthrie-Marker beziehen sich auf diese Referenz; im PDF-Befund war
nichts davon als falsch erkennbar. Bei Verlaufsbeobachtung, dem erklärten Kernzweck des
Projekts, ist ein rückwärts laufender Vergleich der denkbar ungünstigste Fehler: er kehrt die
Richtung der Veränderung um.

**Was wirklich in den Sitzungsdateien steht** (nachgesehen in `/derived/_sessions`, 30 Dateien):
`created_at` und `updated_at` je Sitzung, **und je Versuch ein `recorded_at`** — der Zeitpunkt
der Aufnahme selbst, gesetzt in `core/module_state.py::add_take()`. Dieser Zeitstempel war
vorhanden und wurde für die Referenzauswahl nie benutzt.

**Fix.** Neu `aufnahmezeitpunkt(payload)`: der **früheste `recorded_at`** der Versuche einer
Sitzung, ersatzweise `created_at` (erstes Speichern — dieselbe Bedeutung „Beginn der Sitzung",
deshalb mit dem Regelfall vergleichbar). Auswahl **und** Anzeige beruhen jetzt auf dieser einen
Größe. Als Referenz kommen nur Sitzungen in Frage, deren Aufnahmezeitpunkt tatsächlich **vor**
dem der laufenden liegt; liegt für die laufende Sitzung noch nichts auf Platte, gilt „jetzt" —
sie ist dann definitionsgemäß die aktuellste. Verglichen wird über `datetime`, nicht über die
Zeichenkette, damit gemischte Zeitzonen-Angaben nicht still falsch sortieren.

**Warum die Testsuite das nicht gefunden hat.** Geprüft wurden Signalverarbeitung
(`test_bekannte_schwaechen.py`), die Parameter-Registry und die **Einstufungslogik** der Marker
(`test_wertung.py`) — nie, **welche Sitzung und welche Werte** überhaupt in diese Einstufung
hineingereicht werden. Dazu kam eine praktische Hürde: `core/session_store.py` importierte
`streamlit` auf Modulebene, die Testsuite läuft aber ausdrücklich ohne streamlit
(`tests/requirements.txt`) — die Datei war schlicht nicht importierbar. Der Import steht
deshalb jetzt in den Funktionen, die ihn brauchen (wie in `core/report_export.py`).

**Neue Tests:** `tests/test_referenzauswahl.py`, fünf Tests auf konstruierten Sitzungsdateien
im Format von `save_session_snapshot()`. Ohne die Korrektur fallen drei davon durch.

---

## RANDNOTIZ-26 — Die Referenzwerte der Marker vermischten Sprechaufgaben ✅ BEHOBEN

**Gemeldet** im selben externen Review, am Stand `1f40556` bestätigt. Dieselbe Funktion
(`load_previous_session_values()`, Zeilen 181–186), dazu die Gegenstücke in
`core/report_export.py` und `views/gesamtbericht.py`.

**Ursache.** Die Schleife lief flach über **alle** Module und Teilaufgaben und sammelte mit
`werte.setdefault(k, v)` je Kennwert den **zuerst gefundenen** Wert. Welcher das war, entschied
allein die Einfügereihenfolge des Dictionaries — also die Reihenfolge, in der der Nutzer die
Module aufgenommen hat. Dasselbe galt unverändert für die Werte der laufenden Sitzung.

**Wirkung.** Vorlesen und Spontansprache liefern beide eine Sprechrate, und freies Erzählen ist
von Natur aus langsamer als Vorlesen — die Differenz **zwischen den Aufgaben** ist größer als
die zwischen zwei Sitzungen derselben Person. Nahm die Voraufnahme ihren Wert aus dem Vorlesen
und die laufende Sitzung ihren aus der Spontansprache, wurden 160 WPM gegen 94 WPM gehalten.
Am Ursprungscode nachgestellt, mit identischen Messdaten:

| Voraufnahme zuerst | laufende Sitzung zuerst | Referenz | Messung | Befund |
|---|---|---|---|---|
| Vorlesen | Vorlesen | 160 WPM | 158 WPM | 0 von 2 auffällig |
| Vorlesen | Spontansprache | 160 WPM | **94 WPM** | **2 von 2 auffällig, Stufe mittel** |
| Spontansprache | Vorlesen | 95 WPM | 158 WPM | 0 von 2 auffällig |
| Spontansprache | Spontansprache | 95 WPM | 94 WPM | 0 von 2 auffällig |

Dieselbe Verwechslung lief über die Aufgabentypen hinweg: Jitter, Shimmer und HNR werden in
jedem Modul berechnet, gelten aber nur am gehaltenen Vokal — ein Phonationsmarker konnte seinen
Referenzwert aus dem Vorlesen beziehen. Genau diesen Fehlertyp hatte RANDNOTIZ-21 schon für die
Normbereiche behoben; bei den Marker-Referenzen stand er noch.

**Fix.** Die Werte behalten ihre Herkunft: neu `core/interpretation.py::werte_je_teilaufgabe()`
liefert `{modul: {teilaufgabe: flaches Kennwert-Dict}}`, verwendet von der Referenzsuche, vom
Gesamtbericht und vom Export. `core/wertung.py::dysarthrie_marker()` paart Wert und Referenz
nur noch **innerhalb derselben Teilaufgabe** — Vorlesen gegen Vorlesen, /a/ gegen /a/. Welche
Box zu welcher Sprechaufgabe gehört, steht in `BOX_AUFGABE`; **welches Modul** zu welcher
Aufgabe gehört, entscheidet weiterhin allein `aufgabe_fuer_modul()` — keine zweite Zuordnung.
Teilaufgaben- statt nur Modul-Ebene, weil auch innerhalb eines Moduls Verschiedenes gemessen
wird: /a/, /i/ und /u/ sind drei Aufgaben, nicht eine.

Zwei Folgen davon:

- **Fehlende Referenz bleibt sichtbar.** Gibt es zu einem gemessenen Kennwert in der
  Voraufnahme keinen Wert derselben Aufgabe, wird er als „nicht bewertbar — kein Vergleichswert
  derselben Aufgabe" ausgewiesen (Oberfläche, PDF und Excel), statt still zu fehlen. Eine
  stille Lücke liest sich wie „unauffällig" — dieselbe Regel, die der Modulkopf der Funktion
  schon für den Fall „gar keine Voraufnahme" vorschreibt. Hat **kein** Kennwert einen
  Vergleichswert derselben Aufgabe, steht das als Hinweis da und nicht mehr als
  „Kein Marker auffällig (0 Kennwerte geprüft)".
- **Derselbe Kennwert kann mehrfach auftreten** (Sprechrate im Vorlesen *und* in der
  Spontansprache). Jede Zeile nennt deshalb ihre Herkunft, und „zusammengehörige Marker weichen
  gemeinsam ab" zählt jetzt **verschiedene** Kennwerte statt Einzelbewertungen — zweimal
  dasselbe Maß ist kein gleichsinniger Befund.

**Warum die Testsuite das nicht gefunden hat.** `tests/test_wertung.py` prüft gründlich, ob ein
Wertepaar **richtig eingestuft** wird — an den echten SVD-Fällen sogar in der klinisch
bekannten Reihenfolge. Es prüft an keiner Stelle, **welche zwei Werte** einander zugeordnet
werden; `dysarthrie_marker()` bekam dort immer von Hand gebaute, bereits flache Dicts. Der
Fehler lag vor dieser Grenze.

**Neue Tests:** `tests/test_referenzauswahl.py` — die vier Reihenfolge-Kombinationen aus der
Tabelle oben, das Ausweichen auf eine andere Aufgabe und der Phonations-Fall. Ohne die
Korrektur fallen alle vier durch.

---

## RANDNOTIZ-27 — DDK-Rate hing an der Randstille ✅ BEHOBEN

**Gemeldet** im selben externen Review, am Stand `1f40556` bestätigt. Betrifft
`core/audio.py::ddk_rate_features()`.

**Ursache.** `ddk_rate_hz = n_cycles / duration_s`, wobei `duration_s = sound.duration` die
**gesamte Dateidauer** ist — einschließlich der Stille vor und nach dem Sprechen. Die
Zyklus-Zeitpunkte lagen als `cycle_times` unmittelbar daneben vor und wurden für die Rate nicht
genutzt. Die Silbenzählung selbst ist validiert (RANDNOTIZ-18/22) und blieb unangetastet;
falsch war allein die Zeitbasis.

**Wirkung, an 30 gleichmäßigen Silben mit echten 6,0 Silben/s selbst nachgemessen:**

| Randstille je Seite | Dateidauer | alte Rate | Einordnung | neue Rate |
|---|---|---|---|---|
| keine | 5,30 s | 5,47 Hz | Normbereich | 6,00 Hz |
| 0,5 s | 6,30 s | 4,60 Hz | grenzwertig | 6,07 Hz |
| 1,0 s | 7,30 s | 3,97 Hz | **auffällig** | 6,04 Hz |
| 2,0 s | 9,30 s | 3,12 Hz | **auffällig** | 5,99 Hz |

Identische motorische Leistung, Befund vom Normbereich bis „auffällig" — allein danach, wann
die Aufnahme gestartet und gestoppt wurde. Über 40 synthetische Aufnahmen (5 Tempi × 8
Silbenzahlen, je 1 s Randstille) sinkt der mittlere absolute Fehler von **1,584** auf **0,030**
Silben/s. Das Review berichtete 1,110 → 0,016; die Größenordnung ist unabhängig reproduziert,
die Zahlen unterscheiden sich nur durch den Parametermix.

**Fix.** `ddk_rate_hz = (n_cycles - 1) / cycle_span_s` mit
`cycle_span_s = cycle_times[-1] - cycle_times[0]`. Die Zeitbasis wird als `cycle_span_s`
zusätzlich ausgewiesen, damit im Nachhinein prüfbar bleibt, worauf sich die Rate bezieht.

**Die Zählfalle, die hier schon einmal zugeschlagen hat:** erkannt werden die Intensitätstäler
**zwischen** den Silben (`n_cycles == Silben − 1`, RANDNOTIZ-18), und zwischen n Tälern liegen
**n − 1** Intervalle. `n_cycles / Spanne` läge deshalb systematisch einen Zyklus zu hoch
(bei 30 Silben um rund 3,6 %). Ein eigener Test prüft ausdrücklich, dass die naive Rechnung
**nicht** das Ergebnis ist, und dass die Rate wirklich der Kehrwert von
`mean_cycle_interval_s` ist — was PARAMETER_INFO schon immer behauptet hat und erst jetzt
stimmt.

**`FEATURE_SCHEMA_VERSION` auf 1.4.0 erhöht** — dieselbe Audiodatei liefert einen anderen Wert,
damit greift die Regel aus `core/versioning.py`. DDK-Raten aus 1.3.0 und 1.4.0 dürfen nicht
direkt verglichen werden. Für RANDNOTIZ-25/26 war keine Erhöhung nötig: dort ändert sich kein
berechneter Kennwert, nur die Auswahl der Vergleichswerte.

**Warum die Testsuite das nicht gefunden hat.** Sieben DDK-Tests prüfen ausschließlich
`n_cycles` — die damals offene Frage aus RANDNOTIZ-18 war die **Zählung**, und sie wurde
gründlich beantwortet (Koartikulation, Tempobereich, digitale Stille). `ddk_rate_hz` selbst
kam in keiner Zusicherung vor. Ein Maß kann aus richtig gezählten Ereignissen und einer
falschen Bezugsgröße bestehen; wer nur die Zählung absichert, sieht das nicht.

**Neue Tests:** elf in `tests/test_bekannte_schwaechen.py` (Randstille 0–3 s, Tempobereich
3–7 Hz, Off-by-one-Probe). Ohne die Korrektur fallen alle elf durch.

### Die Schwellenwerte bleiben, wie sie sind — mit Begründung

Die Beobachtung des Nutzers, die DDK-Rate sei „oft auffällig und selten über 5 Hz", erklärt
sich hierdurch mindestens teilweise. An den beiden echten DDK-Aufnahmen im Bestand neu
gerechnet:

| Aufnahme | Dateidauer | Sprechintervall | alt | neu |
|---|---|---|---|---|
| 2026-08-17, „ddkgemischt" | 2,70 s | 1,76 s | 3,70 Hz (auffällig) | **5,11 Hz (Normbereich)** |
| 2026-08-23, „ddkgemischt" | 8,82 s | 7,97 s | 2,27 Hz | 2,38 Hz |

Der erste Fall wandert aus „auffällig" in den Normbereich — genau das gemeldete Muster. Der
zweite bleibt niedrig, und das ist kein Widerspruch: diese Datei enthält laut **RANDNOTIZ-22**
drei nacheinander gesprochene Sequenzen mit Pausen dazwischen, und die liegen **innerhalb** des
Sprechintervalls. Die Korrektur beseitigt die Randstille, nicht die Pausen mittendrin.

`ddk_rate_zones()` (auffällig < 4 Hz, grenzwertig 4–5 Hz, Normbereich ≥ 5 Hz) stammt aus
Literaturwerten, die Silben **pro gesprochener Sekunde** angeben (5–7 Silben/s AMR; 6,57 ± 0,84
SMR). Diese Schwellen passten also nie zur alten Rechnung, sondern erst zur neuen — sie zu
verschieben hieße, den gerade behobenen Fehler in die Grenzen einzubauen. Sie bleiben deshalb
unverändert. **Offen und dem Nutzer vorgelegt:** ob die Schwellen nach einer Handvoll echter
Aufnahmen unter der neuen Rechnung zu revidieren sind, und — davon unabhängig, siehe
RANDNOTIZ-22 — ob eine Aufnahme mit mehreren Sequenzen überhaupt eine einzelne Rate ausweisen
darf, statt die Sequenzen getrennt auszuwerten.

---

## RANDNOTIZ-28 — Jeder Seitenwechsel erzeugt eine NEUE Sitzungs-ID ✅ BEHOBEN (2026-12-30)

**Gefunden** am 2026-12-30 beim Sichtprüfen der Marker-Ansicht nach dem Container-Neubau. Kein
Folgefehler der Korrekturen aus RANDNOTIZ-25/26 — der Fehler ist älter und sitzt in
`core/session_store.py::get_session_id()` im Zusammenspiel mit `st.navigation()` in `app.py`.

**Reproduktion.** `http://127.0.0.1:8501/?session=02922078acef` geöffnet, dann in der Seitenleiste
auf „Gesamtbericht" geklickt. Danach steht in der Adresszeile
`…/gesamtbericht?session=3cc367bfbf7f` — eine **frisch erzeugte** ID. Die angezeigten Daten
stammen weiterhin aus `02922078acef`.

**Ursache.** Die von `st.navigation()` erzeugten Links zeigen auf den nackten Seitenpfad
(`href="http://127.0.0.1:8501/gesamtbericht"`), **ohne** den Query-Parameter. Nach dem Wechsel
findet `get_session_id()` kein `?session=` mehr vor, legt eine neue ID an und schreibt sie in
die URL. `load_session_snapshot()` läuft damit gegen eine nicht existierende Datei und steigt
früh aus; die Daten bleiben trotzdem sichtbar, weil `st.session_state` einen **In-App**-Wechsel
überlebt (nur ein harter Reload nicht — genau die Unterscheidung aus dem Modulkopf).

**Drei Folgen, aufsteigend nach Schwere:**

1. **Die Zusage auf der Seite stimmt nicht.** „Sitzungs-ID `…` — diese Seite unter derselben URL
   erneut öffnen, um die Ergebnisse wiederzufinden" nennt nach jedem Seitenwechsel eine ID, zu
   der es nichts zu finden gibt. Wer diese URL speichert, bekommt eine leere Sitzung.
2. **Eine Aufnahmesitzung zerfällt in mehrere Dateien.** Jeder `save_session_snapshot()` nach
   einem Seitenwechsel schreibt unter die neue ID. Im Bestand nachweisbar — Proband:in NV-A4DQ,
   alle vier nicht-leeren Dateien mit **identischem frühesten `recorded_at` (18:49:49)** und
   ineinander geschachteltem Inhalt:

   | Datei | Module |
   |---|---|
   | `08d97c4d328a` | Vokalisation |
   | `ea9111879c52` | + Vorlesen |
   | `6911476c66b8` | + Spontansprache |
   | `02922078acef` | + DDK (die vollständige) |

   Das ist **eine** Sitzung in vier Schnappschüssen, nicht vier Sitzungen.
3. **Die Marker können eine Sitzung gegen sich selbst vergleichen.** `get_session_id()` liefert
   nach dem Wechsel eine ID, unter der nichts gespeichert ist — die laufende Sitzung schließt
   sich damit selbst nicht mehr aus, und als „Voraufnahme" kann ein **Fragment derselben
   Sitzung** gewählt werden. Genau das war in der Sichtprüfung zu sehen: „Referenz: eigene
   Voraufnahme vom 2026-08-23", 11 Marker geprüft, keiner auffällig — verglichen wurde dieselbe
   Aufnahme vom selben Abend.

**Wichtig zur Einordnung:** Die Zeitfilterung aus RANDNOTIZ-25 **greift hier bereits zur
Hälfte**. Weil alle Fragmente denselben Aufnahmezeitpunkt tragen, ist keines *strikt früher* als
ein anderes — sobald die laufende Sitzung einen eigenen Aufnahmezeitpunkt hat, fallen alle
Fragmente als Kandidaten heraus. Die verbleibende Lücke ist ausschließlich, dass die laufende
Sitzung nach einem Seitenwechsel **gar keine gespeicherte Datei mehr hat** und deshalb auf
„jetzt" zurückfällt. Der Fehler sitzt also nicht in der Referenzauswahl, sondern davor, in der
Sitzungs-Identität.

### Der Bestand, vor der Korrektur vermessen

Alle 29 Sitzungsdateien gelesen (nur lesend, nichts geändert), gruppiert nach `subject_id` und
frühestem `recorded_at`:

| | Dateien |
|---|---|
| **15** mit Aufnahmen — in Wahrheit **5 Sitzungen** | NV-A4DQ 4, NV-7YAE 3, NV-JHC3 3, NV-KH5U 3, NV-Z4N7 2 |
| **14** ohne jede Aufnahme | 5 davon „Vorlauf"-Dateien der obigen Sitzungen, 9 reine Anlege-Reste (TEST-*, NV-7JV2, NV-3HYR) |

Die Schachtelung ist nicht nur zeitgleich, sondern **mengentheoretisch streng**: in jeder
Gruppe ist die Take-Menge jeder Datei (Modul, Teilaufgabe, `recorded_at`, `recording_path`)
eine echte Teilmenge der nächstgrößeren. Das ist der Beweis, dass es Schnappschüsse **einer**
fortlaufenden Sitzung sind und keine getrennten Aufnahmen. Der Fehler hat also nicht nur
NV-A4DQ getroffen, sondern **jede einzelne Sitzung im Bestand**.

Die fünf leeren „Vorlauf"-Dateien zeigen denselben Mechanismus von seiner anderen Seite: bei
NV-A4DQ wurde `3610ca03c603` um 18:49:35 angelegt (Proband:innen-Zuordnung auf der Startseite,
`bind_subject_to_session()` speichert sofort), die erste Aufnahme 14 Sekunden später landete
schon unter `08d97c4d328a` — dazwischen lag der Seitenwechsel von Start zu Modul 1. Bei den
anderen vier Sitzungen steht dieselbe Lücke von 9 bis 16 Sekunden.

**Die praktische Folge, bisher unbemerkt:** keine Proband:in hat im Bestand eine zweite,
wirklich spätere Sitzung. Es gibt also derzeit **überhaupt keine echte Voraufnahme** — jeder
Marker-Befund, der je eine Referenz zeigte, verglich ein Fragment derselben Sitzung.

**Nicht bereinigt — stattdessen ausgefiltert (Entscheidung des Nutzers, 2026-12-30).** Die
Fragmente werden *nicht* zusammengeführt: das wäre eine unumkehrbare Änderung an 15
Bestandsdateien, und es gilt die Projektregel, Originalinformation nicht zu überschreiben und
nur bei echter Doppelung zusammenzuführen. Ein Filter in der Referenzauswahl leistet dasselbe,
bleibt umkehrbar — und greift auch für Fragmente, die vor dieser Korrektur schon entstanden
sind. Die Bestandsdateien liegen unverändert.

`_reichhaltigste_je_aufnahmezeitpunkt()` in `core/session_store.py` gruppiert die Kandidaten
nach ihrem Aufnahmezeitpunkt und behält je Gruppe nur die vollständigste Fassung. Drei
Festlegungen dazu:

- **Gruppenschlüssel ist exakte Gleichheit des Aufnahmezeitpunkts**, ohne Zeitfenster und ohne
  Toleranz. Die Vermessung oben zeigt, dass die Fragmente sekundengenau denselben frühesten
  `recorded_at` tragen — sie stammen aus derselben Aufnahme. Ein unscharfes Fenster würde
  irgendwann zwei echte, kurz aufeinanderfolgende Sitzungen verschmelzen, und das wäre ein
  schlimmerer Fehler als der hier behobene. Nach `subject_id` wird nicht zusätzlich gruppiert,
  weil die Kandidatenliste schon auf eine Person gefiltert ist.
- **„Vollständigste" misst sich an der Zahl der Paare aus Modul und Teilaufgabe**, die
  `werte_je_teilaufgabe()` tatsächlich liefert — nicht an der Dateigröße und nicht an der rohen
  Zahl der Versuche; nur ausgewählte Versuche mit verwertbaren Kennwerten zählen für die Marker
  überhaupt mit. Bei Gleichstand entscheidet die größere `session_id`, damit zwei Läufe nicht
  unterschiedliche Referenzen wählen.
- **Einelementige Gruppen bleiben unberührt**, als eigener Zweig im Code: wo nur eine Datei
  einen Zeitpunkt trägt, verhält sich die Auswahl exakt wie zuvor.

**Warum der Filter nötig ist, nachgewiesen statt angenommen:** `max()` über den Zeitpunkt gibt
bei Gleichstand das *erste* größte Element zurück — und gleich sind Fragmente derselben Sitzung
per Definition. Ohne Filter entschied also die Reihenfolge von `os.listdir()`, welche Fassung
zur Voraufnahme wurde. Vier neue Tests in `tests/test_referenzauswahl.py` zeigen das: einer
schaltet den Filter ab und belegt, dass dann das **ärmere** Fragment gewinnt und der Referenz
ein Modul fehlt, das sie in Wahrheit hat; zwei weitere spielen beide Lesereihenfolgen durch
(mit Filter gewinnt in beiden dieselbe Fassung, ohne Filter in einer die falsche); einer
sichert, dass zwei Sitzungen mit *verschiedenen* Zeitpunkten weiterhin zwei Gruppen sind.

**Was der Filter nicht heilt:** dass es im Bestand überhaupt keine echte Voraufnahme gibt.
Dafür braucht es eine zweite reale Aufnahme, nicht Code.

### Die Entwurfsentscheidung: ID in `session_state` führen, URL als Spiegel

Zur Wahl standen zwei Wege. Gewählt wurde der erste, aus drei Gründen:

1. **Der Fehler liegt nicht in der Identitätsvergabe, sondern in ihrer Weitergabe.** Die URL ist
   nur deshalb eine schlechte Trägerin, weil `st.navigation()` sie bei jedem Wechsel abschneidet
   — nicht, weil eine URL-ID als Konzept falsch wäre. `st.session_state` überlebt genau den
   Wechsel, an dem die URL scheitert, und die URL überlebt genau den Reload, an dem
   `session_state` scheitert. Zusammen decken sie beide Fälle ab, einzeln keiner von beiden.
2. **P4 bleibt erhalten.** Der erklärte Zweck des Parameters — Reload und weitergegebene URL
   finden die Sitzung wieder — hängt daran, dass die ID in der Adresszeile steht. Der zweite Weg
   hätte ihn ersatzlos aufgegeben.
3. **Der zweite Weg ist keine Fehlerkorrektur, sondern ein Datenmodell.** Die ID an die
   Proband:innen-Zuordnung zu binden heißt zu beantworten, wann für dieselbe Person überhaupt
   eine *neue* Sitzung beginnt (pro Tag? pro Zuordnung? auf Knopfdruck?) — eine fachliche
   Festlegung über den longitudinalen Verlauf, die die Marker-Logik direkt berührt und dem
   Nutzer vorbehalten bleibt. Sie wird durch diese Korrektur nicht verbaut.

**Die Umsetzung.** `bestimme_session_id(param_id, state_id, neue_id)` in
`core/session_store.py` ist eine reine Funktion mit drei Fällen: Parameter vorhanden → er
gewinnt (Reload, weitergegebene URL, bewusster URL-Wechsel); kein Parameter, aber Zustand
befüllt → die laufende Sitzung gilt weiter (**der Fehlerfall**); weder noch → neue Sitzung.
`get_session_id()` ist nur noch der dünne Mantel darum: lesen, entscheiden, Zustand und URL
wieder in Deckung bringen. `app.py` und die sieben Seiten unter `views/` bleiben unverändert —
sie rufen alle dieselbe Funktion und laufen damit nicht auseinander.

Eine Stelle musste mitwandern: `views/start.py` beendete die Sitzung beim Anlegen einer neuen
Proband:in durch `del st.query_params["session"]`. Das allein bliebe jetzt wirkungslos — der
Zustand hielte die alte ID fest. Dafür gibt es `reset_session_id()`, das **beide** Quellen
leert.

**`SCHEMA_VERSION` (core/session_store.py) bleibt bei 1:** am Speicherformat ändert sich kein
Feld, nur daran, unter welcher ID geschrieben wird. **`FEATURE_SCHEMA_VERSION`
(core/versioning.py) bleibt bei 1.4.0**, nach der dortigen Regel: dieselbe Audiodatei liefert
unverändert dieselben Kennwerte — es ändert sich nicht die Rechnung, sondern welche Sitzung
überhaupt als Referenz in Frage kommt (dieselbe Begründung wie bei RANDNOTIZ-25/26).

**Verifikation.** Reproduktion im laufenden Container nachgespielt:
`?session=02922078acef` geöffnet, auf „Gesamtbericht" geklickt — die Adresszeile zeigt
`…/gesamtbericht?session=02922078acef`, die ausgewiesene Sitzungs-ID bleibt dieselbe,
weitere Seitenwechsel und ein harter Reload ebenfalls. Nach dem Durchklicken liegen weiterhin
29 Dateien unter `_sessions/` — vorher wäre bei jedem Wechsel eine hinzugekommen. Der
Marker-Block meldet jetzt „Keine Voraufnahme dieser Proband:in vorhanden" statt der
Selbstreferenz vom selben Abend; das ist nach dem obigen Befund die richtige Auskunft.

**Warum die Testsuite das nicht gefunden hat.** `get_session_id()` bestand aus vier Zeilen, die
**ausschließlich** `st.query_params` anfassten — es gab keinen Teil, der ohne laufende
Oberfläche prüfbar gewesen wäre, und die Suite läuft ausdrücklich ohne streamlit. Das ist
derselbe Befund wie bei den beiden Hürden aus Etappe 7, nur eine Stufe schärfer: dort war die
Datei nicht importierbar, hier war die Logik nicht *trennbar*. Eine Entscheidung, die
untrennbar in einem Oberflächenaufruf steckt, hat keinen prüfbaren Kern — man muss ihn erst
herausschälen.

Genau das ist geschehen, ohne Abhängigkeitsänderung: `streamlit.testing.v1.AppTest` hätte
streamlit in `tests/requirements.txt` verlangt (Minuten statt Sekunden im CI, und eine
Abhängigkeitsänderung, die nicht nebenbei passiert). Stattdessen prüfen zehn Tests in
`tests/test_sitzungs_identitaet.py` fünf Fälle der reinen Funktion und fünf des Mantels — für
die wird ein Doppel mit `query_params`/`session_state` in `sys.modules` geschoben, was nur
funktioniert, weil `streamlit` erst *innerhalb* der Funktionen importiert wird (die Regel aus
Etappe 7 zahlt hier zum zweiten Mal). Ohne die Korrektur fallen vier davon durch, darunter die
nachgespielte Reproduktion aus diesem Eintrag.

---
## RANDNOTIZ-29 — Perturbationsmasse auf zu kurzer Phonation ✅ behoben am 2026-12-30

**Wie es auffiel.** Nicht durch einen Test, sondern durch eine Auswertung, die erst moeglich
wurde, nachdem RANDNOTIZ-28 geklaert hatte, was im Bestand ueberhaupt liegt: fuenf Sitzungen
unter fuenf Kennungen sind in Wahrheit **eine gesunde Person** (eigene Stimme des Nutzers,
Kontrollaufnahmen) an **drei Tagen** — 16., 17. und 23. August 2026. Damit war erstmals ein
Test-Retest moeglich: dieselbe Stimme, klinisch unveraendert, gegen sich selbst.

**Das Ergebnis war alarmierend.** Von zehn moeglichen Vergleichen (frueher als Referenz,
spaeter als Messung) erzeugten **drei** mindestens einen Marker. Vier Vergleiche hatten gar
keinen gemeinsamen Kennwert und konnten nicht anschlagen — von den **sechs aussagefaehigen
waren es also drei, die Haelfte**, bei einer gesunden Person. Darunter die hoechste Stufe:

| Vergleich | Marker |
|---|---|
| 16.08. 17:14 → 17.08. 08:52 | Shimmer leicht (1,63x) |
| 16.08. 17:14 → 23.08. 18:49 | Stimmabbrueche mittel (+5,5 Punkte) |
| 16.08. 17:26 → 23.08. 18:49 | **Jitter hoch (3,85x), Shimmer hoch (4,10x)**, HNR mittel (10,5 dB) |

**Die Ursache steht in der Messdauer, nicht in der Stimme.** Die Rohwerte der gehaltenen Vokale:

| Zeitpunkt | Vokal | Jitter % | Shimmer % | HNR dB | MPT s |
|---|---|---|---|---|---|
| 16.08. 17:14 | /a/ | 0,511 | 5,85 | 17,5 | 2,38 |
| | /i/ | 0,347 | 4,08 | 18,0 | 3,19 |
| | /u/ | 0,665 | 6,35 | 22,5 | **0,61** |
| 16.08. 17:26 | /a/ | 0,605 | 6,57 | 17,1 | 2,08 |
| | /i/ | 0,467 | 2,70 | 20,3 | 2,28 |
| | /u/ | 0,212 | 2,23 | 28,6 | 2,78 |
| 17.08. 08:52 | /a/ | 0,593 | 9,56 | 13,4 | **1,02** |
| 23.08. 18:49 | /a/ | 0,495 | 5,83 | 17,3 | 2,41 |
| | /i/ | 0,444 | 3,68 | 17,8 | 2,32 |
| | /u/ | 0,817 | 9,15 | 18,2 | **1,05** |

Die staerksten Abweichungen sitzen durchweg dort, wo die Phonation am kuerzesten ist. Das /a/
schwankt zwischen 0,50 und 0,61 Jitter, das /u/ zwischen 0,21 und 0,82 — Faktor 3,85 bei
derselben gesunden Stimme. Jitter, Shimmer und HNR messen die Schwankung von Periode zu
Periode; unter zwei Sekunden stimmhafter Phonation messen sie im Wesentlichen den Ein- und
Ausschwingvorgang, also Rauschen, das sich wie ein Befund liest.

**Nicht geklaert und nachzusehen:** ob so kurz phoniert wurde oder ob die Erkennung der
stimmhaften Abschnitte zu stark beschneidet. Die Audiodateien sind deutlich laenger als die
gemessene MPT, was eher fuer das Zweite spricht. Ebenfalls auffaellig: `recording_setup` ist in
allen Sitzungen leer bzw. `{}` — Mikrofon und Abstand sind nirgends festgehalten, ein
Setup-Unterschied zwischen dem 16. und dem 23. August laesst sich also nicht ausschliessen.

**Die Korrektur: eine Verwertbarkeitsgrenze, KEINE neuen Schwellen.** Die Schwellen anzuheben,
bis sie dieses Rauschen ueberdecken, haette die Marker fuer echte Befunde blind gemacht — der
Parkinson-Fall wurde schon bei der letzten Anhebung nur noch ueber den HNR erfasst (siehe den
Block "Schwellenherkunft" in `core/wertung.py`). Stattdessen:

- `MIN_PHONATION_S = 2.0` und `nicht_verwertbar_grund()` in `core/interpretation.py`, bei
  `PARAMETER_INFO` als einziger Wahrheitsquelle. Betroffen sind nur Masse, die Periode gegen
  Periode vergleichen (`PERTURBATIONSMASSE`) — nicht `mpt_s` selbst, nicht FCR/VSA, nicht f0.
- `bewerte_box()` prueft **beide Seiten**. Eine Referenz auf zu kurzer Phonation macht den
  Vergleich genauso wertlos wie eine zu kurze Messung, und genau daher kamen die falschen
  Marker: der Messwert war in Ordnung, die Voraufnahme stammte vom kurzen /u/.
- Die Luecke bleibt **sichtbar**: neue Liste `nicht_verwertbar` je Box, mit Grund, in Oberflaeche,
  PDF und Excel — dieselbe Regel wie bei `ohne_referenz` (RANDNOTIZ-26). Sie zu verschweigen
  hiesse, eine Luecke als "unauffaellig" auszugeben.
- Fehlt `mpt_s`, gilt der Wert als verwertbar. Eine fehlende Dauer ist kein Beleg fuer eine
  kurze Phonation; aeltere Versuche ohne dieses Feld bleiben bewertbar.

**MIN_PHONATION_S ist NICHT validiert.** Die Groessenordnung folgt der ueblichen Praxis, die
Perturbation auf einem stabilen Mittelstueck von mehreren Sekunden zu messen. Dass sie im
Bestand genau die falschen Perturbationsmarker entfernt, ist eine **Gegenprobe und nicht die
Begruendung** — eine Schwelle, die man so lange verschiebt, bis das gewuenschte Ergebnis
herauskommt, ist wertlos. Sie gehoert revidiert, sobald laengere Aufnahmen vorliegen.

**Wirkung, ehrlich gerechnet:** von drei auffaelligen Vergleichen bleibt **einer**. Was bleibt,
ist "Stimmabbrueche mittel" (12,1 % → 17,6 % am /a/) — **beide Messungen liegen ueber der
Grenze, die Regel greift dort also bewusst nicht**. Dass eine gesunde Stimme 12 bis 18 %
Stimmabbrueche zeigt, ist aber fuer sich auffaellig und deutet auf dieselbe Wurzel: eine
Segmenterkennung, die die Phonation zerstueckelt. **Das bleibt offen** und ist nicht durch
Verschieben seiner Schwelle zu erledigen.

**Warum die Testsuite das nicht fand:** sie prueft die Marker-Logik an synthetischen Werten,
und die tragen keine Aufnahmedauer. Der Fehler war keiner der Rechnung, sondern der
Voraussetzung — dieselbe Gattung wie RANDNOTIZ-25 bis -28. Gefunden hat ihn erst der Vergleich
echter Wiederholungsmessungen, und moeglich wurde der erst, nachdem geklaert war, dass der
Bestand aus einer einzigen Person besteht. `tests/test_verwertbarkeit.py` haelt ihn mit zwoelf
Tests fest, die Werte darin sind die echten Messwerte des kurzen /u/; ohne die Grenze fallen
sechs davon durch.

`FEATURE_SCHEMA_VERSION` bleibt bei 1.4.0: kein berechneter Kennwert aendert sich. Gefiltert
wird erst bei der Bewertung, die Rohwerte stehen unveraendert in den Sitzungsdateien.

---
