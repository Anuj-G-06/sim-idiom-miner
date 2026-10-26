async def gen():
    try:
        yield
    finally:
        await asyncio.sleep(1)   # Can use 'await'.

        yield                    # Cannot use 'yield',
                                 # this line will trigger a
                                 # RuntimeError.
