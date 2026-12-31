# Attack labs

**Question:** how far can an attacker get on small, ordinary mistakes, and what stops them?

**Answer:** all the way. In a company network I built, 5 weak settings took an outside attacker from the login page to the whole customer list. After the fixes, the same attack was stopped at the first step. In a practice web shop, I exploited the same kinds of mistake one at a time and explained the fix for each.

![The Juice Shop score board after the lab: 9 of 172 challenges solved, one of them for finding the score board itself](../../docs/assets/juice-shop.png)

Everything ran in isolated containers on one machine, a cloud computer I was using. No attack traffic left it, and no real company, person or system was involved.

## Why it matters

A break-in is often a chain of small, dull mistakes, each of which looks survivable on its own. Finding a flaw is only part of a security job. You also have to prove it, explain why the code is wrong and show that the fix works.

## Results

| Lab | Target | What happened |
|---|---|---|
| One application | [OWASP Juice Shop](https://owasp.org/www-project-juice-shop/) v18.0.0, a shop built to be insecure | Nine weaknesses exploited by hand, eight of them written up below with a fix |
| A whole network | Apex Pit Systems, an invented company I built | 5 weaknesses chained into a full breach, then fixed and attacked again |

**Both start in the same place.** A login form that pastes what you type into a database query let me in without a password, in the shop and in the company. The shop shows how many such mistakes one application can hold. The network shows what happens next, when one leaked password opens another door.

## One application, eight flaws

I drove the attacks with `curl`, and a headless browser for the one that needs a page. No scanner and no exploit framework: I built every request by hand, so I could say exactly why it worked.

| Flaw | What I did | Why it worked | The fix |
|---|---|---|---|
| SQL injection in the login | Logged in as admin with the email `admin@juice-sh.op'--` and no real password | The query is built as text, so my quote becomes part of it | Parameterised queries |
| SQL injection in the search | Returned all 22 accounts with a `UNION SELECT` | The same mistake in another place | Parameterised queries |
| Weak password hashes | Matched the admin's hash to `admin123` | MD5 is fast and has no salt | bcrypt, scrypt or Argon2 |
| Broken access control | Read the admin's basket from an ordinary account | The server checks that you are logged in, not that the basket is yours | Check who owns each object |
| Forged token | Used an admin token with no signature | The server trusts the token to say how it should be checked | Fix the algorithm when verifying |
| Exposed file | Downloaded a confidential document without logging in | An internal folder is served to everyone | Keep internal files out of the web root |
| Poison null byte | Got a blocked backup file with `package.json.bak%2500.md` | The filter and the file system read the name differently | Check the final path, and reject null bytes |
| Errors that say too much | Learned which database it uses | The raw error goes to the browser | Log the detail, and send a plain message |

I also ran a cross-site scripting attack in the page. Juice Shop's own tracker marked 8 challenges as solved, not counting the score board. The forged token was not one of them, so I proved it with controls instead: no token, a junk token and a wrong signature all returned 401, and only the unsigned token returned 200.

[Every request and the code for each fix](juice-shop).

## A whole network, one chain

```
  attacker ──[ edge ]── portal ──[ corp ]── intranet
                       (public)            (holds the data)
```

The attacker can reach only the staff portal. The internal server, with the customer database, can be reached only from the portal.

1. **Get in.** A username of `' OR 1=1 -- ` logs in without a password. The staff search has the same flaw and gives up every password hash.
2. **Crack the passwords.** The hashes are plain MD5 of weak passwords. A 16-word list breaks all four in milliseconds.
3. **Reuse one.** The admin's web password also opens their account on the portal server.
4. **Move inward.** An engineer reused theirs on the internal server, one hop away.
5. **Take over.** A copy of Python left with root's powers (SUID) turns any user there into root.

```
direct attacker -> intranet:22 : no route (segmented off from the edge)
WHOAMI swebb
SUID -rwsr-xr-x 1 root root 14472 /opt/pitreport
CUSTOMERS 8 records, total annual fee 324000
```

[The full log](company-network/evidence/attack_vuln.txt).

## Does fixing it work?

| Weakness | Fix |
|---|---|
| SQL injection in the login and search | Parameterised queries |
| MD5 password hashes | Slow PBKDF2 hashes, each with its own random salt |
| Admin's web password reused on the server | A unique, strong password |
| Engineer's web password reused on the internal server | A unique, strong password |
| Python with root's powers | Removed |

The same script against the fixed build:

```
[1] login bypass BLOCKED (query is parameterised)
    UNION dump BLOCKED (no hashes leaked)
[3] portal SSH BLOCKED (the old admin password does not work)
>>> OUTCOME: the chain was stopped before the customer database.
```

A later review found that my first fix used the username as the salt, so I changed it to a random one and ran both builds again. The results were the same.

Stopping the first step hides whether the later fixes work. So a separate check logs in with the new passwords and confirms that the old one is refused on the internal server and the way to root is gone. If one fix had been missed, the next would still break the chain.

[Full notes, both logs and the lab itself](company-network).

## How I built it

1. **Isolate first.** The shop was bound to `127.0.0.1` and the company's networks cannot reach the internet. A practice target is still a live target.
2. **One payload at a time.** Building each request myself meant I understood the query or token it was abusing.
3. **One lab, two builds.** A single setting switches the company between weak and fixed, so the same attack script runs unchanged against both.
4. **Only deliberate holes.** The company's libraries are pinned to patched versions, so every weakness is one of the mistakes above.
5. **Keep the evidence.** The logs of both runs are saved in the repository.

## Problems I ran into

### The build machine could not install system packages

My first design used OpenSSH and a `sudo` mistake. The cloud machine cannot reach the Debian mirrors, so every image failed. I rebuilt all three hosts with only Python packages, and used a SUID interpreter in place of the `sudo` trick.

### The injections came back as noise

In the shop, my first `UNION SELECT` returned error pages. The query closes two brackets, not one, and my shell was mangling the comment at the end. In the company network, the same trick returned real names mixed with the hashes. Starting with text that matches no name left a clean list.

### The forged token looked rejected

I first checked it on a page that returned an empty user, so I assumed it had failed. Another page, which returns 401 without a valid token, showed that it was accepted. That is why I added the control cases.

### Proof that a wall works looked like a crash

One step shows that the attacker cannot reach the internal server directly. Its network cannot even find the name, which raised an error the script did not expect. I had to catch that case, or "working as intended" looked like a bug.

## Limits

- **Both targets are teaching models.** Juice Shop's flaws are deliberate and clean, and real networks have many more machines, logging and intrusion detection.
- **I fixed the company but not the shop.** The shop's fixes are the standard ones, written up and not applied as patches.
- **The network's SSH servers are small Python stand-ins,** chosen so the lab builds anywhere.
- **Cracking used a tiny list against weak passwords.** It shows that weak passwords and MD5 fall quickly, not how real cracking scales.
- **I stopped at the main categories** in the shop and left its harder, multi-step challenges.

## Next steps

Build a small, deliberately vulnerable API of my own and fix it commit by commit, so each change can be read next to the flaw it closes.

## Sources

- [OWASP Juice Shop](https://owasp.org/www-project-juice-shop/): the practice shop.
- [OWASP Top 10](https://owasp.org/Top10/2025/0x00_2025-Introduction/): where these mistakes rank among web flaws.
- OWASP, [Password Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html): why MD5 is unsafe for passwords, and how many PBKDF2 rounds to use.

## Reproduce it

You need Docker with the Compose plugin. Attack only copies you run yourself.

```bash
docker run -d -p 127.0.0.1:3000:3000 bkimminich/juice-shop:v18.0.0   # then follow the notes

cd company-network/lab
./run.sh vuln        # build the network and run the attack, which succeeds
./run.sh hardened    # apply the fixes and run it again, which is stopped
```

Each company run builds the images, saves its log and removes everything. OWASP Juice Shop is MIT licensed.
