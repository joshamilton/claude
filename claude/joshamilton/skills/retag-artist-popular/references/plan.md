# The plan

Step 8 of `SKILL.md`: what the plan holds.

## 1. The plan

Write the plan as a Markdown file and give it to the user.It has these sections, in order:

- A summary: the artist folder, GENRE, the number of albums and tracks, the single-artist or multi-artist result, the DATE rule used for each kind of album, DISCNUMBER, any bonus disc to move, and the staging path.

- A table of every album: current folder, track count, ALBUM, DATE or DATE range, number of discs, and the folder name `standardize` will give it.

- The pooled list of names inside ARTIST, with track counts.

- The kinds of TITLE change, with examples, and the path of the CSV that lists every change.

- The paths of the per-album plan CSVs and the research notes.

- Flagged for manual review: low-confidence credits and dates, tracks whose source was not found, and anything else to check by hand.

- Questions, numbered: questions for all albums first, then one group per album. Give your recommended answer first and the alternative. Ask about anything the rules do not settle (`references/workflow.md`, section 2). Keep each question short and state the concrete choice. Put an empty `ANSWER:` line under each question for the user to fill in.

## 2. After the answers

- Rewrite the plan with the answers in place. Delete the "Questions" section, except for any new question an answer raised. Do not create a "Decisions" section.

- Write no tag until the user approves the rewritten plan.
