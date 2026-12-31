# The Larkspur job

**Question:** Can you break into a vault that was built to be broken into?

**Answer:** Yes, if you can get through 5 locked stages. Each one was solved by a script that had only the public files and the answer before it. Nobody outside the project has tried it yet, so how long it takes a person is not known.

[Play it in your browser](../../docs/ctf/index.html). This page has no spoilers.

## Why it matters

Security is easier to understand from the attacker's side. Each stage uses a kind of mistake that has broken real products, so solving one shows why the defence against it exists.

It also had to solve a problem of its own. The website has no server, and all of its code is public. A challenge like this normally keeps its answers on a server where players can't look. Here there is nowhere to hide them.

## The stages

| Stage | Kind | What you get |
|---|---|---|
| 1 | Network forensics | 40 minutes of network traffic |
| 2 | Reverse engineering | A program for a processor that doesn't exist |
| 3 | Cryptography and timing | A day of signed door orders |
| 4 | Hardware side channel | Power recordings from a lock chip |
| 5 | Cryptography and forgery | A log of encrypted radio messages |

The network traffic, recordings and logs are simulated. Larkspur is made up. The weaknesses are real kinds, but no real product is copied.

## Keeping the answers secret

- Each stage's files are encrypted with AES-256-GCM. The key is made from the answer to the stage before, using PBKDF2 with 600,000 rounds, which makes guessing slow.
- The page never compares your answer with a stored one. It tries to open the next file. Only the right key passes the cipher's own check, so there is no answer in the code to find.
- Every answer includes random characters or is a random key, so it can't be guessed from the story.
- The builder, the solving scripts and the walkthrough are not in this repository. The walkthrough and scripts are sealed inside the last file, and solving stage 5 opens them.
- Hints for later stages are encrypted with their stage, so they can't spoil it early.

## How it was tested

| Check | Result |
|---|---|
| Solve all 5 stages in order from the public files, by script | Solved |
| Open every stage in the page itself, in a browser | Opened |
| Search stage 1 for flags in plain sight | Only the bait |
| Try the obvious shortcut on stage 3 | No key |
| Try two obvious shortcuts on stage 4 | 0 of 16 key bytes right, both times |
| Search the site and repository for the real answers | None found |

The scripts prove each stage can be solved with nothing hidden from the player. They don't prove it's fun, or that the hints are pitched right.

## Limits

- No person has solved it from scratch yet. The difficulty is a judgement, not a measurement.
- Anyone who finishes can post the answers, and a static site can't stop that. New answers would need new files.
- The files are small and clean compared with a real investigation.
- Stages 3 and 4 need Python, and stage 3 needs an extra maths library. Only the warm-up can be done entirely in the browser.

## Making the challenge

A private script makes every file from one random seed, so the challenge can be rebuilt exactly. The solving scripts were written separately from the builder and read only what a player gets.

The page opens files with the browser's built-in Web Crypto. There are no outside libraries, and nothing you type leaves your browser. I built it with help from Claude, an AI assistant.

## Problems I ran into

There was nowhere to hide the answers. Even a stored hash of each answer would let someone check guesses quickly. Making each answer the key to the next file removed the need to store anything.

The last solving script got stuck. It recovered part of what it needed for stage 5 and then stopped at a gap that a person would fill by reading. I made the script try every reading, and fail unless exactly one fits. That also proved the stage has a single answer.

Changing a sealed file could have weakened it. The first version of the builder reused a value that must be new each time a file is encrypted. With old versions kept in public history, that matters. I fixed it before anything was published.

## Next steps

- Watch someone play it, note where they get stuck, and adjust the hints.

## Sources

- OWASP, [Password Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html): the source of the 600,000 rounds.
- NIST, [SP 800-38D](https://csrc.nist.gov/pubs/sp/800/38/d/final): how AES-GCM works, and why no value may be reused.

## Reproduce it

The tests check that the sealed files are well formed, that the page can open a file sealed the same way, and that no answer has slipped into the repository:

```bash
pytest -q tests/test_ctf.py
```
