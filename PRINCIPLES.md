# Principles

How a human and an agent design a system together, write the design down, and keep it true while
the system is built. The [skill](skills/c4-architecture/SKILL.md) is these principles turned into
steps. When the skill is silent, decide by them.

## The design

1. **The inputs decide.** Purpose, boundary, actors, capabilities, quality goals in priority
   order, constraints and vocabulary are agreed before anything is drawn. Every later choice is
   justified by pointing at a row of them, and so is every disagreement settled.

2. **Design the target, not the code that exists.** The documents say what the system should be.
   Where today's code differs, that is a gap to close, written down as a gap. It is never a reason
   to bend the design.

3. **One level at a time, agreed before the next.** Context, then containers, then components,
   then the few modules that need a code-level contract. A lower level rests on the one above; two
   levels are never allowed to disagree "for now".

4. **Everything earns its place.** A component, a check, a field, a state or a rule must protect
   or provide something a person can name, weighed against the goals in their order. "Does this
   add anything?" gets an honest answer, including "no".

5. **Trust is stated as trust.** What the design assumes about a person or a system is written as
   an assumption. What it enforces names the part that enforces it. Wording an assumption as a
   prohibition makes someone build a check nobody asked for.

## The documents

6. **Tables are the truth; diagrams are views of them.** Every box and arrow has a row. Nothing
   means something by colour, position or line style alone, because agents read diagrams as text.

7. **Documents are timeless.** They say what the design is, not how the conversation got there.
   History lives in git. What changed since the human last read a document lives in the review
   material, and the document's status is one short phrase.

8. **A decision carries its reason, in a sentence.** It is written down only where there was a
   real alternative, and rewritten when it is overturned. A risk the human accepted is a decision
   too: once recorded, it is not proposed again without a new reason.

9. **Short enough to read in one sitting.** A level document a person will not finish protects
   nothing. A code-level document opens with a page the design can be judged by, and keeps its
   reference tables for last.

## The human and the agent

10. **The human owns the design.** The agent drafts, argues and checks; the human decides. Text
    they agreed is theirs: a change to it is a proposal, and a draft until they say yes.

11. **Collaborate; do not comply.** For each comment the agent says whether it agrees and why, what
    follows, and what else would work. It pushes back when a suggestion has a cost. The human is
    relying on it to notice what they did not.

12. **Their attention is the scarce thing.** Small pieces, one question at a time, answerable in
    one word, the recommendation first. A simple question gets a few lines. Things are counted
    correctly before a number is said.

13. **Independent readers, checked before believed.** Someone who did not write a document reads
    it without the writer's assumptions; several, of different kinds, find different things. Each
    finding is checked against the documents before it is acted on, and the declined ones are
    reported with the accepted.

## Building

14. **The work is not done until the documents say so again.** A feature that changes what the
    architecture describes includes its architecture change. Documents are brought up to date at
    the end of each phase, not at the end of the project.

15. **When code and document differ, one of them is wrong, and someone decides which.**
    Implementers report every difference. Code that breaks an agreed rule is fixed; a rule is never
    weakened because the code that breaks it was easier to write. A choice the human would want to
    make is theirs.

16. **Do not block on the human, and do not decide for them.** A choice that is theirs goes on one
    numbered list, with options and a recommendation. Meanwhile the work takes the path that is
    easiest to undo, marked as waiting for confirmation, and goes on.

17. **Show the difference, as a picture.** The human agreed a text. A change to it, proposed or
    already made while building, is shown as a few sentences on how the workings change and the
    diagram or flow before and now laid over each other, with what was added, removed and changed
    marked. The old and new wording is there when they ask for it, not in their way when they do
    not. What is shown is only what is open: a change that is decided, built and agreed leaves
    the report, which shrinks to nothing.

18. **Rulings come one at a time, and a no is work.** Each change is put alone, with its reason,
    its cost and the agent's view, for a yes or a no. A no changes the code, is reviewed, is
    drafted into the documents and is verified. It usually carries a principle worth adding to the
    inputs.

19. **Say what was checked, and how.** A report names each check, whether it ran against the real
    thing or a stand-in, and what was not checked at all. Nothing unobserved is said to have
    passed.
