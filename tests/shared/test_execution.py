from __future__ import annotations

import threading

import pytest

from laitoxx.shared.execution import JobControl, OperationCancelled, OperationIssue, ProgressEvent, emit_progress


def test_fresh_job_passes_checkpoints():
    control = JobControl()
    control.checkpoint()
    assert not control.cancelled
    assert not control.paused


def test_cancel_raises_at_checkpoint():
    control = JobControl()
    control.cancel()
    with pytest.raises(OperationCancelled):
        control.checkpoint()


def test_pause_is_ignored_after_cancel():
    control = JobControl()
    control.cancel()
    control.pause()
    assert not control.paused


def _blocked_worker(control):
    reached = threading.Event()
    outcome: list[str] = []

    def work():
        reached.set()
        try:
            control.checkpoint()
            outcome.append("resumed")
        except OperationCancelled:
            outcome.append("cancelled")

    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    assert reached.wait(5)
    return thread, outcome


def test_pause_blocks_until_resume():
    control = JobControl()
    control.pause()
    thread, outcome = _blocked_worker(control)
    thread.join(0.3)
    assert thread.is_alive()
    control.resume()
    thread.join(5)
    assert outcome == ["resumed"]


def test_cancel_releases_paused_worker():
    control = JobControl()
    control.pause()
    thread, outcome = _blocked_worker(control)
    control.cancel()
    thread.join(5)
    assert outcome == ["cancelled"]


def test_emit_progress_delivers_and_isolates_callback_errors():
    received: list[ProgressEvent] = []
    event = ProgressEvent("scan", completed=1, total=4, message="m", item="x")
    emit_progress(received.append, event)
    emit_progress(None, event)

    def broken(_event):
        raise RuntimeError("callback failure")

    emit_progress(broken, event)
    assert received == [event]


def test_value_objects_serialize_to_dicts():
    assert ProgressEvent("phase").to_dict() == {"phase": "phase", "completed": 0, "total": 0, "message": "", "item": ""}
    assert OperationIssue("dns", "timeout").to_dict() == {
        "source": "dns",
        "message": "timeout",
        "code": "provider_error",
        "recoverable": True,
    }
