"""在同步 pytest 测试里各运行一个事件循环，不需要安装额外插件。"""

import asyncio
from unittest.mock import AsyncMock, call

import pytest
from e11a_pipeline import Report, run_batch
from e11b_deadline import load


# region replay
def test_replay_only_failure():
    read = AsyncMock(side_effect=["标题 A", TimeoutError(), "标题 C", "标题 B"])

    async def scenario():
        report = Report()
        await run_batch([1, 2, 3], read, report, workers=1)
        assert report.success == {1: "标题 A", 3: "标题 C"}
        assert report.failed == {2: "timeout"}

        retried = Report()
        await run_batch(report.failed, read, retried, workers=1)
        assert retried.success == {2: "标题 B"}
        assert not retried.failed

    asyncio.run(scenario())
    assert read.await_args_list == [call(1), call(2), call(3), call(2)]


# endregion replay


# region limits
def test_bounds_and_backpressure():
    async def scenario():
        entered = asyncio.Event()
        release = asyncio.Event()
        report = Report()
        offered = []

        def source():
            for key in range(100):
                offered.append(key)
                yield key

        async def read(key):
            if report.active == 2:
                entered.set()
            await release.wait()
            return str(key)

        async with asyncio.timeout(5):
            task = asyncio.create_task(run_batch(source(), read, report, capacity=2))
            await entered.wait()
            assert report.active == 2
            assert len(offered) <= 5
            release.set()
            await task
        assert report.peak_waiting == report.peak_active == 2
        assert report.blocked > 0
        assert report.active == 0
        assert len(report.success) == 100

    asyncio.run(scenario())


# endregion limits


def test_cancel_full_queue():
    async def scenario():
        entered = asyncio.Event()
        released = []
        report = Report()

        async def hold(key):
            try:
                entered.set()
                await asyncio.Event().wait()
            finally:
                released.append(key)

        async with asyncio.timeout(5):
            job = asyncio.create_task(run_batch(range(100), hold, report, workers=1, capacity=1))
            await entered.wait()
            job.cancel()
            with pytest.raises(asyncio.CancelledError):
                await job
        assert released == [0]
        assert report.active == 0
        assert not report.failed and not report.success

    asyncio.run(scenario())


def test_programming_error_stops_producer():
    async def scenario():
        report = Report()
        read = AsyncMock(side_effect=TypeError("wrong input"))
        async with asyncio.timeout(5):
            with pytest.raises(ExceptionGroup) as exc:
                await run_batch(range(1000), read, report, workers=1, capacity=1)
        assert isinstance(exc.value.exceptions[0], TypeError)
        assert not report.failed and report.active == 0

    asyncio.run(scenario())


@pytest.mark.parametrize("workers,capacity", [(0, 2), (1, 0), (-1, 1)])
def test_invalid_limits(workers, capacity):
    with pytest.raises(ValueError):
        asyncio.run(run_batch([], AsyncMock(), Report(), workers=workers, capacity=capacity))


def test_deadline_cleanup():
    async def scenario():
        gate = asyncio.Semaphore(1)
        cleanup = []
        now = asyncio.get_running_loop().time
        with pytest.raises(TimeoutError):
            await load(gate, now() + 0.02, cleanup)
        assert not gate.locked() and cleanup == ["release"]
        async with gate:
            with pytest.raises(TimeoutError):
                await load(gate, now() + 0.02, cleanup)
        assert cleanup == ["release"]

    asyncio.run(scenario())
