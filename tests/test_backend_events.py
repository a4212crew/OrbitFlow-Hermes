"""Synthetic live SSE tests without sockets, devices or a buffering HTTP client."""
import asyncio

from orbitflow.backend.events import stream_events


def run_scenario(scenario):
    # This sandbox does not reliably wake the selector from another thread.
    # A timer lets real AnyIO offload completions run; no DB/offload mock.
    async def wrapped():
        async def pulse():
            while True:
                await asyncio.sleep(0.01)
        task = asyncio.create_task(pulse())
        try:
            await scenario()
        finally:
            task.cancel()
    asyncio.run(wrapped())


class Request:
    disconnected = False

    async def is_disconnected(self):
        return self.disconnected


class Journal:
    def __init__(self):
        self.rows = []
        self.state = 'running'
        self.reads = 0

    def events(self, job, after):
        self.reads += 1
        return [row for row in self.rows if row['event_id'] > after][:1000]

    def get(self, job):
        return {'state': self.state}

    def append(self, event_id):
        self.rows.append({'event_id': event_id, 'kind': 'state', 'state': self.state})


def test_live_tail_reconnect_terminal_and_nonblocking_reads():
    async def scenario():
        journal, request = Journal(), Request()
        stream = stream_events(journal, 'job', 0, request, lambda: None, poll_seconds=0)
        assert 'retry:' in await anext(stream)
        assert 'heartbeat' in await anext(stream)
        # Append after connection: this is live delivery, not a finite response.
        journal.append(10)
        assert 'id: 10\n' in await anext(stream)
        await stream.aclose()
        journal.state = 'completed'
        journal.append(14)  # Global journal IDs need not be contiguous per job.
        replay = [item async for item in stream_events(journal, 'job', 10, request, lambda: None)]
        assert len(replay) == 2 and 'id: 14\n' in replay[1]
    run_scenario(scenario)


def test_slow_consumer_does_not_prefetch_pages_and_disconnect_stops():
    async def scenario():
        journal, request = Journal(), Request()
        for i in range(1, 1502):
            journal.append(i)
        stream = stream_events(journal, 'job', 0, request, lambda: None)
        await anext(stream)
        assert journal.reads == 0
        assert 'id: 1\n' in await anext(stream)
        assert journal.reads == 1
        request.disconnected = True
        assert [item async for item in stream] == []
        assert journal.reads == 1
        request.disconnected = False
        journal.state = 'completed'
        remaining = [item async for item in stream_events(journal, 'job', 1, request, lambda: None)]
        assert len(remaining) == 1501 and 'id: 1501\n' in remaining[-1]
    run_scenario(scenario)


def test_auth_revocation_and_connection_lifetime():
    async def scenario():
        journal, request = Journal(), Request()
        def revoked():
            raise ValueError('private authentication detail')
        frames = [item async for item in stream_events(journal, 'job', 0, request, revoked)]
        assert 'authorization_expired' in frames[-1]
        assert 'private' not in ''.join(frames)
        assert journal.reads == 0
        assert len([item async for item in stream_events(
            journal, 'job', 0, request, lambda: None, lifetime_seconds=0)]) == 1
    run_scenario(scenario)


def test_terminal_commit_between_empty_page_and_status_is_drained():
    class RacingJournal(Journal):
        def get(self, job):
            self.state = 'completed'
            if not self.rows:
                self.append(8)
            return super().get(job)
    async def scenario():
        frames = [item async for item in stream_events(
            RacingJournal(), 'job', 0, Request(), lambda: None)]
        assert 'id: 8\n' in frames[-1]
    run_scenario(scenario)
