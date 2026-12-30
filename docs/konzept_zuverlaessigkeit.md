# Konzept: Zuverlässigkeit — offene Befunde abarbeiten und Wiederauftreten verhindern

**Stand 2026-08-20.** Anlass: Nutzer-Wunsch nach einem Konzept, „um die Bugs abzuarbeiten, dass
diese Fehler nicht mehr passieren", mit zwei ausdrücklich benannten Punkten: die Pausenmaße
stimmen erkennbar nicht, und **das Transkribieren muss sicher immer funktionieren**.

Dieses Dokument war ursprünglich ein reiner Plan. **Etappe 1 und Etappe 2 sind seit 2026-08-20
umgesetzt** (Abschnitte 2 und 3); die Etappen 3–5 stehen weiterhin aus. Es benennt zuerst die Ursache, warum solche
Fehler überhaupt bis zur Nutzung durchrutschen — sonst arbeitet man elf Befunde ab und der
zwölfte entsteht auf demselben Weg.

---

## 1. Warum die Fehler durchrutschen

Drei strukturelle Gründe, jeder am konkreten Bestand belegbar.

### A. Es gibt keine automatisierten Tests

`CONTRIBUTING.md` sagt es selbst: „Kein formales Testsuite (Stand jetzt)". Geprüft wird
manuell und per Ad-hoc-`AppTest`-Skripten, die nach Gebrauch verworfen werden.

Das erklärt die Fehlerklasse direkt. RANDNOTIZ-17 (Pausenmaße liefern in **allen** Aufnahmen
`pause_count: 0` und `fluency_score: 1,00`) wäre von einem einzigen Test gefangen worden, der
eine Aufnahme mit drei eingebauten Zwei-Sekunden-Pausen durchschickt und `pause_count == 3`
erwartet. Dasselbe gilt für BUG-11 (Praat-Sentinel −300 dB), BUG-13 (Rundungsrauschen) und
RANDNOTIZ-15 (SNR bei gehaltenen Vokalen): allesamt Fälle, in denen die Software fehlerfrei
lief und trotzdem eine falsche Zahl anzeigte.

### B. Kein Prüfmaßstab für die Messwerte selbst

Bisher werden Werte gegen **Plausibilität** und **Literatur** geprüft. Das ist nützlich, aber
es fängt nur, was auffällig falsch aussieht. Ein Maß, das immer denselben harmlos wirkenden
Wert liefert, fällt dabei nicht auf — `fluency_score: 1,00` sieht aus wie ein Befund, ist aber
in Wahrheit ein konstanter Rückgabewert.

Für ein Biomarker-Werkzeug ist „läuft ohne Exception" kein Qualitätsmaß. Was fehlt, ist die
Prüfung gegen ein Signal, **dessen wahre Antwort wir selbst konstruiert haben**.

### C. Der Bugtracker ist kein verlässlicher Index mehr

Beim Erstellen dieses Konzepts gefunden:

- **Doppelt vergebene ID**: `RANDNOTIZ-13` existiert zweimal mit völlig verschiedenen Themen
  (Zeile 225: „App reagiert während Transkription nicht"; Zeile 760: „DDK-Rate/CV-Auffälligkeiten").
- **Veralteter Eintrag**: RANDNOTIZ-13 (Zeile 225) steht als OFFEN und schlägt als „echte Lösung"
  einen Umbau zu Hintergrund-Jobs vor. Dieser Umbau ist längst erfolgt (P9,
  `core/job_queue.py` + `worker.py` + `render_transcription_job()`); der Eintrag hätte
  geschlossen werden müssen.
- **Zusammenfassungstabelle stimmt nicht**: „Offene Punkte, damit nichts vergessen wird" listet
  drei Einträge. Tatsächlich offen sind elf.

Wer nicht zuverlässig weiß, was offen ist, kann es auch nicht abarbeiten.

---

## 2. Etappe 1 — die zwei benannten Punkte ✅ UMGESETZT 2026-08-20

### 2.1 Transkription bruchsicher machen

Die Architektur ist in Ordnung (Job-Queue, getrennter Worker, Cache, Fortschritt per
`st.fragment`). Die Zuverlässigkeitslücken liegen in den Randfällen. Vier konkrete Fehlerpfade,
alle am Code belegt:

**F1 — Fertige Transkription wird weggeworfen (RANDNOTIZ-16).**
`worker.py` ruft nach erfolgreicher Transkription `save_transcript_cache(audio_path, …)`.
`core/transcription.py::transcript_cache_path()` legt die Datei **neben die Audiodatei**;
`/data` ist laut `docker-compose.yml` bewusst read-only. Ergebnis: ein bis zwei Minuten
Rechenzeit sind erbracht, dann stirbt der Job an `OSError: Read-only file system` und das
Ergebnis ist verloren. Genau das ist beim iPhone-Paar-Durchlauf passiert.
→ *Fix*: einheitlich nach `/derived/<patient_id>/` schreiben (die Formel, die
`views/testdaten.py` bereits verwendet), das dortige Duplikat entfernen, atomar schreiben
(temporäre Datei + `os.replace`), und das Schreiben so kapseln, dass ein Cache-Fehler die
Transkription **nicht** verwirft.

**F2 — Toter Worker führt zu endlosem Drehen.**
Ist `neurovoice-worker` nicht gestartet, bleibt der Job auf `pending`. `render_transcription_job()`
kennt kein Zeitlimit und zeigt weiter Fortschritt an — ohne Fehler, ohne Hinweis.
→ *Fix*: Worker schreibt einen Heartbeat; die UI meldet nach einer Karenzzeit ohne
Statusfortschritt klar „Worker antwortet nicht" samt „Erneut versuchen".

**F3 — `restart: unless-stopped` startet nach einem expliziten Stop nicht wieder.**
Heute real erlebt: der Syncthing-Container war 13 Stunden aus, weil er einmal explizit
gestoppt wurde — `unless-stopped` respektiert das über Neustarts hinweg. Dashboard und Worker
haben dieselbe Policy und dieselbe Anfälligkeit; die nächtliche Abschaltung des Servers macht
das zu einem wiederkehrenden Risiko.
→ *Fix*: für `neurovoice-worker` und `neurovoice-dashboard` auf `restart: always` (wie es die
Immich-Container bereits haben), plus ein Health-Check.

**F4 — Job stirbt mitten im Lauf (z.B. OOM, vgl. INFRA-BEFUND-09).**
Status bleibt auf `running` stehen, gleiche Endlos-Anzeige wie F2. Vom Heartbeat aus F2
miterledigt.

### 2.2 Pausenmaße: erst klären, bis dahin nicht so tun als ob

Der Verdacht steht in RANDNOTIZ-17: `core/speech_metrics.py` leitet Pausen aus den Lücken
zwischen WhisperX-Wortzeitstempeln ab. Forced Alignment dehnt Wortgrenzen aneinander, sodass
die Lücken systematisch null werden — gemessen würde dann das Verfahren, nicht die Sprechweise.

1. **Prüfen** mit einem konstruierten Signal (siehe Etappe 2): Sprache mit exakt drei
   eingefügten Zwei-Sekunden-Stillen. Bleibt `pause_count` null, ist die Ursache bestätigt.
2. **Bestätigt** → Pausen energiebasiert direkt aus dem Signal bestimmen statt aus
   Alignment-Zeitstempeln.
3. **Bis dahin**: `fluency_score`, `pause_count` und die Mikro-/Makropausen-Aufteilung in der
   UI als nicht validiert kennzeichnen oder ausblenden. Sie werden derzeit angezeigt, als wären
   sie belastbar — das ist der eigentliche Schaden, nicht die fehlende Funktion.

### 2.3 Bugtracker in Ordnung bringen

Doppelte ID auflösen, RANDNOTIZ-13 (Zeile 225) als durch P9 erledigt schließen,
Zusammenfassungstabelle zur einzigen Wahrheit über den offenen Bestand machen und vollständig
befüllen. Aufwand: eine halbe Stunde. Ohne diesen Schritt ist jede Priorisierung Raten.

---

## 3. Etappe 2 — das Fundament: Prüfung gegen konstruierte Wahrheit ✅ UMGESETZT 2026-08-20

Der Kern des Konzepts. Das Schwesterprojekt EDF-Analyzer hat dieses Fundament bereits
(`tests/test_analytic_groundtruth.py`, `tests/test_eeg_groundtruth.py`), NeuroVoice nie.
Dessen Leitsatz gilt hier unverändert:

> Was hier NICHT passiert: eine Formel neben der Implementierung nachbauen und beide
> vergleichen. Das zeigte nur, dass zwei Rechnungen übereinstimmen. Geprüft wird gegen Werte,
> die aus der Theorie oder aus der Konstruktion des Eingangssignals folgen.

Für jedes Kernmaß ein synthetisches Signal mit bekannter Antwort:

| Maß | Konstruiertes Signal | Erwartung |
|---|---|---|
| F0 | Sinus bekannter Frequenz | genau diese Frequenz |
| Jitter | exakt periodisches Signal; dann bekannte Periodenschwankung | ≈ 0; dann der konstruierte Wert |
| Shimmer | Amplitudenmodulation bekannter Tiefe | die konstruierte Tiefe |
| HNR | Ton plus Rauschen bekannter Leistung | das konstruierte Verhältnis |
| Formanten | synthetischer Vokal mit gesetzten Polen | die gesetzten Polfrequenzen |
| VSA / FCR | Formantwerte per Hand eingesetzt | analytisch nachgerechnet |
| **Pausen** | **Sprache mit exakt N eingefügten Stillen** | **`pause_count == N`** |
| **DDK** | **Impulsfolge mit exakt N Zyklen bei bekannter Rate** | **`n_cycles == N`, Rate bekannt** |
| **SNR** | **Rauschen bekannter Leistung, auf Vokal und auf Sprache** | **beide Male derselbe SNR** |

Die drei fett gesetzten Zeilen beantworten dabei zugleich drei offene Randnotizen: **17**
(Pausen), **13b** (DDK-Zyklen-Ambiguität) und **15** (SNR bei gehaltenen Vokalen). Dieselbe
Infrastruktur, die künftige Fehler verhindert, klärt also die aktuell offenen mit.

Dazu, nach dem Muster des Schwesterprojekts:

- **`tools/preflight.sh`** — bildet die CI lokal nach, vor jedem Push von Hand ausführbar.
- **GitHub Actions** — das Repo ist öffentlich, Actions sind kostenlos. Bisher existiert kein
  `.github/` im NeuroVoice-Repo.
- **Feste Seeds** für alle Zufallsreihen. Ein Test, der gelegentlich rot wird, wird irgendwann
  ignoriert — und ist dann schlimmer als keiner.

---

## 4. Etappe 3 — Regressionsschutz auf dem eigenen Referenzkorpus

Mit `IPH-KTRL-01` und `IPH-SIM-01` liegt erstmals ein **Paar auf identischer Aufnahmekette**
vor, dazu die SVD-Referenzfälle. Daraus wird ein Regressionstest: erwartete Werte einmal
eingefroren, Abweichung über Toleranz schlägt fehl.

Das greift genau in die heute gebaute Analyse-Versionierung: ändert sich ein Wert
**absichtlich**, wird `FEATURE_SCHEMA_VERSION` erhöht und die Referenz neu eingefroren.
Ändert er sich unabsichtlich, wird der Test rot. Damit wird die Versionsnummer von einer
Fleißaufgabe zu etwas, das sich selbst durchsetzt.

---

## 5. Etappe 4 — Datenintegrität an der Quelle

Zwei Prozess-Risiken sind heute erneut real geworden:

- **PROZESS-RISIKO-04** (Freitext-Dateinamen aus Sprachmemos): dreimal am Transportweg
  gescheitert, Benennung manuell nachgezogen.
- **PROZESS-RISIKO-05** (Task-Label und tatsächlicher Inhalt laufen auseinander): bisher nur
  durch manuelle Prüfung abgesichert.

Beide verschwinden weitgehend mit dem **M4A-Upload direkt in der App** (Backlog
„Self-Service-Upload, Schritt 4"): die Aufgabe wird beim Hochladen ausgewählt, der Inhalt
serverseitig konvertiert, kein Sync-Ordner und keine Dateinamen mehr im Spiel. `ffmpeg` liegt
bereits im Container.

Ergänzend als automatische Plausibilitätsprüfung beim Upload, aus der heutigen manuellen
Prüfung ableitbar: Stimmhaftigkeitsanteil über 85 % bei behauptetem gehaltenem Vokal, unter
75 % bei DDK, dazwischen bei Fließsprache — passt das nicht zusammen, Warnung statt stiller
Fehlablage.

---

## 6. Reihenfolge und Aufwand

| Etappe | Inhalt | Nutzen | Aufwand |
|---|---|---|---|
| 1 | Transkription bruchsicher, Pausenmaße ehrlich kennzeichnen, Tracker aufräumen | beseitigt die zwei benannten Probleme sofort | klein |
| 2 | Ground-Truth-Tests + CI + preflight | verhindert die ganze Fehlerklasse künftig | mittel, größter Hebel |
| 3 | Regressionstest auf Referenzkorpus | schützt bestehende Werte vor stiller Drift | klein, baut auf 2 auf |
| 4 | M4A-Upload + Inhalts-Plausibilitätsprüfung | beseitigt zwei Prozess-Risiken und den Transportweg | mittel |
| 5 | Restbestand: RANDNOTIZ-10/11/12/14, BEFUND-03 | Kosmetik | klein |

Etappe 2 vor Etappe 3, weil der Regressionstest ohne Testinfrastruktur keinen Ort hat.
Etappe 1 zuerst, weil sie das benannte Leid unmittelbar beendet.

---

## 7. Was bewusst nicht passiert

- **Kein Architektur-Umbau.** Job-Queue und Worker-Trennung funktionieren; nur die Randfälle
  fehlen.
- **Keine Vollabdeckung.** Ziel sind Tests für die Maße, die eine Zahl in den Bericht schreiben
  — nicht für jede Hilfsfunktion.
- **Keine neuen Parameter, solange die vorhandenen nicht abgesichert sind.** Die letzten
  Sessions haben Verständlichkeit, Geschlechtsschätzung, Spektralneigung und FCR ergänzt. Ein
  weiteres Maß hinzuzufügen, während drei bestehende nachweislich fragwürdig rechnen, vergrößert
  die Angriffsfläche, statt das Werkzeug besser zu machen.

## 8. Entschiedene Fragen

- **Pausenmaße während der Klärung**: ✅ entschieden 2026-08-20 — **sichtbar lassen, aber
  deutlich als „nicht validiert" kennzeichnen**. Umgesetzt in Kachel, Tabelle und Glossar.

---

## Anhang: Verifikation von Etappe 1 (2026-08-20, auf dem Server)

| Prüfung | Ergebnis |
|---|---|
| Cache-Pfad `/data/...` → schreibbares Ziel | `/derived/IPH-KTRL-01/….transcript.json` |
| Cache-Pfad `/derived/_uploads/...` unverändert | ja — 27 bestehende Caches bleiben gültig |
| **Echter Worker-Job auf dem vorher abstürzenden `/data`-Pfad** | **nach 42 s fertig, 27 Wörter, Cache geschrieben** |
| Atomares Schreiben, keine `.tmp`-Reste | keine |
| `worker_alive()` bei laufendem Worker | True |
| `worker_alive()` nach `docker stop` + 65 s | False |
| `worker_alive()` nach Neustart | True |
| Fehlende/kaputte Heartbeat-Datei | True (kein Fehlalarm) |
| Restart-Policy Worker/Dashboard | `always` |
| Pausenmaße in Tabelle/Kachel/Glossar | 4/4 als „nicht validiert" markiert |
| Jitter als Gegenprobe | unmarkiert, Status „im Normbereich" |
| Alle 7 Seiten laden ohne Exception | ja, HTTP 200 |

---

## Anhang B: Ergebnis von Etappe 2 (2026-08-20)

**183 Tests, 3 als bekannter Mangel markiert, Laufzeit 5,4 Sekunden.** Dateien: `tests/signale.py`,
`tests/test_analytic_groundtruth.py`, `tests/test_bekannte_schwaechen.py`,
`tests/test_parameter_registry.py`, `tools/preflight.sh`, `.github/workflows/test.yml`.

Die CI braucht weder Streamlit noch WhisperX noch Torch — geprüft werden Signalverarbeitung und
Parameter-Registry, und beides hängt nicht an der Oberfläche. Deshalb Sekunden statt Minuten.

### Was gegen konstruierte Wahrheit geprüft wird

| Maß | Sollwert aus der Konstruktion | Ergebnis |
|---|---|---|
| F0 | die synthetisierte Grundfrequenz | exakt (90/120/200 Hz) |
| Jitter | `2 × jitter_rel` (alternierende Perioden) | exakt, Verhältnis 1,000 in allen 4 Stufen |
| Shimmer | `2 × shimmer_rel` | exakt, Verhältnis 1,000 in allen 3 Stufen |
| HNR | konstruierter Rauschabstand | ±1,5 dB bei 5/10/20/30 dB |
| Formanten (F2) | gesetzte Polfrequenz | innerhalb 15 % |
| VSA / FCR | Handrechnung | exakt |
| Perfekt periodisch | Jitter/Shimmer = 0 | < 0,01 % |

### Was die Suite sofort geklärt hat

Alle drei offenen Messwert-Randnotizen — der eigentliche Zweck von Etappe 2:

- **RANDNOTIZ-17 (Pausen): Ursache bewiesen.** `compute_speech_metrics()` zählt bei einer
  Wortliste mit drei konstruierten Lücken korrekt drei Pausen. Bei einer lückenlosen Wortliste
  — dem WhisperX-Muster — null. Die Funktion ist in Ordnung, ihre Eingabe nicht.
- **RANDNOTIZ-18 (DDK): Zählfrage beantwortet.** `n_cycles` = Silben − 1, also eine Silbenrate.
  **Neuer Befund**: der Variationskoeffizient hat bei perfekt regelmäßiger Eingabe eine
  Eigenstreuung von 0,15–0,28 und kann kleine echte Unterschiede daher nicht auflösen.
- **RANDNOTIZ-15 (SNR): beziffert.** 25 dB konstruiert → 27,3 dB bei Sprache, 1,0 dB beim
  gehaltenen Vokal.

### Bewusste Entscheidungen

- **Perturbationstests laufen an der ungefilterten Pulsfolge.** Durch Formant-Resonatoren
  gefiltert, dämpft deren Nachschwingen die Alternation um einen konstanten Faktor (Shimmer
  0,8385 in allen Fällen) — ein physikalischer Effekt, kein Messfehler, der aber einen
  analytischen Sollwert unmöglich macht.
- **F1 wird nur bei offenen Vokalen auf einen Absolutwert geprüft.** Liegt F1 nahe an F0 und
  dessen ersten Harmonischen (/i/, /u/), überschätzt Praats Burg-Tracker es am synthetischen
  Signal deutlich. Das ist eine Grenze der Prüfung, kein belegter Fehler an echter Sprache —
  echte Vokale haben eine dichtere Formantstruktur. Statt eines Absolutwerts wird dort die
  **Topologie** des Vokaldreiecks geprüft, und genau die trägt VSA und FCR.
- **Kein Linter in der CI.** Ein Linter über gewachsenen Code würde die CI sofort rot färben
  und damit wertlos machen. Erst aufräumen, dann einschalten.

---

## Etappe 6 — Transkription wirtschaftlicher und einfacher betreiben (Notiz, 2026-10-07)

Nutzer-Wunsch nach dem Vorfall aus RANDNOTIZ-23: „Das müssen wir ökonomischer gestalten.
Wie können wir dafür sorgen, dass das Programm zuverlässiger und einfacher läuft?"

### Was tatsächlich teuer und fragil ist — gemessen, nicht vermutet

| Befund | Messung |
|---|---|
| **Modell wird bei JEDEM Aufruf neu geladen** | 42,3 s für eine **2,3-Sekunden**-Datei. Fast alles davon ist Laden, nicht Rechnen. `transcribe()` ruft `whisperx.load_model()` jedes Mal auf. |
| **Zwei getrennte Transkriptionswege** | Modul-Seiten über die Job-Queue, `views/testdaten.py` synchron im UI-Prozess. Nur der erste Weg ist von Heartbeat und Reclaim (RANDNOTIZ-19) abgedeckt. |
| **Modell in zwei Containern nötig** | weil der synchrone Weg im Dashboard läuft — 2,9 GB, die ohne geteiltes Volume doppelt geladen werden (genau der Fehler aus RANDNOTIZ-23). |
| **Start ist jedes Mal Handarbeit** | Nahezu jede Sitzung begann mit „nicht erreichbar", weil Docker Desktop nicht lief. |
| **Fortschrittsanzeige sagt das Falsche** | Deckel bei 90 % während der eigentlichen Arbeit. Technisch korrekt, praktisch irreführend — genau deshalb wirkte der Modelldownload wie ein Absturz. |

### Maßnahmen, nach Nutzen je Aufwand

**1. Nur noch ein Transkriptionsweg — alles über den Worker.**
`views/testdaten.py` auf `render_transcription_job()` umstellen, `transcribe_with_progress()`
danach löschen. Beseitigt vier Probleme auf einen Schlag: die Oberfläche blockiert nie mehr,
der Dashboard-Container braucht das Modell überhaupt nicht (schlankeres Image, kein
Cache-Volume dort), es gibt nur noch einen Pfad zu pflegen, und hängengebliebene Aufträge sind
vollständig vom Reclaim abgedeckt. **Größter struktureller Gewinn.**

**2. Modell im Worker im Speicher halten.**
Der Worker ist ein dauerhaft laufender Prozess — genau der richtige Ort. Einmal laden, dann
wiederverwenden. Aus 42 s werden für jede weitere Datei wenige Sekunden. Preis: das Modell
bleibt dauerhaft im Speicher (int8, also deutlich unter den 2,9 GB auf Platte). Auf dem Server
mit 7-GB-Limit unproblematisch; lokal eng, aber der Worker hält dann eben nur das Modell.
Falls nötig: nach längerer Untätigkeit wieder freigeben.

**3. Ehrliche Phasenanzeige statt Schätzbalken.**
„Modell wird geladen (einmalig)" → „Transkribiert" statt eines Prozentwerts, der bei 90 %
klebt. Billigste Maßnahme überhaupt und hätte diesen ganzen Vorfall verhindert.

**4. Modellwahl über eine Umgebungsvariable** (`large-v3` auf dem Server, kleineres Modell
lokal). `DEFAULT_MODEL` ist derzeit hart verdrahtet.

⚠️ **Zwei Konsequenzen, die das NICHT zu einer Kleinigkeit machen:**
- Ein anderes Modell liefert andere WER/CER-Werte. Das ist eine Änderung an einer Messgröße
  und verlangt eine Erhöhung von `FEATURE_SCHEMA_VERSION`.
- **Der Transkript-Cache ist nicht nach Modell benannt** (`<datei>.transcript.json`). Würde man
  das Modell umstellen, läse die App stillschweigend ein Transkript des anderen Modells aus dem
  Cache. Der Cache-Name müsste das Modell enthalten — sonst ist diese Maßnahme ein Datenfehler
  mit Ansage.

**5. Ein Startbefehl** (`tools/start.sh`): Docker Desktop starten falls nötig, Compose
hochfahren, auf den Health-Status warten, URL ausgeben. Nimmt die wiederkehrende Handarbeit
heraus, die jede Testsitzung eingeleitet hat.

**6. Optional: Modell beim Worker-Start vorladen**, damit nicht der erste Auftrag die Ladezeit
trägt. Sinnvoll erst zusammen mit Maßnahme 2.

### Was bewusst NICHT geändert wird

**`large-v3` bleibt auf dem Server das Standardmodell.** Genauigkeit vor Geschwindigkeit war
eine bewusste Nutzer-Entscheidung, und der eigentliche Anwendungsfall — dysarthrische Sprache —
ist genau der, bei dem ein kleineres Modell zuerst nachgibt. Gespart wird an der Betriebsweise
(einmal laden statt immer wieder), nicht an der Genauigkeit.

### Reihenfolge

3 → 1 → 2 → 5 → 4. Erst die billige Anzeige-Korrektur, dann die Wegvereinheitlichung (sie macht
Maßnahme 2 überhaupt sinnvoll), dann das Speicherhalten, dann der Startkomfort. Die Modellwahl
zuletzt, weil sie als einzige die Messwerte berührt und Cache-Arbeit nach sich zieht.

---

## Etappe 7 — Die Lücke, die das externe Review gefunden hat (2026-12-29)

Anlass: Ein externes Review zur geplanten DGKN-Einreichung meldete drei Fehler. Alle drei waren
am Stand `1f40556` im Code nachprüfbar und bestätigt, alle drei verfälschten ausgegebene Werte,
und **keiner** wurde von den damals 238 Tests berührt (RANDNOTIZ-25, -26, -27).

### Der gemeinsame Nenner — und er ist nicht „zu wenig getestet"

Die Suite war an den Stellen, die sie abdeckt, gut: Ground-Truth-Signale für die
Signalverarbeitung, eine Registry-Prüfung für die Parameter, konstruierte Konstellationen für
die Einstufung der Marker — an den echten SVD-Fällen sogar in der klinisch bekannten
Reihenfolge. Alle drei Fehler lagen **außerhalb** dieser Stellen, und zwar systematisch:

| | geprüft war | ungeprüft war |
|---|---|---|
| RANDNOTIZ-25 | ob ein Wertepaar richtig eingestuft wird | **welche Sitzung** die Referenz ist |
| RANDNOTIZ-26 | dieselbe Einstufung | **welche zwei Werte** einander zugeordnet werden |
| RANDNOTIZ-27 | ob die DDK-Zyklen richtig gezählt werden | **worauf** die Zählung bezogen wird |

**Die Lehre: geprüft war die Rechnung, nicht die Zuleitung.** Jeder Kennwert hat zwei Teile —
eine Formel und die Frage, welche Größen überhaupt hineingehen. Tests, die nur Eingaben
einsetzen, die der Test selbst von Hand gebaut hat, prüfen die Formel und setzen die Zuleitung
als richtig voraus. Genau dort saßen alle drei Fehler. Ein Maß kann aus richtig gezählten
Ereignissen und einer falschen Bezugsgröße bestehen (RANDNOTIZ-27), und eine fehlerfreie
Einstufung kann auf dem falschen Vergleichspaar beruhen (RANDNOTIZ-26).

Das ist die Fortsetzung von Abschnitt 1.B dieses Dokuments mit umgekehrtem Vorzeichen: dort
fehlte ein Prüfmaßstab für die Messwerte, hier fehlte einer für ihre **Herkunft**.

### Zwei konkrete Hürden, die das begünstigt haben

- **`core/session_store.py` war nicht importierbar**, solange `streamlit` dort auf Modulebene
  stand — die Suite läuft ausdrücklich ohne streamlit (`tests/requirements.txt`). Eine Datei,
  die man nicht importieren kann, testet niemand. Der Import steht jetzt in den drei Funktionen,
  die ihn brauchen, wie in `core/report_export.py` schon zuvor. **Allgemeine Regel daraus:**
  Module mit Auswahl- oder Rechenlogik dürfen `streamlit` nur innerhalb der Funktionen
  importieren, die die Oberfläche wirklich anfassen.
- **Reihenfolgeabhängigkeit ist unsichtbar**, solange ein Test nur eine Reihenfolge durchspielt.
  Die neuen Tests zur Marker-Referenz prüfen deshalb **alle vier** Kombinationen aus
  Aufnahmereihenfolge in Voraufnahme und laufender Sitzung; am Ursprungscode liefern zwei davon
  gegensätzliche Befunde aus identischen Messdaten.

### Was daraus für künftige Tests folgt

1. **Zuleitung mitprüfen, nicht nur die Formel.** Wo eine Auswahl stattfindet (welcher Versuch,
   welche Sitzung, welcher Vergleichswert), gehört ein Test auf die **Auswahl**, nicht nur auf
   das Ergebnis der nachfolgenden Rechnung. `tests/test_referenzauswahl.py` arbeitet dafür auf
   echten Sitzungsdateien im Format von `save_session_snapshot()`, nicht auf vereinfachten
   Eigenformaten — sonst prüft der Test seine eigene Annahme.
2. **Jede Bezugsgröße eines Maßes braucht eine eigene Zusicherung.** „Pro Sekunde" ist eine
   Behauptung über den Nenner und muss wie der Zähler geprüft werden.
3. **Stille Lücken sind kein Normalbefund.** Fehlt ein Vergleichswert, muss das ausgegeben
   werden; „0 von 0 Markern auffällig" darf nicht wie Unauffälligkeit aussehen. Dafür gibt es
   jetzt `ohne_referenz` je Box.
4. **Reihenfolge- und Zeitstempel-Abhängigkeiten gezielt durchspielen**, weil sie an echten
   Daten je nur in einer Ausprägung auftreten und dort nie auffallen.

Stand danach: **261 Tests + 1 bekannter Mangel**, Preflight grün.

### Noch offen aus dieser Etappe

- **DDK-Schwellen an echten Aufnahmen nachprüfen.** `ddk_rate_zones()` passt jetzt erst zur
  Rechnung (die Literaturwerte sind Silben *pro gesprochener Sekunde*) und wurde deshalb
  bewusst nicht verschoben — nachzusehen ist, wie sich echte Aufnahmen unter der korrigierten
  Rechnung verteilen.
- **Mehrere DDK-Sequenzen in einer Aufnahme** (RANDNOTIZ-22) bleiben unberührt: Pausen
  *innerhalb* des Sprechintervalls senken die Rate weiterhin. Ob eine solche Aufnahme überhaupt
  eine einzelne Rate ausweisen darf, ist weiter offen.
- **Sitzungs-Identität (RANDNOTIZ-28) — behoben am 2026-12-30, mit einer Lehre.** Die
  Sichtprüfung nach dem Container-Neubau hatte gezeigt, dass jeder Seitenwechsel eine neue
  Sitzungs-ID erzeugte; der Fehler saß vor der hier korrigierten Referenzauswahl, in
  `get_session_id()`. Er belegt zuerst den Wert der Sichtprüfung — gefunden hat ihn kein Test,
  sondern ein Blick auf die laufende Oberfläche.

  **Die Lehre geht aber weiter als die beiden Hürden oben.** Dort ging es darum, dass eine Datei
  nicht *importierbar* war. Hier war die Entscheidung nicht *trennbar*: `get_session_id()`
  bestand aus vier Zeilen, die ausschließlich `st.query_params` anfassten. Es gab keinen Kern,
  den ein Test hätte greifen können — nicht weil niemand ihn geprüft hätte, sondern weil keiner
  existierte. **Regel daraus:** wo eine Entscheidung fällt (welche Sitzung, welcher Versuch,
  welcher Vergleichswert), gehört sie in eine reine Funktion mit einem dünnen Oberflächenmantel
  darum — nicht in den Oberflächenaufruf selbst. Das ist die Fortsetzung von Punkt 1 („Zuleitung
  mitprüfen") um die Frage, was überhaupt prüfbar *gebaut* ist.

  `tests/test_sitzungs_identitaet.py` prüft seither beides: fünf Fälle der reinen
  `bestimme_session_id()` und fünf des Mantels, für die ein streamlit-Doppel in `sys.modules`
  geschoben wird. Der zuvor erwogene Weg über `streamlit.testing.v1.AppTest` hätte streamlit in
  `tests/requirements.txt` gebracht — Minuten statt Sekunden im CI — und war dafür nicht nötig.
  Dass das Doppel überhaupt greift, liegt an der ersten Hürde oben: `streamlit` wird erst
  *innerhalb* der Funktionen importiert.

  **Offen bleibt die Frage dahinter, und sie ist fachlich, nicht technisch:** ob die Sitzungs-ID
  dauerhaft aus der URL geführt werden soll oder an die Proband:innen-Zuordnung gebunden gehört.
  Der zweite Weg verlangt eine Festlegung, wann für dieselbe Person eine *neue* Sitzung beginnt;
  die Korrektur verbaut ihn nicht.

  **Entschieden ist dagegen der Umgang mit den Altdaten, und zwar mit einem dritten Weg:** die
  15 Bestandsdateien, die in Wahrheit fünf Sitzungen sind, werden *nicht* zusammengeführt,
  sondern in der Referenzauswahl ausgefiltert (`_reichhaltigste_je_aufnahmezeitpunkt()`, je
  Aufnahmezeitpunkt bleibt die vollständigste Fassung). Das ist umkehrbar, lässt die
  Originaldateien unangetastet und greift auch für Fragmente, die vor der Korrektur entstanden
  sind — eine einmalige Bereinigung täte das nicht. **Der eigentliche Befund bleibt davon
  unberührt:** im ganzen Bestand existiert keine echte Voraufnahme, die Marker sind also noch
  nie gegen eine wirklich frühere Aufnahme gelaufen. Das kann kein Filter heilen, dafür braucht
  es eine zweite reale Aufnahme.
- **Perturbationsmasse auf zu kurzer Phonation (RANDNOTIZ-29) — behoben am 2026-12-30.** Der
  Fund, der die Kette dieser Etappe abschließt, und der einzige, der nicht aus einem Review und
  nicht aus einem Test kam, sondern aus einer **Auswertung echter Wiederholungsmessungen**. Sie
  wurde erst möglich, nachdem RANDNOTIZ-28 geklärt hatte, dass der Bestand aus einer einzigen
  gesunden Person an drei Tagen besteht. Die Hälfte der aussagefähigen Vergleiche erzeugte
  Marker, bis hin zur höchsten Stufe — Ursache war nicht die Stimme, sondern eine Phonation von
  unter einer Sekunde, auf der Jitter und Shimmer nichts Stabiles messen können.

  **Die Regel daraus ergänzt Punkt 1 um eine Stufe.** „Zuleitung mitprüfen" hieß bisher: prüfen,
  ob der richtige Wert ankommt. Jetzt kommt davor: **prüfen, ob überhaupt genug Signal da war,
  um den Wert zu bilden.** Ein Kennwert, der aus zu wenig Messung entsteht, ist nicht falsch
  berechnet — er ist gar keine Messung. Wo das vorkommen kann, gehört eine Verwertbarkeitsgrenze
  neben den Kennwert, und die Lücke muss sichtbar bleiben statt als „unauffällig" durchzugehen.

  Offen bleibt dabei zweierlei: ob so kurz phoniert wurde oder ob die Segmenterkennung zu stark
  beschneidet (die Dateien sind länger als die gemessene MPT, was für das Zweite spricht), und
  warum eine gesunde Stimme 12 bis 18 % Stimmabbrüche zeigt. `recording_setup` ist zudem in
  allen Sitzungen leer, ein Setup-Unterschied also nicht auszuschließen.
- **`views/gesamtbericht.py` und `core/shared.py` sind weiterhin ungetestet** — Streamlit-Code
  läuft ohne Oberfläche nicht. Die PDF-/Excel-Pfade wurden stattdessen von Hand im laufenden
  Container gegen echte fpdf2/pandas durchgerechnet. Eine dauerhafte Lösung (`streamlit.testing`
  oder Trennung von Logik und Darstellung) ist nicht entschieden.
