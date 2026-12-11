# Building from the architecture, and keeping it true

Read this when the agreed architecture is being implemented, or when built code and the documents
have to be brought back together. An architecture that was agreed and then left alone is wrong
within a week of building: implementers meet cases the documents did not think of, and make
choices. The work here is to catch every such choice, sort it, and bring the ones that belong to
the human back to them in a form they can rule on quickly.

Contents: [The baseline](#the-baseline) · [Briefing implementers](#briefing-implementers) ·
[Sorting a difference](#sorting-a-difference) · [The list for the human](#the-list-for-the-human) ·
[Syncing the documents](#syncing-the-documents) · [The change report](#the-change-report) ·
[Rulings](#rulings) · [Closing a round](#closing-a-round)

Working files (the list, briefs, the cards, the report) go in a folder git ignores, called the
notes folder below: the repository's scratch folder if it has one, such as `.context/`. If it has
none, ask the human where they should live; a temporary folder will not do, because the list has
to outlast the session.

## The baseline

The agreed set is a commit. Before the first line of implementation, note its hash in the notes
folder. Everything later is measured against it: "what changed since you agreed it" has an exact
answer only if "agreed" is a commit. If the agreed text is not committed, ask the human to commit
it or to let you.

## Briefing implementers

Whoever builds a part, human or agent, gets the documents as the specification, and one rule about
where the documents and reality part ways. Put these in every implementation brief:

- **Read** the inputs, the levels above your part, and your part's own document, in full.
- **Build what the document says.** Use its names: a type, a function or a state the document
  names keeps that name in code, so the two can be compared later.
- **Where the document is silent, choose and report.** Do not stop for it, and do not write the
  choice into the document yourself.
- **Where the document cannot work, or the code needs something else, do not diverge quietly.**
  Take the behaviour that gives up least of what the goals name and is easiest to undo, and report
  it.
- **End your report with "Differences from the architecture"**: for each, what the document says
  (file and section), what the code does, and why. "None" is a valid answer; a missing section is
  not.

Without that last section, differences surface months later as bugs, or never. With it, each phase
ends with a list you can sort.

Plan the phases so that each leaves something that runs and can be checked, in the order the
levels were written: shared modules and stores first, then containers by how few others they need.
Have code reviewed by someone who did not write it, against the documents, before you take it.

## Sorting a difference

Every reported difference, and every one a review or your own reading finds, is one of three:

| Kind | What you do |
| --- | --- |
| The code is wrong: the agreed text can work and the code does something else | Fix the code. This is the default. An agreed rule is never weakened because the code that breaks it was easier to write. |
| The document was silent or loose, and the code made it exact without changing what was promised | Draft the sentence into the document at the next sync. |
| The agreed text cannot work as written, or the document is silent on a choice the human would want to make | It is the human's. Put it on the list, with the cautious behaviour in place meanwhile. |

Telling the second from the third is the judgement that matters. Ask: would the human be surprised
to learn this from a bug report? Does it touch anything the goals or constraints name? Could a
reasonable person have chosen the other way? One yes makes it theirs.

## The list for the human

One file in the notes folder, such as `for-the-human.md`. It is the only place a human-owned
choice lives until they rule, so nothing is lost in a report they skimmed.

```markdown
## 14. The app sets no time limit on a sync

Found while building the receiver. The level 3 flow says "the app waits for the answer" and gives
no limit. Today the app waits until the writer cancels.

Options: (a) keep waiting, no limit; (b) give up after a fixed time and keep the batch for the
next sync; (c) show how long it has waited and let the writer decide.

In place now: (a), because it is what the text says and it loses nothing.
My recommendation: (b), 30 seconds. A lost answer is safe to send again (flow note 1).

**Ruling, 2026-03-12:** "b, but a minute". Changed in the app; the flow note is a draft (card
"A sync gives up after a minute").
```

- **Numbered, never renumbered.** The human will say "item 14" weeks later.
- **The title states the choice as a sentence**, so the list of titles is itself readable.
- **Each item stands alone**: what was found and where, the options, what is in place now, your
  recommendation with its reason. They should not need the code or you to understand it.
- **Do not wait for an answer unless everything left depends on it.** Take the choice that is
  easiest to undo, mark it "my decision, for you to confirm", and carry on. Stopping a phase for
  each question spends the human's attention in the most expensive way there is.
- **Bring the list at the end of a phase**, not as a trickle of interruptions. An item is ruled
  from the list, by its letter or in their words. If its outcome changes what a document says,
  that change still gets a card, whose state says the substance is ruled: "decided by you,
  12 March; wording is a draft".
- **Record the ruling in their words, with the date**, and what it turned into. A later reader,
  you included, needs to know it was decided and by whom.
- **A risk they accepted or a mitigation they declined** becomes a row in a Decisions table, or a
  line in the project's instructions, so that no later agent or reviewer proposes it again without
  a new reason.

## Syncing the documents

At the end of each phase, and before any release, bring the documents and the code together.

1. **Compare, top down**, each document the phase touched with the code built for it. For a large
   document, give the comparison to a reader who did not write the code: the document, the code
   paths, and one question, "list every place where they differ", read-only. Check what comes back
   yourself, as with any review.
2. **Sort each difference** as above. Fix the code that is wrong before touching a document.
3. **Apply the document changes as drafts**, by the rules of `SKILL.md`: every table row, diagram,
   flow note and decision that states the changed thing, at every level that states it.
4. **Keep the status line to one phrase**, such as "agreed; draft changes matching the sync
   service to the built code". What changed does not go there or anywhere else in the document:
   it goes in the change report. Do not wrap agreed paragraphs again when you edit near them.
5. **Write a card** for each change that alters or adds a rule (below).
6. **Keep the lists true**: a gap the phase closed leaves `gaps.md`, a backlog item that was built
   leaves `backlog.md`.
7. **Render** the diagrams you changed and run the checks under "Before you report" in `SKILL.md`.

## The change report

The human agreed a text. What they need now is not the new text, and not a page of struck-through
sentences either: they need to see how the workings change. `scripts/change-report.py` builds
that as one Markdown file whose pictures are Mermaid:

```sh
scripts/change-report.py --cards <notes>/cards.md <baseline> <notes>/architecture-changes.md
```

The same report serves a change that is only proposed and one that building already made: both
are drafts in the documents, compared with the agreed commit.

**The report holds only what is open**: changes still to be decided, or decided and still to be
built. It is not a history. Its content is the cards file, one card per open change, and a card
leaves the file when its change is decided, built and agreed in its wording. The ruling stays
where rulings are kept: in the list for the human, and in a Decisions row where it is a design
choice. A report that only grows gets skimmed; one that shrinks to nothing tells the human they
are done.

A picture in the report is a **difference picture**: the agreed diagram and the proposed or
current one laid over each other, with what was added in green and tagged `[new]`, what is gone
in red and tagged `[removed]`, and what is worded differently in amber and tagged `[changed]`.
Under the picture the same differences are listed in words, and the two diagrams follow unmarked.

**The cards** are yours to write. One card per change in how the system works: a decision,
something that always holds, what happens when a step fails, a contract. Not a rename, not a
sentence made clearer, not a consequence of another card.

````markdown
# What changed in how it works

## A sync gives up after a minute
- State: open
- Before: the app waits for the service's answer, with no limit.
- Now: it waits one minute, then keeps the batch for the next sync and tells the writer.
- Why: with no limit, a lost answer left the app showing "syncing" for good.
- Where: Sync service › Flows, note 4; App › Decisions. Item 14 in the list for you.
- Diagram: 03-components-sync.md › Sync one device
````

- **The title is the change**, in words the human would use, not the name of a type.
- **"Before" and "Now"** are each one or two sentences that say how it works, not which sentence
  moved. For something with no earlier version, use "New" alone. Add "Why" when the reason is
  not obvious from the two.
- **"State"** says where it stands: "proposed", "open" for a change building made, "decided by
  you, 12 March; to build", "refused by you, 12 March; changed, new wording is a draft". A state
  that starts with "proposed", "open", "pending" or "waiting", or that contains "draft", counts
  as waiting for the human's decision; so does a card with none. Keep it current, and take the
  card out when nothing about it is left to decide or build.
- **Every card gets a picture where one can be drawn.** "Diagram" names a document and the
  heading that holds the diagram showing the change; its difference picture then sits under the
  card. Most changes to a rule change no diagram, though: a decision row or a flow note moved,
  and the pictures stayed. Sketch those in the card, as a paragraph "Before:" with a small
  Mermaid diagram and a paragraph "Now:" with another of the same kind. The script lays the two
  over each other like any changed diagram:

````markdown
Before:

```mermaid
sequenceDiagram
  app->>sync: batch
  sync-->>app: answer, whenever it comes
```

Now:

```mermaid
sequenceDiagram
  app->>sync: batch
  sync-->>app: answer, within a minute
  Note over app: after a minute the batch is kept for the next sync
```
````

  Keep a sketch to the few steps or states the change touches, and write "Now" by editing a copy
  of "Before", so that only what really changed differs.
- **Order them** with what waits for the human's decision first, then what is decided and still
  to be built.
- **A new document is a card too**, "draft, not yet read by you", until they have agreed it.
- **Open questions with no change behind them** go under a heading of their own as plain lines:
  places where two documents disagree, or a rule that stands unless the human says otherwise.

Diagrams that differ from the agreed commit and that no card names are not shown. The report
closes with one line that counts them, and the script lists them for you on standard output. Go
through that list every time: each belongs either to a settled change, and then the baseline is
due to move, or to an open one, and then it needs a card. `--all` shows them all, with a table
of the documents that differ; use it to check your cards against, not as the thing to hand over.

The wording is not shown unless asked. `--passages` adds an appendix with the old and new text of
every sentence and table row that differs. Add it when the human is about to agree the wording,
or asks.

The script draws every marked picture once to make sure it draws, and falls back to two pictures
where an overlay does not. Still, look at the report yourself before you hand it over
(`scripts/render-mermaid.sh` takes it like any document): count the cards, and check that a
change you know about is where you expect it and reads right.

## Rulings

When the human is ready to decide, take the open cards **one at a time**. A list of sixteen
changes gets sixteen half-read approvals; one card with its cost in view gets a decision. The
cards to rule on are those whose substance they have not decided: a change you made while
building, not one that carries out an item they already ruled from the list.

Count the open cards first and say the number. Then, for each:

```markdown
**Card 3 of 16: the service answers a repeated batch with what it already holds**

Agreed: a revision the service already has is accepted again and changes nothing.
Now: the same, and the answer lists those revisions, so the app can stop sending them.
Why it changed: without the list, an app with a full outbox sent the same batch on every sync.
What it costs: the answer grows with the batch.
My view: keep the change. Nothing is lost if the list is ignored.

Yes to keep it, no to go back to the plain answer?
```

- **One question, answerable with yes or no.** Then wait.
- **Say what you think**, and say what a "no" would mean. They are deciding; you are not neutral.
- **Take the answer as given.** Record it in the card's state, and in their words in the list (a
  new item if the card had none), and move to the next card.
  If a ruling has a consequence they may not have seen, say it once, briefly; do not argue a
  ruling again.
- **A yes** settles the card. If the change is built and its wording is not in question, the card
  leaves the file once the ruling is recorded; otherwise its state says what is left.
- **A no is work**, not a note. Change the code to what they said, have that reviewed, redraft the
  document text, verify, and report. The new wording is a draft again: their no ruled on the
  substance, not on the sentence you wrote afterwards.
- **A no usually carries a principle.** "No: I would rather wait than be told a sync failed when
  it had not" says something that will decide the next five questions too. Check whether the
  inputs already say it. If not, propose it as a goal or constraint.
- **Finish the round** before starting the work the rulings caused, unless they ask otherwise:
  two rulings often touch the same code.

When every card is ruled and the changes from each "no" are made, ask for one yes on the wordings
that are still drafts, together.

## Closing a round

A round is closed when the cards file is empty: everything was decided, built and agreed.

- Set each status line and README row to what is now true, in one phrase.
- The commit that holds the agreed text is the new baseline. Ask for that commit if you may not
  make it yourself, and note it. Do not wait for a perfect moment: whenever no card is open, move
  it, so that settled differences stop being counted.
- Run the change report against the new baseline: it should say that nothing is open.
- Check that every ruling that should outlast the notes folder is a row in a Decisions table or a
  line in the project's instructions. The list itself stays where it is, as working notes.

Then report, by the rules of `SKILL.md`: what changed, what was checked and how, what is still
open. Say for each check whether it ran against the real thing or a stand-in, and name what was
not checked at all. A human who agreed a design on your word that it was verified needs to know
what the word covered.
