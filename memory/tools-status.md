# TOOLS STATUS

| Tool | Present before | Action | Verified command | Hook review | Problems |
|---|---|---|---|---|---|
| graphify | Yes | Reused installed CLI | `graphify --version` -> `graphify 0.9.67` | No hooks enabled | Semantic Gemini backend rejected configured credential; code-only fallback succeeded |
| ponytail | No command | Not installed | N/A | N/A | Plugin installation is unavailable from this tool surface |

## Rebuild continuation update
Ponytail and ponytail-review SKILL.md are installed in the local plugin cache and were read;
no dedicated executable is required. Graphify 0.9.67 reused, no hooks enabled. Code-only refresh
succeeded; PYTHONUTF8=1 is needed for reliable console output on this Windows host.
Python 3.12.13 project venv, Node24.22, Chromium and optional Pipecat1.12.0 are installed locally.
ffprobe/lk remain unavailable; later media and LiveKit gates must provision/verify them.

Final Graphify code extraction succeeded; final native clustering crashed (3221225477).
Structural graph is current; HTML/community snapshot is earlier. No vendor package patched.
