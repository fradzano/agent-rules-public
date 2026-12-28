#!/bin/sh
# Start hook of Claude Code: finds a Python that runs, hands over to the start check and passes its answer on.
# Whatever is in the way, the answer is valid JSON with exit code 0.

here=${0%/*}
[ "$here" != "$0" ] || here=.
program=$here/../common/agent_rules.py

# Prints the answer NO-CHECK for a reason, a fixed text without quotes or slashes.
answer() {
  text="The start check did not run ($1). Whether the rules here are whole and current is not known."
  printf '{"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "%s\\n%s"}, "systemMessage": "%s"}\n' \
    "Tell the person before your first result:" "$text" "$text"
}

[ -f "$program" ] || { answer "the program is missing"; exit 0; }

# The output counts, not only the exit code: on Windows a `python3` may do nothing but open the store.
probe='import sys; sys.stdout.write(str(sys.version_info >= (3, 9)))'

# This shell is gone once the program runs, because the program may replace this script. So the frame around it answers when
# the program breaks or hangs; it gives up after the program's own limit and before that of the hook. Only `sys` may be
# imported before the first entry of the path is replaced: that entry is the current folder, a project of the person.
frame='
import sys
sys.path[0] = sys.argv[3].replace("\\", "/").rpartition("/")[0]
import os, runpy, threading
broke, late, sys.argv = sys.argv[1], sys.argv[2], sys.argv[3:]
def answer(text):
    sys.__stdout__.write(text + "\n")
    sys.__stdout__.flush()
    os._exit(0)
timer = threading.Timer(26, answer, [late])
timer.daemon = True
timer.start()
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
except BaseException as error:
    if not isinstance(error, SystemExit) or error.code:
        answer(broke)
'

for python in python3 python "py -3"; do
  # $python stands without quotes: `py -3` is a program and its argument.
  if [ "$($python -c "$probe" </dev/null 2>/dev/null)" = True ]; then
    exec $python -c "$frame" "$(answer "the program broke")" "$(answer "the program ran out of time")" \
      "$program" check --harness claude-code
  fi
done
answer "no Python 3.9 or later runs here"
exit 0
