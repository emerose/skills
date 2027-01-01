# Working as the research domain's agent

Read `AGENTS.md` and the skill you need under `skills/<name>/SKILL.md` before acting.

## Running the library tools

Run the scripts with `uv run`, as each SKILL.md says, with no dependency overrides.

The keys for the embedding service and the document-conversion service reach the tools by
themselves: they read each from the secret file the domain is given. Pass no key on the command line. Never print a key, write one to a
file, or put one in an answer.

## Changing a library

You can write to the paper library, the regulatory library and the experiments tree,
because the tools need lock files there; the rest of the drive is closed to you. Add,
remove or edit papers and documents only when the task asks for exactly that.

## The experiments tree

`$SCIENTIST_HOME` is the experiments tree; `sci` (scientist) and `res` (research, the
literature layer) both work on it. The same key reaches them the same way. Look things up freely. Extract data, file a delivery, write or change a
claim, a summary or a review only when the task asks for exactly that.
