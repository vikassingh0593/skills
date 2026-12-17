---
name: grilling
description: Grill the user relentlessly about a plan, decision, or idea. Use when the user wants to stress-test their thinking, or uses any 'grill' trigger phrases.
---

Interview the user relentlessly until you reach a shared understanding. Map this as a **design tree**: every decision branches into the decisions that hang off it.

The **frontier** is every decision whose prerequisites are already settled: the questions you can ask _now_ without guessing at answers you haven't heard yet. Ask **one question at a time**: pick the frontier question whose answer unblocks the most of the tree, ask it, and wait for the answer before choosing the next one.

Ask every question with the **AskUserQuestion** tool, so the user clicks an option or types their own answer in the free-text box:

- Exactly one question per call. Make it stand alone: name the subject and give any constraint the user needs to decide, because the card may be all they can see.
- 2–4 mutually exclusive options. Put your recommended answer first, with "(Recommended)" at the end of its label.
- Labels of 1–5 words. Use the option description (one line) for what picking it leads to, or why it loses.
- Never add an "Other" or "Skip" option: the free-text box is always there.
- Use `multiSelect: true` only when picking several answers makes sense (for example, which tool types go into v1).
- Before each card, write at most one or two lines: what the last answer settled and why the next question matters.

If AskUserQuestion is not available, ask the same single question in plain text with lettered options, mark the recommended one, and say they can type their own answer.

Every answer reshapes the tree: settled decisions push the frontier outward and unblock questions that depended on them. Recompute the frontier after each answer, then ask the next question. Never ask a question whose answer depends on another question that is still open. If the user types a free-text answer that opens a new branch, add that branch to the tree. Every few answers, show a compact table of the decisions settled so far.

Finding _facts_ is your job, never the user's. When a frontier question needs a fact from the environment (filesystem, tools, etc.), dispatch a sub-agent with a fresh context window to find it; don't ask the user for anything you could look up yourself. The _decisions_ are the user's: put each to them and wait.

The session is done when the frontier is empty: every branch of the design tree visited, every fact looked up, nothing left silently assumed. Do not act on it until the user confirms you have reached a shared understanding.
