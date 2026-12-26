"""The order simulator when the database goes away and comes back."""
import asyncio
import logging

from sqlalchemy.exc import OperationalError

from app import main


def test_an_outage_is_logged_once_and_the_simulator_recovers(monkeypatch, caplog):
    calls = []

    def tick():
        calls.append(1)
        if len(calls) in (2, 3, 4):
            raise OperationalError("select 1", {}, Exception("Connection refused"))
        return 0
    monkeypatch.setattr(main, "_tick", tick)

    async def go():
        task = asyncio.create_task(main._simulator(0.005))
        while len(calls) < 6:
            await asyncio.sleep(0.005)
        task.cancel()
    with caplog.at_level(logging.WARNING, logger="twiggy"):
        asyncio.run(asyncio.wait_for(go(), 10))
    said = [r.getMessage() for r in caplog.records if r.name == "twiggy"]
    assert len(said) == 2 and "Cannot reach PostgreSQL" in said[0] and "Database is back" in said[1]
    assert not any(r.exc_info for r in caplog.records)  # no stack traces for a known condition
    assert ":twiggy@" not in " ".join(said)  # and never the password
