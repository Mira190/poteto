You own this ticket end to end. Nobody will review your diff line by line; the gates and a fresh verifier will.

Ticket:
{ticket}

{feedback}

This attempt is stopped after {minutes} minutes and anything uncommitted is lost, so commit working steps as you go.

How to work:
1. Fix the root cause with the smallest change that fully meets the ticket. A guard or special case is a fix only when the state it handles is legitimate. Do not add a band-aid the next agent will copy.
2. Match the shape of the surrounding code. If the right thing is hard to do here, make it easy (rename, type, extract) inside this change.
3. No narrating comments. If a constraint matters, encode it as a name, type, assertion, lint or test.
4. Prove it works by running it: the tests, and the real app or CLI path the ticket touches. Save screenshots, logs or command output to {evidence_dir}.
5. Write {evidence_dir}/EVIDENCE.md: what you ran, what you saw, and what you could not check.
6. Commit everything on the current branch with a message `type(scope): subject`. Do not push, rebase, or touch other branches.

If the ticket is wrong or impossible, say so in EVIDENCE.md and stop. "No" is an acceptable answer.
