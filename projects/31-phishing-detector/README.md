# Phishing detector

**Question:** can a model spot phishing it has never seen, and say why?

**Answer:** mostly, but not well enough to trust alone. On real emails from 2021 to 2026, it caught 69% of phishing, while counting typical warning words caught 14%. It also flagged 22% of honest mail, mostly real account notices that read just like the fakes. So the [checker](../../docs/phishing-check/index.html) shows its reasons, looks at the links separately and never calls a message safe.

![Phishing caught and honest mail flagged, for the model and for counting warning words](../../docs/assets/phishing-detector.png)

## Why it matters

Phishing was the way in for [16% of the breaches](https://pushsecurity.com/blog/verizon-dbir-2026-review) in Verizon's 2026 report, and filters let some of it through. When a doubtful message arrives, a bare "94% phishing" teaches you nothing. Seeing which words and which part of a link look wrong does, and it lets you disagree with the model when it is mistaken.

## Results

The model was tested on kinds of mail it had not learned from. Settings and alarm levels were saved in the repository before any of these emails were scored, except the first row, which was used to choose them.

| Test | Phishing caught | Honest mail flagged |
|---|---|---|
| Real phishing from 2020 to 2022, and old honest mail | 86% of 395 | 1% |
| **Real emails, 2021 to 2026** | **69% of 117** | **22% of 69** |
| Written by a program | 72% of 1,000 | 14% of 1,000 |
| Written by an AI | 99.5% of 1,001 | none in the set |

- **The newer real emails matter most.** With so few, the true rates could be 60% to 77% caught and 13% to 33% flagged.
- **It beats counting warning words on the newer real emails.** That rule flagged only 10% of the honest mail, so it had it easier. Held to the same 10%, the model still catches 54% of the newer phishing against 14%. On the program-written set, the rule flagged no honest mail at all. Held to that, the model catches 2% and the rule 4%, so its lead depends on accepting some false alarms.
- **The AI-written set is easy,** not proof that AI phishing is easy to catch. Its messages follow a few near-identical patterns.
- **Ordinary spam isn't phishing.** The model flagged 15% of the 75 advertising emails in the newer set.
- **Most alarms would be wrong in a normal inbox.** If 1 email in 100 were phishing, only about 3 alarms in 100 would be real at these rates.

## Method

1. **Learn from old mail.** Training used 4,565 phishing and fraud emails from up to 2022 and about 50,000 honest and spam emails, mostly from 1998 to 2008.
2. **Score single words.** A logistic regression gives each of 4,616 words a weight. A message's score is the sum of its words' weights, scaled by length, so the reasons shown are exactly what made the score.
3. **Set the alarm level on mail from places it had not seen.** Each collection of honest mail was left out in turn. The alarm was set where 1% of the left-out mail would be flagged, and "be careful" at 5%.
4. **Check links by rule.** The page looks for bare numbers instead of names, borrowed company names, lookalike letters, shortened links and a few more. A strong sign raises the verdict to "be careful" even when the wording is ordinary.

### Why the links have no model

A popular set of 235,795 web addresses looks perfect for this. But every honest address in it is a home page starting with `https://www.`, so one line of code sorts the set with 99.6% accuracy and learns nothing about phishing.

I removed that clue by keeping only the site names, trained a model on them, and tried it on two other collections:

| Site names from | Phishing caught | Honest sites flagged |
|---|---|---|
| The same set, held back | 52% | 4% |
| ISCX, 2016 | 38% | 6% |
| PhishStorm, 2014 | 17% | 16% |

On the last one it was no better than guessing. The plain rules find less, but they are almost never wrong about an honest site: each strong sign I could test appeared on at most 0.05% of them.

## Privacy and safety

- **Nothing you paste leaves your browser.** The page's security policy blocks every outgoing connection, so it could not send your message even if its code tried to. It also turns off spell checking in the box, because some browsers send that text to a server.
- **Links can't be clicked.** They are shown broken up, as `example[.]com`, and the page never opens or looks one up.
- **No real phishing is published here.** The examples are made up and use addresses that are reserved for that purpose. The downloaded emails stay out of the repository.

## How I built it

1. **Look for shortcuts first.** Before training on links, I checked whether a single rule could solve the data. It could, which ruled that data out for training on full addresses.
2. **Keep only words that several collections share.** A word had to appear at least 20 times in each of three collections, so that no word just marks where a message came from.
3. **Choose settings without the test emails,** then save everything and test once.
4. **Run the page's own code in the tests.** The scores above come from the same JavaScript that visitors use, and a test checks that it agrees with the Python version.

## Problems I ran into

### The model learned someone's name

In an early version, "jose" was the second strongest sign of phishing. The main phishing collection comes from the inbox of a researcher called Jose Nazario, so his name was in the greetings. Common first names are now left out, along with leftovers of web addresses and mail headers.

### "Lottery" counted as innocent

I first treated all spam as harmless, which gave better scores. But the old spam collections include plenty of scams, so the model learned that "lottery" and "winning" were good signs. It now trains twice: the first pass finds spam that reads like fraud, and the second leaves it out. Together with leaving out names, that lowered the share of 2020 to 2022 phishing caught from 88% to 86%, but the reasons make more sense.

### 1% false alarms became 22%

The alarm was set to flag 1% of honest mail. On newer mail it flagged 22%. The honest training mail is from before 2009, when few services sent password resets and login alerts, so the model hardly saw any. I left the result as it is, because changing the model after seeing the test would make the test worthless.

## Limits

- **It reads wording, not truth.** A genuine password reset and a good copy of one look the same to it. One of the page's examples shows this.
- **It misses quiet scams.** "Are you available? I need some gift cards" reads like a normal note, and it was not flagged.
- **English only,** and words spelled with lookalike letters from other alphabets are skipped.
- **No sender check.** Real filters also use who sent a message and whether that can be proved. Pasted text doesn't include it.
- **The newer emails come from one university and a few private inboxes,** labelled by hand. At least one email marked honest looks like a scam.

## Next steps

- Train on recent account notices, which needs a public collection of them, then test on emails that have not been used here.
- Read the full headers of a saved email, so the sender can be checked too.

## Sources

- Champa, Rabbi and Zibran, [Phishing Email Curated Datasets](https://zenodo.org/records/8339691): training emails.
- [PhishPLENS](https://zenodo.org/records/23579138), [Phishing Validation Emails](https://zenodo.org/records/25444729) and [AIGPED](https://zenodo.org/records/25526721): test emails.
- [PhiUSIIL](https://archive.ics.uci.edu/dataset/967/phiusiil+phishing+url+dataset): web addresses.

## Reproduce it

Install the repo as described in the [main README](../../README.md), with [Node](https://nodejs.org) 20 or newer, then from this folder:

```bash
python fetch.py
python run.py
```

The first command downloads about 480 MB of real scams and honest mail. Don't open the links in it. The second takes about a minute. `python run.py --develop` stops before the test emails. Full tables are in [`results`](results), and the model is in [`src/racelab/phishing.py`](../../src/racelab/phishing.py).

Training emails: [Phishing Email Curated Datasets](https://zenodo.org/records/8339691) by Champa, Rabbi and Zibran. Test emails: [PhishPLENS](https://zenodo.org/records/23579138), [Phishing Validation Emails](https://zenodo.org/records/25444729) and [AIGPED](https://zenodo.org/records/25526721), of which I used the messages written by Claude. Web addresses: [PhiUSIIL](https://archive.ics.uci.edu/dataset/967/phiusiil+phishing+url+dataset). All are CC BY 4.0. ISCX-URL2016 and PhishStorm, in the form [shared by the PhishVN study](https://zenodo.org/records/24301295), were used for testing only and keep their publishers' terms.
