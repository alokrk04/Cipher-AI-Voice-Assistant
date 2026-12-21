"""Synthetic scheduling benchmark. Run from backend with python -m scripts.bench_stream."""
import asyncio
import json
from statistics import median, quantiles
from time import perf_counter

from services.streaming import consume


async def trial():
    started = perf_counter()
    times = []

    async def frames():
        for i in range(20):
            await asyncio.sleep(0.01)
            yield json.dumps({"response": "Hello. " if i == 2 else "word ", "done": i == 19})

    async def mock_speech(_):
        times.append(1000 * (perf_counter() - started))

    await consume(frames(), mock_speech)
    return times[0], 1000 * (perf_counter() - started)


async def main():
    first, done = zip(*[await trial() for _ in range(30)])
    for label, values in (("first_fragment", first), ("complete", done)):
        print(f"{label} p50={median(values):.1f}ms p95={quantiles(values, n=20, method='inclusive')[18]:.1f}ms")


if __name__ == "__main__":
    asyncio.run(main())
