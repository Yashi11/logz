"""Exercise the built executable, including terminal use through a pseudo-TTY."""
import json
import os
from pathlib import Path
import pty
import select
import signal
import subprocess
import sys
import tempfile
import termios
import time

BINARY = str(Path(sys.argv[1]).resolve())
FIXTURE = Path(__file__).resolve().parents[1] / 'examples/demo.jsonl'


def run(*args, data=None, code=0):
    result = subprocess.run([BINARY, *map(str, args)], input=data, capture_output=True, timeout=20)
    assert result.returncode == code, (args, result.returncode, result.stderr.decode())
    return result


def report(*args, **kwargs):
    return json.loads(run(*args, '--json', **kwargs).stdout)


base = report(FIXTURE)
assert base['lines'] == 10 and base['matched'] == 10
assert base['malformed_json'] == 1
assert base['groups'][0]['count'] == 2
piped = report('-', data=FIXTURE.read_bytes())
assert [r['raw'] for r in base['records']] == [r['raw'] for r in piped['records']]
assert report(FIXTURE, '--where', 'status >= 500')['matched'] == 4
assert report(FIXTURE, '--where', 'service = api', '--search', 'TIMEOUT')['matched'] == 2
assert report(FIXTURE, '--level', 'error')['matched'] == 7
limited = report(FIXTURE, '--limit', '2')
assert len(limited['records']) == 2 and limited['dropped'] == 8
assert report(FIXTURE, '--search', 'does-not-exist', code=1)['matched'] == 0
for args in [('--limit', '0'), ('--limit', '-1'), ('--level', 'oops'), ('--where', 'oops'), ('--where', 'status > nope'), ('--unknown',), ('/no/such/log',), ('--interactive', '-')]:
    run(*args, data=b'', code=2)
assert b'Usage:' in run('--help').stdout
assert run('--version').stdout == b'logz 0.1.0\n'
assert b'<n>' in run(FIXTURE, '--groups').stdout

with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / 'mixed.jsonl'
    # UTF-8 straddles normal read boundaries, large lines are discarded whole,
    # invalid UTF-8 does not shift the following physical line number.
    path.write_bytes(b'INFO ' + b'a' * 65528 + '東京'.encode() + b'\r\n\n' + b'x' * 1048577 + b'\n\xff\nERROR last')
    r = report(path)
    assert r['lines'] == 5 and r['blank'] == 1
    assert r['oversized'] == 1 and r['invalid_utf8'] == 1
    assert r['records'][-1]['line'] == 5
    assert '東京' in r['records'][0]['raw']
    path.write_bytes(b'ERROR \x1b[2J\runsafe\n')
    assert b'\x1b' not in run(path).stdout
    assert '\x1b' in report(path)['records'][0]['raw']
    empty = Path(tmp) / 'empty'
    empty.write_bytes(b'')
    assert report(empty, code=1)['lines'] == 0
    both = report(empty, FIXTURE)
    assert both['matched'] == 10


def terminal_session(interrupt=False):
    master, slave = pty.openpty()
    before = termios.tcgetattr(slave)
    proc = subprocess.Popen([BINARY, str(FIXTURE), '--interactive'], stdin=slave, stdout=slave, stderr=slave)
    output = bytearray()

    def expect(text):
        deadline = time.monotonic() + 10
        while text not in output:
            assert time.monotonic() < deadline, output.decode(errors='replace')
            if select.select([master], [], [], .1)[0]:
                output.extend(os.read(master, 65536))

    try:
        expect(b'logz>')
        if interrupt:
            proc.send_signal(signal.SIGINT)
            proc.wait(timeout=5)
        else:
            for command, expected in [(b'g\n', b'PATTERN'), (b'o 2\n', b'Upstream timeout after 3000ms'), (b'/TIMEOUT\n', b'2 matched')]:
                output.clear()
                os.write(master, command)
                expect(expected)
                expect(b'logz>')
            os.write(master, b'q\n')
            assert proc.wait(timeout=5) == 0
        assert termios.tcgetattr(slave) == before
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        os.close(master)
        os.close(slave)


terminal_session()
terminal_session(interrupt=True)
print('CLI integration checks passed (files, stdin, filters, limits, JSON, terminal and interruption).')
