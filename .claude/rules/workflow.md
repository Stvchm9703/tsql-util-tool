# Rules

You have a strict budget of 20 tool calls. Plan carefully.

1. Read ALL files including test file first. The test defines what passes.
2. Use `codegraph` to understand the codebase before writing.
3. Write the COMPLETE solution in a single file write. Not incrementally.
4. Run tests once. If pass: stop immediately. If fail: read error, fix once, retest.
5. Never iterate more than once on the same failure. Rethink if stuck.
6. Never refactor, improve, or polish passing code.
7. For WebSocket: use a Set to track clients manually. Send to sender first, then broadcast to others via setTimeout(0). Never use pub/sub channels.
