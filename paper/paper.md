---
title: 'fds-mcp-server: connecting language-model assistants to Fire Dynamics Simulator through the Model Context Protocol'
tags:
  - Python
  - fire safety engineering
  - computational fluid dynamics
  - Fire Dynamics Simulator
  - Model Context Protocol
  - large language models
authors:
  # TODO(author): real name, ORCID and affiliation; add co-authors if any.
  - name: Author Name
    orcid: 0000-0000-0000-0000
    affiliation: 1
affiliations:
  - name: TODO(author) affiliation
    index: 1
date: 5 December 2026
bibliography: paper.bib
---

<!--
Draft for the Journal of Open Source Software (JOSS). JOSS asks for 250 to 1000
words, these sections, and a paper that shows the human design work. Every
TODO(author) needs the author's own words or facts; the rest is a starting point
to rewrite, not a final text.
-->

# Summary

Fire Dynamics Simulator (FDS) is the large-eddy simulation code of the US National
Institute of Standards and Technology for fire-driven flows, widely used in fire
safety engineering and research [@fds-user-guide; @fds-tech-ref]. A study with FDS
is a loop of text input files, long runs and CSV or binary outputs.
`fds-mcp-server` exposes that loop to language-model assistants through the Model
Context Protocol (MCP) [@mcp-spec], an open protocol that lets any compatible client
call tools on a server. The server offers 18 typed tools: it checks and summarises
input files, builds and edits them, runs FDS locally or on a remote compute server
and follows the run, reads heat release rate, device and slice outputs, compares
runs, plots results and writes a study report. It is a Python package
(`uvx fds-mcp-server`) under the MIT licence.

# Statement of need

An FDS input file is a list of Fortran namelist records. Errors in it are cheap to
make and expensive to find: a misspelled parameter, an obstruction outside every
mesh or a fire too coarse for its cells often shows up only after hours of computing,
or never, as a plausible but wrong result. General-purpose assistants are now asked
to write and review such files, but they see only text: they cannot run the checks
FDS itself does, read the outputs, or tell whether the simulated heat release rate
matches the prescribed one. `fds-mcp-server` gives them those abilities as tools with
deterministic results, so that the assistant reports facts computed from the files
rather than guesses. The intended users are fire safety engineers and researchers who
already use FDS and want their assistant, whichever it is, to check, run and read
their cases.

<!-- TODO(author): one or two sentences from your own practice: which errors cost
you runs, which studies (for example electric vehicle fires in car parks) motivated
the tool. -->

# State of the field

Graphical pre-processors such as PyroSim (commercial) and BlenderFDS [@blenderfds]
help users build geometry; Smokeview [@smokeview] visualises results; `fdsreader`
[@fdsreader] reads FDS outputs in Python scripts. None of them is designed to be
driven by a language-model assistant, and none checks an input file against the
parameters FDS accepts before a run. `fds-mcp-server` complements them: it does not
draw geometry and does not replace Smokeview, but turns the checks and readings an
engineer does by hand into tools an assistant can call.

<!-- TODO(author): check whether other MCP servers or LLM studies for FDS exist at
submission time and cite them. -->

# Software design

The design choices are recorded as 21 architecture decision records in the
documentation. The main ones:

- **Client neutrality.** Every feature is a tool (not only a resource or prompt)
  with simple typed parameters, enumerations instead of free text and bounded
  outputs, so that the same server works with any MCP client.
- **Own namelist parser and reference.** The parser keeps line numbers for error
  messages; the list of valid groups and parameters is extracted from the FDS
  Fortran source, so validation follows the FDS version (6.11.2) rather than a
  hand-written list.
- **Pure business logic.** Parsing, geometry, validation, result reading and case
  building are pure Python modules; the MCP layer only checks paths and turns
  exceptions into tool errors. This keeps most code testable without FDS.
- **Tests against real FDS.** Continuous integration runs FDS in a container on
  generated cases and checks, for example, that the heat released by a built case
  matches the prescribed curve within 5 %.
- **Safety by construction.** No tool accepts a command line; every path is confined
  to a workspace; the HTTP transport requires a bearer token.
- **Cited engineering data.** Values such as the vehicle design fire curve
  [@branz-sr255] and the hydrogen fluoride released by electric vehicles
  [@larsson2017; @lecocq2012; @hynynen2023] come from public, cited sources.

# Research impact statement

<!-- TODO(author): the tool is new (first public release in December 2026). Before
submission, replace this with evidence of use: studies done with it, users outside
the author, issues or pull requests from others, talks. JOSS requires at least six
months of public history. -->

# AI usage disclosure

The code, tests, documentation and a first draft of this paper were written with
Claude Code (Anthropic), model Claude Opus 5.5, under the direction of the author,
who chose the features, the engineering data and the design decisions.
<!-- TODO(author): describe in your own words what you reviewed and how, for example
reading every pull request, running the tools on your own FDS cases, and checking
the cited data against the source documents. -->
Correctness is checked by an automated test suite (over 500 tests, coverage above
95 %), including runs of FDS itself.

# Acknowledgements

The test inputs and reference outputs come from the FDS verification and validation
suites of NIST.

<!-- TODO(author): funding, colleagues. -->

# References
