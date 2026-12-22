# Automatic de-slop

With the `auto` option on, you never have to ask for `/deslop`. It is off by default.

Turn it on in `/config`, or in `~/.deslop/config.json`:

```json
{"auto": true}
```

What it does:

- **At each prompt.** A prompt that asks for text someone else will read gets one line of context for Claude: write it to a file, run the deslop skill on it in your voice (your [voice profile](voice.md), when you set one) and within the [draft target](config.md), then show the final text with at most one line under it, plus a line for each thing the skill says to tell you, such as a fact check that did not run. Such a prompt names a way of writing (write, draft, update, reply, announce, send) and a text that leaves the chat (a post, message, email, doc, spec, status, deck, release notes, a cover letter), or asks to reply to someone. One word is not both: "update the dependencies" is no such prompt. Any other prompt gets nothing. So does a prompt that names deslop, one that starts with `/`, and a code ask (a script, a test, a `.py` file) unless it also names a post, an email or the like. An ask for a message to an agent (a subagent, a stream, the coordinator) is not a send ask, and a task notification or system reminder the harness adds is not a prompt
- **At the end of the turn.** When the prompt was such an ask and no deslop command or skill ran in the turn, the end of the turn is held once with the reason, so Claude runs the pass. With `gate_paths` set, a prose file written under those paths is held the same way until a deslop command runs after its last write. A turn that wrote no file and handed its text to agents (SendMessage, an Agent or Task brief) is never held: that text stays inside the session. A slash command is read as typed, not as the tags the transcript wraps it in: one that names deslop is never held, and any other is held only for a file it wrote under `gate_paths`. A second stop in the same turn always passes: it can never loop

The prompt test reads words, not meaning, and errs toward silence. It may miss an ask in unusual words, and it may add the line to a prompt that only mentions a post. The line asks Claude to run the pass; it does not run it, and it changes no text by itself.

How it differs from the gate: the [gate](gate.md) refuses a send until the exact text has a receipt. `auto` makes sure the pass runs on text you will send, and blocks nothing beyond one held stop. Use both for the strongest check: the gate holds the send, and `auto` gets the text through the pass first.

To check the stop, the hook reads the current turn of the session transcript that Claude Code names in the hook input: the prompt and the tool calls after it. It keeps nothing from it.

`DESLOP_AUTO_OFF=1` turns it off for a session.

## Try it outside a session

From the repo root, in bash (Git Bash on Windows):

```bash
echo '{"prompt": "Write a post for the team channel about the new export"}' \
  | CLAUDE_PLUGIN_OPTION_AUTO=true bash plugins/pm-deslop/hooks/run.sh prompt
```

It prints the `additionalContext` line. With the option off it prints nothing.
