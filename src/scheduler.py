import asyncio
import logging
import random
from typing import Awaitable, Callable


logger = logging.getLogger(__name__)


async def run_hourly(
    task: Callable[[], Awaitable[None]],
    interval_minutes: int,
    jitter_seconds: int,
) -> None:
    # Run the first task immediately
    logger.info("Running first search immediately...")
    try:
        await task()
    except Exception as e:
        logger.exception("Scheduled task failed: %s", e)
    
    # Then continue with hourly schedule
    while True:
        # Sleep until next tick with jitter
        base = interval_minutes * 60
        jitter = random.randint(0, jitter_seconds)
        logger.info(f"Waiting {base + jitter} seconds until next search...")
        await asyncio.sleep(base + jitter)
        try:
            await task()
        except Exception as e:
            logger.exception("Scheduled task failed: %s", e)


