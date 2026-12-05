"""Stand-in for linuxptp `pmc` in interactive mode (test tooling, registered in test_tooling.md).

Reads `GET <ID>` lines on stdin and answers each with the file `<ID>` from the folder in the
file named by the first argument (re-read on every line, so a test can switch cases or make
the fake stop answering by pointing it at a missing folder).
"""

import sys
from pathlib import Path

case_file = Path(sys.argv[1])
for line in sys.stdin:
    parts = line.split()
    if len(parts) != 2 or parts[0] != "GET":
        continue
    answer = Path(case_file.read_text().strip()) / parts[1]
    if answer.is_file():
        sys.stdout.write(f"sending: GET {parts[1]}\n" + answer.read_text())
        sys.stdout.flush()
