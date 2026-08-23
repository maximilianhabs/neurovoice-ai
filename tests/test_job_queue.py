"""Job-Queue: verwaiste Jobs und Worker-Lebenszeichen.

Anlass (2026-08-23, lokales Testen durch den Nutzer): Der Worker startete mitten in einer
Transkription neu. Der Job blieb dadurch fuer immer auf "running", waehrend der neue
Worker-Prozess nur nach "pending" sucht -- die Oberflaeche zeigte einen Fortschrittsbalken, der
bei 8% einfror. Der Heartbeat aus Etappe 1 half nicht: der neu gestartete Worker meldet sich ja
wieder. In den Jobdateien fand sich zudem ein solcher Waisenjob von vor sieben Tagen.
"""

import json
import os

import pytest


@pytest.fixture
def jobs_dir(tmp_path, monkeypatch):
    """Job-Verzeichnis auf einen temporaeren Ordner umbiegen."""
    import core.job_queue as jq
    verzeichnis = tmp_path / "_jobs"
    verzeichnis.mkdir()
    monkeypatch.setattr(jq, "JOBS_DIR", str(verzeichnis))
    monkeypatch.setattr(jq, "HEARTBEAT_FILE", str(verzeichnis / "_worker_heartbeat.json"))
    return jq


def _lies(jq, job_id):
    with open(os.path.join(jq.JOBS_DIR, f"{job_id}.json"), encoding="utf-8") as f:
        return json.load(f)


def test_haengengebliebener_job_wird_zurueckgeholt(jobs_dir):
    jq = jobs_dir
    job_id = jq.submit_job("transcription", {"audio_path": "/data/x.wav"})
    jq.mark_running(job_id, progress=8)
    assert _lies(jq, job_id)["status"] == jq.STATUS_RUNNING

    zurueckgeholt = jq.reclaim_stale_jobs()

    assert zurueckgeholt == [job_id]
    danach = _lies(jq, job_id)
    assert danach["status"] == jq.STATUS_PENDING
    assert danach["progress"] == 0
    # ...und er wird auch wirklich wieder vom Worker gesehen:
    assert [j["job_id"] for j in jq.list_pending_jobs()] == [job_id]


def test_fertige_und_wartende_jobs_bleiben_unberuehrt(jobs_dir):
    jq = jobs_dir
    fertig = jq.submit_job("transcription", {"audio_path": "/a.wav"})
    jq.mark_done(fertig, {"text": "ok"})
    wartend = jq.submit_job("transcription", {"audio_path": "/b.wav"})

    assert jq.reclaim_stale_jobs() == []
    assert _lies(jq, fertig)["status"] == jq.STATUS_DONE
    assert _lies(jq, wartend)["status"] == jq.STATUS_PENDING


def test_wiederholt_abstuerzender_job_wird_zum_fehler_statt_zur_endlosschleife(jobs_dir):
    """Ohne Obergrenze entstuende: Absturz -> Neustart -> derselbe Job -> Absturz. Der Nutzer
    saehe nie eine Fehlermeldung, nur einen ewig hängenden Balken."""
    jq = jobs_dir
    job_id = jq.submit_job("transcription", {"audio_path": "/kaputt.wav"})

    for _ in range(jq.MAX_RECLAIMS):
        jq.mark_running(job_id, progress=5)
        assert jq.reclaim_stale_jobs() == [job_id]

    jq.mark_running(job_id, progress=5)
    assert jq.reclaim_stale_jobs() == []          # nicht noch einmal zurueckgeholt

    danach = _lies(jq, job_id)
    assert danach["status"] == jq.STATUS_ERROR
    assert "unterbrochen" in danach["error_message"]


def test_heartbeat_datei_wird_beim_zurueckholen_nicht_angefasst(jobs_dir):
    """Die Heartbeat-Datei liegt im selben Verzeichnis und darf nicht als Job gelten."""
    jq = jobs_dir
    jq.write_heartbeat()
    job_id = jq.submit_job("transcription", {"audio_path": "/a.wav"})
    jq.mark_running(job_id)

    assert jq.reclaim_stale_jobs() == [job_id]
    assert jq.worker_alive() is True
