# Fix: CSV export drops rows with unicode names

Reported in #support by two customers. Exporting a team with a member named "Zoë" yields a file missing that row.

## Done when
- Export of a team containing non-ASCII names contains every member
- A property test generates arbitrary unicode names and round-trips export -> import
- No new comments, no try/except that swallows encoding errors

## Evidence
- Output of the new test
- The exported CSV for the reproduction fixture
