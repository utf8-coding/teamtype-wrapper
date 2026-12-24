"""Forward actual teamtype client frames. Only delay incoming edit notifications."""

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import unquote, urlparse

binary, delay_ms = sys.argv[1:]
trace = Path(os.environ['TT_TRACE'])
proc = subprocess.Popen([binary, 'client'], stdin=subprocess.PIPE, stdout=subprocess.PIPE)


def copy(reader, writer, direction):
    while header := reader.readline():
        length = int(header.split(b':', 1)[1])
        while (line := reader.readline()) not in (b'\r\n', b'\n', b''):
            header += line
        raw = reader.read(length)
        if len(raw) != length:
            break
        msg = json.loads(raw)
        method = msg.get('method', 'error' if 'error' in msg else 'result')
        params = msg.get('params', {})
        file = Path(unquote(urlparse(params.get('uri', '')).path)).name
        with trace.open('a') as log:
            print(
                json.dumps(
                    [
                        direction,
                        method,
                        file,
                        params.get('diskReload'),
                        msg.get('id'),
                        params.get('uri', '').rsplit('/', 1)[-1],
                    ]
                ),
                file=log,
            )
        if direction == 'from-daemon' and method == 'edit':
            time.sleep(int(delay_ms) / 1000)
        writer.write(header + line + raw)
        writer.flush()


def output():
    try:
        copy(proc.stdout, sys.stdout.buffer, 'from-daemon')
    except BrokenPipeError:
        pass


thread = threading.Thread(target=output, daemon=True)
thread.start()
try:
    copy(sys.stdin.buffer, proc.stdin, 'from-editor')
finally:
    if proc.poll() is None:
        proc.terminate()
    proc.wait(timeout=4)
    thread.join(timeout=3)
