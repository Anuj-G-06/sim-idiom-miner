from collections.abc import Buffer

isinstance(b"xy", Buffer)
issubclass(bytes, Buffer)
issubclass(memoryview, Buffer)
isinstance("xy", Buffer)
issubclass(str, Buffer)
