"""PinPoint desktop chat app.

A clean conversational front end for PinPoint: a local web page served from this
machine only, talking to a local Ollama model with streaming replies, visible model
status, saved conversation history and optional voice.

It deliberately does NOT start autonomous sessions, run tools, read the screen or
pull code updates. Those live in the legacy console app (``main.py``), which is kept
unchanged and still starts with ``start_legacy.bat``.

Run:  py -m pinpoint.app          (Windows)
      python3 -m pinpoint.app     (elsewhere)
"""

APP_NAME = "PinPoint"
