You own this ticket end to end. Nobody will review your diff line by line; the gates and a fresh verifier will.

Ticket:
{ticket}

{feedback}

How to work:
1. Restate the goal and the smallest change that fully meets it, in one short paragraph.
2. Fix the root cause. A guard or special case is a fix only when the state it handles is legitimate. Do not add a band-aid the next agent will copy.
3. Match the shape of the surrounding code. If the right thing is hard to do here, make it easy (rename, type, extract) inside this change.
4. No narrating comments. If a constraint matters, encode it as a name, type, assertion, lint or test.
5. Prove it works by running it: the tests, and the real app or CLI path the ticket touches. Save screenshots, logs or command output to {evidence_dir}.
6. Write {evidence_dir}/EVIDENCE.md: what you ran, what you saw, and what you could not check.
7. Commit everything on the current branch with a message `type(scope): subject`. Do not push, rebase, or touch other branches.

If the ticket is wrong or impossible, say so in EVIDENCE.md and stop. "No" is an acceptable answer.
