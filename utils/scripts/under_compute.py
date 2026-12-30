#!/usr/bin/env python3
"""Runs a benchmark under `compute bench --cores` when `compute` is installed.

A lane is a CPU list in taskset syntax. Under compute each lane moves to reserved cores, keeping its number of
physical cores and of logical CPUs on each.

    under_compute.py LANE[;LANE...] -- CMD...

reserves cores for the lanes, replaces each `{i}` in CMD with the CPUs of lane i, and writes compute's report to
FILE.compute.json for every result FILE the command passes to `note`.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

NOTES = 'BENCH_COMPUTE_NOTES'  # set inside the benchmark: the file that collects `note` lines


def inside():
    return NOTES in os.environ


def wanted():
    """Whether the caller still has to start itself under compute."""
    return not inside() and shutil.which('compute') is not None


def note(line):
    """Tell the process that started the benchmark about a result."""
    if inside():
        with open(os.environ[NOTES], 'a') as sink:
            sink.write(f'{line}\n')


def cpu_list(text):
    cpus = []
    for item in text.strip().split(','):
        first, _, last = item.partition('-')
        cpus.extend(range(int(first), int(last or first) + 1))
    return cpus


def siblings(cpu):
    return tuple(cpu_list(Path(f'/sys/devices/system/cpu/cpu{cpu}/topology/thread_siblings_list').read_text()))


def shape(lane):
    """The number of logical CPUs the lane takes on each of its physical cores."""
    cores = {}
    for cpu in set(cpu_list(lane)):
        core = siblings(cpu)
        cores[core] = cores.get(core, 0) + 1
    return sorted(cores.values(), reverse=True)


def assign(lanes):
    """The lanes moved to the cores in this process's affinity mask, which compute set to the reservation."""
    allowed = os.sched_getaffinity(0)
    cores = iter(sorted({tuple(c for c in siblings(cpu) if c in allowed) for cpu in allowed}))
    result = []
    for lane in lanes:
        cpus = []
        for count in shape(lane):
            core = next(cores, ())
            if len(core) < count:
                raise OSError(f'the reserved cores {sorted(allowed)} cannot hold the lanes {lanes}')
            cpus.extend(core[:count])
        result.append(','.join(map(str, sorted(cpus))))
    return result


def bench(lanes, command):
    """Run command with cores for the lanes reserved. Returns (exit code, report or None, noted lines).

    The command's stderr stays the caller's; compute's report is taken from compute's own.
    """
    cores = sum(len(shape(lane)) for lane in lanes)
    with tempfile.NamedTemporaryFile('r') as notes:
        stderr = os.dup(2)
        try:
            process = subprocess.Popen(
                ['compute', 'bench', '--cores', str(cores), '--json', '--',
                 sys.executable, os.path.abspath(__file__), '--stderr', str(stderr), *command],
                stderr=subprocess.PIPE, pass_fds=[stderr], env=dict(os.environ, **{NOTES: notes.name}))
        finally:
            os.close(stderr)
        report = None
        for line in process.stderr:
            if line.startswith(b'{"verdict"'):
                report = json.loads(line)
            else:
                sys.stderr.buffer.write(line)
                sys.stderr.buffer.flush()
        code = process.wait()
        if report:
            print(f'compute bench: {report["verdict"]} {json.dumps(report)}', file=sys.stderr)
        return code, report, notes.read().splitlines()


def main(argv):
    if argv[0] == '--stderr':  # inside the benchmark: give the command the caller's stderr
        os.dup2(int(argv[1]), 2)
        os.close(int(argv[1]))
        os.execvp(argv[2], argv[2:])
    lanes, separator, command = argv[0].split(';'), argv[1], argv[2:]
    if separator != '--' or not command:
        sys.exit(__doc__)
    # The placeholders are filled by a second pass, which sees the reserved affinity.
    code, report, results = bench(lanes, [sys.executable, os.path.abspath(__file__), '--assign', argv[0], *command])
    if report:
        for result in results:
            Path(result + '.compute.json').write_text(json.dumps(report) + '\n')
    return code


def assigned(argv):
    command = argv[1:]
    for index, cpus in enumerate(assign(argv[0].split(';'))):
        command = [word.replace('{%d}' % index, cpus) for word in command]
    os.execvp(command[0], command)


if __name__ == '__main__':
    if sys.argv[1] == '--assign':
        assigned(sys.argv[2:])
    sys.exit(main(sys.argv[1:]))
