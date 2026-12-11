# C4 architecting

A way for a human and a coding agent to design a system together, write the design down as a small
set of [C4-model](https://c4model.com) documents in the repository, build from it, and keep it true
while it is built.

- [PRINCIPLES.md](PRINCIPLES.md): the nineteen principles the method rests on. Read these first.
- [skills/c4-architecture](skills/c4-architecture/SKILL.md): the agent skill that turns them into
  steps.

## What you get

A `docs/architecture/` directory the human has agreed, level by level:

| Document | Content |
| --- | --- |
| `00-inputs.md` | Purpose, boundary, actors, capabilities, quality goals in priority order, constraints, vocabulary |
| `01-context.md` | C4 level 1: the system and what surrounds it |
| `02-containers.md` | C4 level 2: what runs and what stores |
| `03-components-<container>.md` | C4 level 3: one file per container |
| `04-<module>.md` | C4 level 4: code-level contracts, only for crucial or tricky modules |
| `backlog.md`, `gaps.md` | What is left for later; how today's code differs from the target |

Each level document has tables as its source of truth, Mermaid diagrams as views of them, flows
with numbered notes, and decisions as one-sentence rows that carry their reason.

And a way of working around them: independent review before the human reads a draft, one list of
the choices that are theirs, a report that shows as pictures the changes still open against what
they agreed, whether proposed or already built, and rulings one at a time.

## What is in the skill

| File | Use |
| --- | --- |
| `SKILL.md` | The method: stance, order of work, rules for every document, working with the human |
| `references/levels.md` | A skeleton of every kind of document, with a small invented example |
| `references/review.md` | The brief for independent reviewers, and how to handle what comes back |
| `references/building.md` | Implementing an agreed architecture: briefing implementers, sorting differences, the list for the human, syncing documents, rulings |
| `scripts/render-mermaid.sh` | Renders a document's Mermaid diagrams to images, so they can be looked at |
| `scripts/change-report.py` | Builds a Markdown report of the open changes against an agreed commit, each with a difference picture of its diagram or flow |

## Install

The skill is a plain folder. Put it where your agent looks for skills.

```sh
git clone https://github.com/Perseverance/c4-architecting.git

# For every project, with Claude Code:
ln -s "$PWD/c4-architecting/skills/c4-architecture" ~/.claude/skills/c4-architecture

# Or for one repository, committed with it:
cp -R c4-architecting/skills/c4-architecture <repository>/.claude/skills/
```

Other agents that read skills take the same folder; a repository can also keep it under `skills/`
and point at it from `AGENTS.md`.

The scripts need `git` and Python 3.8 or later. Drawing diagrams, and checking that the change
report's pictures draw, needs Node.js (the Mermaid CLI is fetched on first use). The report is
Markdown with Mermaid, so read it in a viewer that draws Mermaid, such as GitHub or an editor
preview.

## Adopt it in a repository

Add a section like this to the repository's `AGENTS.md` or `CLAUDE.md`, so that every agent working
there keeps the documents true, and so that what is specific to the project has a place:

```markdown
## Architecture documentation

The target architecture lives in [docs/architecture](docs/architecture/README.md), following the
C4 model. To write, change or review it, use the c4-architecture skill and follow it. New work that
adds or changes anything those documents describe includes updating them, by the same skill.
Review renders, reviewer briefs and change reports belong in `.context/`, which git ignores.

Specific to this project:

- <how level 4 should read in the project's language, for example "prefer typestates checked by
  the compiler, and constructors over setters">
- <risks that were considered and accepted, so that nobody proposes mitigations for them again
  without a new reason>
```

Add `.context/` to the repository's `.gitignore`: the working files of the method live there.

Then ask the agent to design the architecture of the system, or of one part of it. It starts with
the inputs and does not go further until you agree them.

## While building

Run these inside the repository whose architecture it is. The script paths are those of the skill
folder, wherever you put it.

```sh
# The open changes against the commit you agreed, as difference pictures:
skills/c4-architecture/scripts/change-report.py --cards .context/cards.md \
    <agreed-commit> .context/architecture-changes.md

# Look at the diagrams of a document you changed:
skills/c4-architecture/scripts/render-mermaid.sh docs/architecture/02-containers.md
```

`references/building.md` says what the cards are and how the rulings go.
