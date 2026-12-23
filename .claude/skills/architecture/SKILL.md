---
name: architecture
description: "Design a Stargazer feature as a ticket with its implementation plan, and keep docs/architecture/ in sync with the code through each module's spec: line. Use when planning a feature, writing a ticket, or checking whether a change needs a doc update."
---

# Architecture

Design a feature as a ticket, and keep the architecture docs in sync with the code.

## Scope

1. **Tickets** (`planning/`): Write the ticket for a new feature, with its implementation plan as the body
2. **Documentation** (`docs/`): Maintain high-level design documents that describe system contracts

## Core Principles

1. **Understand Before Designing**: Read existing code and specs before proposing changes
2. **Simple, Clear Mechanism First**: Choose the design whose behavior fits in a few sentences, and use what Flyte or the storage client already does before building beside it. A corner case gets a sentence, not a component (AGENTS.md, Dev Process)
3. **Incremental Delivery**: Break features into phases that can be implemented and tested independently
4. **Consistency**: Align with existing patterns in the codebase
5. **No Code in Specs**: Specs describe contracts and concepts, not implementation details
6. **Code in Tickets Only**: Implementation details and code snippets belong in a ticket's plan

## Tickets

A feature's plan is the body of its ticket, `$MAIN/.claude/context/planning/<slug>.md` on the `planning` branch. The frontmatter, body, lifecycle, sequencing and committing rules are in AGENTS.md → `planning/`; follow them there.

### Ticket Structure

```markdown
---
title: <slug>
status: backlog
priority: normal
created: YYYY-MM-DD
---

What the change is and why, in a paragraph. A small ticket stops here.

## Plan

### Piece 1: <name>
- [ ] Step, naming the file and function it changes
- [ ] Next step

### Piece 2: <name>
- [ ] ...

Related: [[board]], [[other-ticket]], [[wiki-page]]
```

`title` is the file's slug, also its branch's slug. Add `blocked_by` (a list of slugs) or `pr` only when the ticket needs them.

### Plan Guidelines

- **Be Specific**: Name the files and functions to change, not line numbers, which go stale
- **Include Code**: Show before/after snippets where they clarify; tickets are the one place outside `src/` that holds code
- **Piece Incrementally**: Each piece ships and tests on its own, ticked off as it lands
- **Document Decisions**: Explain WHY, not just WHAT
- **State the Mechanism and Its Limits**: How it works in a few sentences, then what it doesn't cover and what an author can write to be strict about it. When a simpler design covers the common case, plan that one
- **Keep the Scope Explicit**: List the files the change touches when it spans several

## Documentation

Architecture docs live in `docs/architecture/` and describe WHAT the system does, not how. Guides live in `docs/guides/` and are the only docs that contain code examples.

### Doc Guidelines

- **No Code in Architecture Docs**: Describe contracts, not implementations
- **Code in Guides Only**: Step-by-step walkthroughs with examples
- **Use Mermaid Diagrams**: For architecture docs, use mermaid fenced code blocks (`\`\`\`mermaid`) to illustrate data flows, layer relationships, and system interactions. Prefer `flowchart TD` for pipelines/hierarchies and `flowchart LR` for protocol/interface diagrams. Keep diagrams focused — one concept per diagram.
- **Use Tables**: For structured data like field definitions
- **Stay Current**: Update docs when implementations change
- **Be Concise**: Link to code for implementation details

## When to Create/Update

### Create a Plan When:
- Implementing a new feature
- Making significant changes to existing functionality
- The change spans multiple files or phases
- Design decisions need to be documented

### Update Docs When:
- Adding new types or components
- Changing contracts or interfaces
- Modifying metadata schemas
- Altering system interactions

## Keeping Docs in Sync

Every module in `src/` carries a `spec:` line at the bottom of its docstring pointing to its architecture doc. Use this to drive doc reviews:

### When reviewing a PR or set of commits

1. Scan the diff for changed files under `src/`
2. For each changed module, read its `spec:` line to identify the affected doc
3. Read the current doc and compare it against the changed code
4. Update the doc if any of the following changed:
   - A type's fields, keyvalues, or provenance links
   - A task's inputs, outputs, or tool invocation
   - A workflow's pipeline steps or assembly logic
   - A storage client's interface or where it stores things
   - The MCP server's tools, resources, or registry behaviour

### When writing new code

1. Add a `### Heading` as the first line of the module docstring
2. Add a `spec:` link at the bottom of the module docstring linking the architecture doc that owns the module (`docs/architecture/<doc>.md`; `runtime/proxy.py` uses `../docs/architecture/runtime.md`) — `spec: [docs/architecture/X.md](../architecture/X.md)`
3. Do **not** add `spec:` lines to class or function docstrings
4. After implementation, re-read the linked doc and update any stale descriptions
5. If a new module doesn't fit an existing spec, create the spec first, then write the code
6. After creating or renaming a doc, ensure it has a corresponding entry in the `nav` section of `zensical.toml`. Every doc must be reachable from the site navigation.

### What warrants a doc update vs. not

**Update the doc** when the public contract changes: new fields, renamed parameters, altered behaviour, added/removed pipeline steps.

**No update needed** for internal refactors, performance changes, or bug fixes that don't alter observable behaviour or interfaces.

## Research Process

Before creating a plan:

1. **Read Relevant Docs**: Understand current contracts
2. **Explore Codebase**: Find related implementations
3. **Check Existing Plans**: Avoid duplicating work
4. **Identify Dependencies**: What must exist first?
5. **Ask Clarifying Questions**: What was unclear from the prompt?

Before updating docs:

1. **Read Current Docs**: Understand what's documented
2. **Review Implementation**: Verify docs match reality
3. **Check Plans**: See if changes are already planned

## Don't

- Don't put code snippets in architecture docs (use guides or tickets instead)
- Don't create plans for trivial changes
- Don't duplicate information across docs
- Don't let docs drift from implementation
- Don't design in isolation - read the code first
