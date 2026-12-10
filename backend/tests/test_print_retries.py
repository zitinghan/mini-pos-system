from unittest.mock import Mock

from app.database.db import transaction
from app.models.entities import PrintJob, PrinterConfiguration, TableSession, now
from app.printing import worker
from app.schemas.requests import PrinterSettings


def queue_network_jobs(*table_ids):
    with transaction() as db:
        config = db.get(PrinterConfiguration, 1)
        config.config = PrinterSettings(mode='network', host='192.168.0.9').model_dump()
        sessions, jobs = {}, []
        for table_id in table_ids:
            session = sessions.get(table_id)
            if session is None:
                session = sessions[table_id] = TableSession(table_id=table_id)
                db.add(session)
                db.flush()
            job = PrintJob(session_id=session.id, routing_group='KITCHEN', ticket={
                'table': f'T{table_id:02}', 'time': now(),
                'items': [{'name': 'Fries', 'quantity': 1, 'modifiers': []}],
            })
            db.add(job)
            jobs.append(job)
        db.flush()
        return [job.id for job in jobs]


def advance_to_retry(monkeypatch, job_id):
    with transaction() as db:
        retry_at = db.get(PrintJob, job_id).retry_at
    assert retry_at is not None
    monkeypatch.setattr(worker, 'now', lambda: retry_at)


def test_connection_retry_preserves_ticket_and_ordering(monkeypatch):
    original, add_on, other_table = queue_network_jobs(5, 5, 6)
    monkeypatch.setattr(worker, 'now', lambda: '2000-01-01T00:00:00+00:00')
    other_printer, recovered_printer, add_on_printer = Mock(), Mock(), Mock()
    connect = Mock(side_effect=[TimeoutError('connection timed out'), other_printer, recovered_printer, add_on_printer])
    monkeypatch.setattr(worker, 'socket', Mock(create_connection=connect))

    assert worker.run_once()
    with transaction() as db:
        job = db.get(PrintJob, original)
        assert (job.status, job.attempts, job.connect_retries) == ('PENDING', 1, 1)
        assert job.retry_at is not None

    assert worker.run_once()  # A waiting retry does not hold up another table.
    other_printer.sendall.assert_called_once()
    with transaction() as db:
        assert db.get(PrintJob, other_table).status == 'SENT'
        assert db.get(PrintJob, add_on).status == 'PENDING'
    assert not worker.run_once()  # The add-on must wait for its original ticket.

    advance_to_retry(monkeypatch, original)
    assert worker.run_once()
    recovered_printer.sendall.assert_called_once()
    with transaction() as db:
        job = db.get(PrintJob, original)
        assert (job.status, job.attempts, job.reprint, job.error, job.retry_at) == ('SENT', 2, False, None, None)
    assert worker.run_once()
    add_on_printer.sendall.assert_called_once()
    assert connect.call_count == 4


def test_connection_retries_stop_after_three_attempts(monkeypatch):
    [job_id] = queue_network_jobs(5)
    unreachable = OSError('host unreachable')
    unreachable.winerror = 10065
    connect = Mock(side_effect=unreachable)
    monkeypatch.setattr(worker, 'socket', Mock(create_connection=connect))

    assert worker.run_once()
    for _ in range(2):
        advance_to_retry(monkeypatch, job_id)
        assert worker.run_once()

    assert not worker.run_once()
    assert connect.call_count == 3
    with transaction() as db:
        job = db.get(PrintJob, job_id)
        assert (job.status, job.attempts, job.connect_retries) == ('FAILED', 3, 2)
        assert job.retry_at is None
        assert job.error == 'host unreachable'


def test_send_timeout_does_not_retry_a_potentially_delivered_ticket(monkeypatch):
    [job_id] = queue_network_jobs(5)
    printer = Mock()
    printer.sendall.side_effect = TimeoutError('send timed out')
    connect = Mock(return_value=printer)
    monkeypatch.setattr(worker, 'socket', Mock(create_connection=connect))

    assert worker.run_once()
    assert not worker.run_once()
    connect.assert_called_once()
    printer.sendall.assert_called_once()
    with transaction() as db:
        job = db.get(PrintJob, job_id)
        assert (job.status, job.attempts, job.connect_retries) == ('UNKNOWN', 1, 0)
        assert job.retry_at is None
