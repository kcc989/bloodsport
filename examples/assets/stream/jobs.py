"""Test caller for the Linux process adapter. Files are trusted local fixtures."""
import asyncio
from pathlib import Path
from statistics import median
import tempfile
from time import perf_counter

INPUTS = {"manifest.json":4096, "material.json":4096, "texture.bmas":320,
          "mesh.bmas.zlib":262144, "clip.bmas.zlib":262144}
OUTPUTS = {"rgba.bin":256, "indices.bin":61440*4, "bend.bin":10280*32, "reverse.bin":10280*32}


def bounded(path, limit):
    with path.open("rb") as stream:
        data = stream.read(limit+1)
    if not 0 < len(data) <= limit:
        raise ValueError(path.name)
    return data


async def load(executable, source, started, corrupt=False):
    # Only a successful process can publish bytes. Cancelling an asyncio
    # task during decode kills and reaps its private child before cleanup.
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        for name, limit in INPUTS.items():
            data = bounded(source/name,limit)
            if corrupt and name == "clip.bmas.zlib":
                data = data[:-1]
            (stage/name).write_bytes(data)
        process = await asyncio.create_subprocess_exec(executable,cwd=stage,
            stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL)
        try:
            process.stdin.write(b"zlib")
            process.stdin.close()
            if await process.stdout.readline() != b"decoding\n":
                raise ValueError("bad inputs")
            started.set()
            if await process.wait() != 0:
                raise ValueError("decode failed")
            timing = (await process.stdout.read()).decode().strip()
            result = {name:bounded(stage/name,n) for name,n in OUTPUTS.items()}
            if any(len(result[name]) != n for name,n in OUTPUTS.items()):
                raise ValueError("short result")
            return result,timing
        finally:
            if process.returncode is None:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
                await process.wait()


async def check(source, trials):
    executable = source.parent / "sample"
    started = asyncio.Event()
    pending = asyncio.create_task(load(executable,source,started))
    await asyncio.wait_for(started.wait(),10)
    pending.cancel()
    try:
        await pending
    except asyncio.CancelledError:
        pass
    else:
        raise AssertionError("cancelled job published")
    try:
        await load(executable,source,asyncio.Event(),corrupt=True)
    except ValueError as error:
        assert str(error) == "decode failed"
    else:
        raise AssertionError("accepted damaged stream")
    durations = []
    for _ in range(max(1,trials)):
        start = perf_counter()
        output,timing = await load(executable,source,asyncio.Event())
        durations.append((perf_counter()-start)*1000)
        assert all(data == (source/name).read_bytes() for name,data in output.items())
        print("native compressed",timing)
    print("native compressed job median ms",median(durations))
