---
name: research
description: The paper library, the FDA regulatory library and the experiments tree. Use to search them, ask what evidence they hold, or add to and update them.
---

# Working with research

The domain's agent works on the owner's Mac with the research skills (bibliographer, regulator
and the others in that repository) over the paper library and the regulatory document
library. It sees none of your conversation, only the task you send.

## Giving it a task

With the `domains` tool, call `start` with domain `research`, then `status` with a wait until
the task is done. In Assistant's own conversations, use `send_message` to
`{kind: domain, name: research}`; the answer arrives later as a message.

Say in the task:
- the outcome wanted, such as "which papers in the library cover a given target, with
  authors and year" or "what the regulatory library holds on a given guidance topic";
- the facts it cannot look up: the exact topic, names, identifiers such as a DOI;
- whether it should only look things up or change a library or the tree, and what exactly
  to change.

Name the outcome and leave the method to it, since it has its own procedures.

## What it can do

It searches and reads the two libraries by keyword and reports what they hold, with
citations. It can also search the public scholarly indexes for papers on a topic and say
which the library lacks.

It also answers from the experiments tree: which study holds a result, what the grounded
claims say and what evidence stands behind one, by keyword or by meaning.

It changes a library or the tree when the task asks for exactly that: add a paper by its
identifier, file a delivery, extract data, write or update a claim, a summary or a review,
rebuild a search index. Without that it only looks things up. It says what it changed.

It has no key for the document-conversion service, so importing a PDF that needs conversion
may not work. It cannot read mail or Drive beyond the libraries. If you have a paper it
should see, say where it is published; it cannot take a file from you.

A lookup takes a few minutes, a change longer. The first task is slower while its tools
install.

## Questions it asks

A result can be a question. Answer by starting another task that repeats the facts; it
remembers the earlier one.

## What needs the owner

Importing a PDF that needs conversion, and anything outside the two libraries and the
experiments tree, are done by the owner in a session at the Mac.

## Afterwards

The libraries stay with the domain. File in Assistant's memory only a conclusion the owner
will want later, with "research" and the citation as its source.
