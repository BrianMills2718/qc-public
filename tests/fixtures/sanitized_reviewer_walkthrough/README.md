# Sanitized Reviewer Walkthrough Fixture

Every person, address, telephone number, email address, organization, event, and
statement in these two transcripts is hand-authored synthetic fixture content.
The files describe no real participant, clinic, research subject, or event.

Brian authorized creation and public use of synthetic documents for this
software walkthrough on 2026-07-22. The fixture is distributed under the same
license as this repository. Its human-decision rows exercise sanitizer workflow
contracts; they are not expert adjudication or evidence that real data can be
made anonymous.

The Plan #246 builder pseudonymizes speaker names, generalizes two contextual
phrases, redacts the synthetic phone/email clauses, retains two non-sensitive
technical phrases, and marks two ordinary phrases as not identifiers. Its
sanitized output must exactly match the existing deterministic reviewer-demo
documents before coding, claim, review, and export artifacts are built.
