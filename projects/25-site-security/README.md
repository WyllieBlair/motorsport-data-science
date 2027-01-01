# Security test of this website

**Question:** could someone attack this website?

**Answer:** not easily. I tried 315 attacks on a copy of the site, and 310 failed the first time. After the fixes, all 315 fail. The biggest risk was behind the pages: 26 outside packages could have changed the site while it was being published, and now only 1 is used.

## What I found and fixed

| ID | Weakness | Likelihood | Impact | Risk | Fix |
|---|---|---|---|---|---|
| W1 | Publishing installed 26 outside packages, at whatever version was newest that day | Low | High | Medium | Only the one package it needs is installed, and its file must match a stored fingerprint |
| W2 | The strategy simulator allowed code written into the page | Low | Medium | Low | Its code moved to a separate file, and the page now has the same strict rules as the others |
| W3 | A project's write-up could contain running code | Low | Medium | Low | The site refuses to build if one does |
| W4 | New package versions were suggested as soon as they came out | Low | High | Medium | They wait seven days, because bad releases are usually noticed quickly |
| W5 | A lap's id from Garage 61 became a file name without a check | Low | Low | Low | Ids that could point to another folder are refused |
| W6 | A broken link ending stopped a script on project pages | Medium | Low | Low | The page ignores the ending and carries on |

How I rated them:

- Likelihood is low if someone else's defences or my own review would have to fail first, and medium if a visitor only has to open a bad link.
- Impact is low if part of one page breaks or one file is misplaced, medium if code could run on one page, and high if every page could change.
- Risk combines the two, following [OWASP's risk table](https://community.owasp.org/OWASP_Risk_Rating_Methodology). Low likelihood with high impact is medium. I call everything below that low.

The first one matters most because the site's other defences could not have stopped it. To prove it, I made a harmless package that adds a hidden note to pages. Installed next to the real ones, it changed all 32 pages when the site was built. A real attacker could have changed the security rules on the page in the same way.

I also searched all 157 saved versions of the code, on every branch, for passwords, access keys and personal details. There were none.

## Why attack a site with nothing to steal

This site has no accounts, no forms and no database, so it looks as if there is nothing to steal. But anyone who could change a page could use it to attack the people who read it. The site also loads live race data from another service, opens files that visitors choose, and is rebuilt by automatic tools after every change. Each of those is a way in.

## All 315 attacks

| Attack | Tried | Failed at first | Fail now |
|---|---|---|---|
| Code or outside content added to a page | 140 | 137 | 140 |
| A link with a harmful ending | 140 | 138 | 140 |
| Race data that has been tampered with | 25 | 25 | 25 |
| A harmful lap file | 10 | 10 | 10 |

Three of the five that worked ran code on the [strategy simulator](../../docs/simulator/index.html). The other two only stopped part of a project page from working.

None of the five was a complete way in. In the first group I put the attack on the page myself, to see whether the site's second line of defence would hold. I found no way for an outsider to put it there.

## How the attacks ran

1. List the ways in. For each one, ask who controls it: a visitor, a link, the race data service, a package author or someone proposing a change.
2. Attack a copy. A script opens 14 pages in a real browser, with every outside address answered by the script. It never touches the live site, GitHub or the race data service.
3. Check that the test can fail. I ran the first group again with the site's security rules taken out. All 140 attacks then worked, so a pass means the rules did their job.
4. Fix, then attack again. The same script ran before and after. The simplest fixes also have tests that run on every change.

The outside content is what each page's [content security policy](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/CSP) should block: scripts, pictures, styles, frames and forms from somewhere else. The tampered race data had code in the names, a lap number of 200 million, missing values and the wrong layout. The lap files included one with 900,000 rows and one with 200,000 columns.

## Writing the attack script

I read the code first, looking for every place where a page uses something from outside, such as the address bar, a file or race data. That gave the list of attacks. One script then runs them all. It serves the site, answers in place of the race data service, and records whether code ran, data left the page, or a script stopped.

I ran ready-made checkers too. [zizmor](https://docs.zizmor.sh/) reads the publishing setup, [Bandit](https://bandit.readthedocs.io/) the Python code and [pip-audit](https://pypi.org/project/pip-audit/) the installed packages. zizmor found the missing seven-day wait. Bandit's eight warnings were all about code that only uses fixed addresses or names. pip-audit found one known flaw, in a picture library whose affected feature this project doesn't use.

Where I could, I fixed the cause and not the attack. Moving the simulator's code out of its page let me remove the exception to the rules, instead of trying to spot bad code.

## Problems I ran into

### Passing proved nothing at first

My first run showed nearly every attack failing. That could have meant the site was safe or that the test was broken. Running it again without the security rules settled it, because then every attack worked.

### The page rules could be rewritten

Every page carries its own security rules, which looked like the main defence. But the same build that installs the packages also writes those rules, so a bad package could remove them. Attacking pages alone would have missed this, so I tested the publishing step separately.

### My own fixes nearly broke two things

One line of the new publishing setup was not valid, so the site would have stopped updating after the change was merged. zizmor could not read the file, which gave it away. The stricter rules also blocked a small piece of code I had missed in the simulator's form, and only the browser's error log showed it. Both are fixed, and tests now look for them.

## Limits

- I tested my own site, so I may share its blind spots. Someone else would try different things.
- GitHub is out of scope. It hosts the site, and I had no permission to attack it. My account and repository settings matter too, and this test doesn't score them.
- Another site can show this one in a frame. Preventing that needs a setting GitHub Pages doesn't offer. There is nothing here to trick a visitor into clicking, so I accept it.
- Pages may still use styles written into them. The charts need this. It can change how a page looks, but it can't run code or load anything from another site.
- Bad data can still be wrong data. If the race data service sent false lap times, the pages would show them. They just can't be used to run code.

## Next steps

- Run the attacks again whenever a new interactive page is added.
- Ask someone else to try, and publish what they find once it is fixed.

## Sources

- OWASP, [how to report a security test](https://wstg.owasp.org/latest/18-Reporting/01-Reporting_Structure) and [how to rate a risk](https://community.owasp.org/OWASP_Risk_Rating_Methodology).
- MDN, [Content Security Policy](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/CSP).
- [zizmor](https://docs.zizmor.sh/), [Bandit](https://bandit.readthedocs.io/) and [pip-audit](https://pypi.org/project/pip-audit/): the ready-made checkers.

## Reproduce it

Install [Playwright](https://playwright.dev/) for Node.js and build the site as described in the [main README](../../README.md), then from this folder:

```bash
node attack.cjs
```

It takes about a minute and writes `results/after.json`. To attack the site as it was before, check out commit `9faffd7` in another folder, build it there, and run `node attack.cjs path/to/that/docs before`. Both sets of [results](results) are saved here.
