# Recovery after a usage limit or a restart

A large artist folder takes many hours, and the session can stop at a usage limit at any point: in the main thread, or in a subagent. Work so that a new session can pick up from files alone. Read this before step 3 and keep to it for the whole task.

## 1. Keep everything in one scratch folder

- Pick one scratch folder at the start (for example `/tmp/claude-<artist>`) and use it for every report, CSV, script, and log. Never change it during the task. Give it the subfolders `scripts`, `research`, `plan`, and one report folder per `convert`, `cleanup`, and `standardize` run.

- Write every step as a script file in `scripts/`, not as a long command typed into the shell. A script can be read, rerun, and handed to a new session.

- Write every result to a file as soon as it exists. Do not hold results only in the chat.

## 2. Keep a state file

Write `<scratch>/HANDOFF.md` at step 1 and update it at the end of every step, and after every album in steps 6, 7, and 10. Keep it short. It holds:

1. The artist folder, GENRE, the scratch folder, and the commands used to run `tagger.py`.

2. A list of the steps of `SKILL.md`, each marked done, running, or not started. For a step done album by album, list the albums done.

3. The user's decisions so far, one line each.

4. The next command to run.

5. What not to repeat. For example: "no tag has been written yet", or "tags written for all albums; do not run `write_tags.py` again".

When a step changes files, record that in the state file before the step starts and again when it ends. A new session can then tell a finished step from one that stopped half way.

## 3. Long jobs

- Run any command that touches the NAS for more than a minute (`convert`, `cleanup`, `standardize`, a tag dump, a tag write) in the background, with its output sent to a log file in the scratch folder. Do not poll it and do not use `sleep`.

- To wait for a job, start a background command that loops until the process is gone. Write the `pgrep` pattern so it does not match its own command line: `pgrep -f 'tagger[.]py'`, not `pgrep -f 'tagger.py'`.

- Write a tag-writing script so that it is safe to rerun: check each file's current values first and skip a file that already holds the planned ones.

- After a restart, do not trust a job that was running. Check the log and the files, then decide.

## 4. Subagents

- Start subagents in at most three groups at a time.

- Tell each subagent to write its CSV for one album as soon as that album is done, to `<scratch>/research/<group>/`, and to skip an album whose CSV already exists. A limit then loses at most one album per subagent, not the whole group.

- Tell each subagent to keep its notes in `<scratch>/research/<group>/notes.md` as it goes, not at the end.

- When a subagent stops at a limit, resume it with `SendMessage` (it keeps its context), and ask it to write the missing CSVs first. Check which CSVs exist before sending that message.

- Check each subagent's CSVs yourself before you merge them. A subagent that stopped early can leave a partial file.

## 5. Restart prompt

When the user warns of a limit reset, update `HANDOFF.md`, then give the user a prompt of this form, with the real scratch path:

```
Continue the <artist> retag (skill: retag-artist-popular). Read <scratch>/HANDOFF.md first and follow it exactly. Run long NAS jobs in the background and do not poll. Show me any TITLE row beyond the plan before writing it. Stop after the final report and wait for my confirmation.
```

A new session reads the state file, the plan file in the repo root, and the scripts, and continues from the next command. It does not repeat a step marked done.
