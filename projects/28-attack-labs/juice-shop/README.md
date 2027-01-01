# Juice Shop security lab

_The full notes for one part of [Attack labs](../README.md)._

**Question:** how many classic web weaknesses can a modern-looking shop still hide?

**Answer:** I ran OWASP Juice Shop, a deliberately insecure practice shop, in an isolated container and worked through its flaws. I exploited and confirmed 8 of them: two kinds of SQL injection, cross-site scripting, a broken access-control leak, an unsigned-token forgery, unsalted password hashes, a confidential-file download, and a filter bypassed with a poison null byte. Each one came from a small, nameable mistake in the code, and each has a short fix. With the error messages in finding 8, they fall into four of the ten categories in the [OWASP Top 10:2025](https://top10.owasp.org/2025/0x00_2025-Introduction/). The app's own tracker marked 8 challenges as solved. The forged token was not one of them, so I proved it separately.

![The Juice Shop score board after the lab: 9 of 172 challenges solved, with the exploited flaws grouped by Juice Shop's own labels: Injection, XSS, Broken Access Control, Sensitive Data Exposure, Improper Input Validation and Security Misconfiguration.](../../../docs/assets/juice-shop.png)

## Why it matters

Finding a flaw is only part of the job. You also have to prove it, explain *why* the code is wrong, and say how to fix it. Reading about SQL injection is not the same as watching a login form hand you an admin session. Juice Shop is built for exactly this: it is a real Angular and Node shop with real vulnerabilities, published by OWASP so people can practise safely and legally. Everything here was done against my own copy, which only that machine could reach, and the write-up is my own analysis of what I saw.

## How I ran it

Juice Shop v18.0.0, from the official Docker image, bound to `127.0.0.1` so nothing was exposed:

```bash
docker run -d -p 127.0.0.1:3000:3000 bkimminich/juice-shop:v18.0.0
```

I drove the attacks with `curl` for the HTTP ones and a headless browser for the one that needs a page to run the payload. No scanner and no exploit framework: every request below is one I built by hand, so I could say exactly why it worked.

The code is MIT licensed, and OWASP encourages people to write up what they find, as long as they attack their own instance. I did not copy the project's official solution guide; the explanations and fixes here are mine.

## The flaws

The headings use Juice Shop's own names for most of these. In the OWASP Top 10:2025 they are:

| Finding | Category |
|---|---|
| 1, 2 and 7, and the cross-site scripting | A05 Injection |
| 3 and 5 | A04 Cryptographic Failures |
| 4 and 6 | A01 Broken Access Control |
| 8 | A10 Mishandling of Exceptional Conditions |

### 1. SQL injection: logging in as admin without a password

The login endpoint built its query by pasting the email straight into a string. Sending the email `admin@juice-sh.op'--` closes the string early and comments out the password check:

```bash
curl -X POST http://127.0.0.1:3000/rest/user/login \
  -H 'Content-Type: application/json' \
  --data '{"email":"admin@juice-sh.op'"'"'--","password":"x"}'
```

The server replied with a signed admin session token. No password was ever checked. A bare `' OR 1=1--` logs in as whoever the database returns first, which is also the admin.

**The bug.** The query is assembled as text, so my quote becomes part of the SQL, not data inside it.

**The fix.** Never build SQL by concatenation. Use a parameterised query, where the database is handed the value separately and can never read it as code:

```js
// vulnerable
db.query(`SELECT * FROM Users WHERE email = '${email}' AND password = '${hash}'`)
// fixed
db.query('SELECT * FROM Users WHERE email = ? AND password = ?', [email, hash])
```

### 2. SQL injection: stealing every user's credentials

The product search had the same flaw. The query ends `...)) ORDER BY name`, so a `UNION SELECT` with nine columns (the Products table's width) lets me return rows from any table instead:

```
GET /rest/products/search?q=x')) UNION SELECT id,email,password,role,5,6,7,8,9 FROM Users--
```

That returned all 22 accounts: email, role, and password hash for each. The write-up does not publish the hashes.

**The fix.** Same as above, a parameterised query. The search term should only ever be matched against product names, never spliced into the statement.

### 3. Unsalted MD5 password hashes

The hashes from finding 2 are plain MD5, with no salt. MD5 is fast and unsalted hashes can be reversed by lookup. The admin's hash is `0192023a7bbd73250516f069df18b500`, and a one-line check confirms it:

```python
import hashlib; hashlib.md5(b'admin123').hexdigest()
# 0192023a7bbd73250516f069df18b500
```

So the SQL injection above does not just leak hashes, it effectively leaks passwords.

**The fix.** Store passwords with a slow, salted, purpose-built function such as bcrypt, scrypt or Argon2. Each password then needs its own expensive crack, and a stolen database is far less useful.

### 4. Broken access control: reading another user's basket

I registered an ordinary account and asked for basket number 1, which belongs to the admin:

```bash
curl http://127.0.0.1:3000/rest/basket/1 -H "Authorization: Bearer <my-token>"
```

It returned the admin's basket. The endpoint checks that you are logged in, but never that the basket is *yours*. This is an insecure direct object reference: the id in the URL is trusted on its own.

**The fix.** Authorise every object, not just the route. Load the basket, then check `basket.UserId === session.userId` before returning it, and return 403 otherwise.

### 5. Broken authentication: forging an unsigned token

Sessions are JSON Web Tokens signed with RS256. A token is three parts: a header naming the algorithm, the data, and a signature. I built a token with the header algorithm set to `none`, the data set to an admin, and an empty signature, then used it:

```
Header:  {"typ":"JWT","alg":"none"}
Payload: {"data":{"id":1,"email":"jwtn3u@juice-sh.op","role":"admin"},...}
Signature: (empty)
```

To be sure it was the `none` trick and not loose parsing, I checked the alternatives: no token, a garbage token, and a normal token with a wrong signature all returned **401**. Only the unsigned `none` token was accepted and returned **200**. The verifier trusted the attacker-controlled algorithm field and skipped the signature.

**The fix.** Pin the algorithm when you verify: `jwt.verify(token, publicKey, { algorithms: ['RS256'] })`. Never let the token's own header decide how it is checked, and never accept `none`.

### 6. Sensitive data exposure: a confidential file served to anyone

A static folder was served without a login:

```bash
curl http://127.0.0.1:3000/ftp/acquisitions.md
# "This document is confidential! Do not distribute!"
```

An internal document about planned acquisitions was one GET away.

**The fix.** Do not serve a directory of internal files from the web root. Put real documents behind authentication and authorisation, and keep only genuinely public assets in a public folder.

### 7. Improper input validation: a poison null byte past the filter

The same folder blocks backup files by extension. Asking for `package.json.bak` directly returned **403**. But appending a URL-encoded null byte and a fake extension slipped past it:

```bash
curl 'http://127.0.0.1:3000/ftp/package.json.bak%2500.md'   # 200, full file
```

The whitelist sees a name ending in `.md`, while the file layer stops reading at the null byte and opens `package.json.bak`. The two disagree, and the gap is the hole.

**The fix.** Reject any path containing a null byte outright, decode once before checking, and validate the final resolved path rather than the raw string. A filter and the thing it protects must agree on what the name is.

### 8. Security misconfiguration: errors that describe the database

When a broken query reached the database, the server returned the raw error to the browser:

```
Error: SQLITE_ERROR: unrecognized token: "x'%'"
```

That one line tells an attacker the database is SQLite and hints at the query's shape, which is a map for findings 1 and 2.

**The fix.** Catch errors centrally. Log the detail on the server, and send the client a generic message with no stack trace, SQL or engine name.

## What I did not get working

I report only what I actually confirmed. The forged-token challenge in finding 5 was verified by the server's own 401-versus-200 behaviour, but Juice Shop's gamified tracker did not light up its named badge for it, so I treat the finding as proven by the HTTP behaviour rather than by the badge. I also did not touch the harder multi-step challenges (such as the deluxe-membership or deserialization chains); the eight above cover four of the ten categories in the OWASP Top 10:2025.

## How I built it

1. **Isolate first.** I bound the container to `127.0.0.1` so the deliberately vulnerable app was never reachable from outside the machine. A practice target is still a live target.
2. **One payload at a time, by hand.** No scanner. Building each request myself meant I understood the query or token it was abusing, which is what the write-up needed.
3. **Prove the mechanism, not just the result.** For the token forgery I added control cases (no token, junk token, bad signature) so the 200 could only be explained by the `none` algorithm.
4. **Let the target confirm the hit.** Juice Shop marks a challenge solved when it detects the matching exploit. I read `/api/Challenges` to see which of my attacks it recognised, as an independent check that each one truly landed.
5. **Browser only where needed.** Seven of the eight are pure HTTP. The cross-site scripting one needs a page to execute the payload, so I ran it headless and caught the dialog it raised.

## Problems I ran into

### The UNION injection kept returning an error page

My first `UNION SELECT` attempts came back as HTML error pages, not JSON. Two things were wrong. The search query wraps its conditions in two brackets, so the injection has to close `))`, not one; and my shell was mangling the trailing `--` comment. Encoding the payload into the URL and matching the bracket count fixed it, and the nine-column table returned cleanly.

### The forged token looked rejected at first

My first check was the `whoami` endpoint, which returned an empty user for the forged token, so I assumed it had failed. It had not: `whoami` just reads its data differently. Testing against an endpoint that returns 401 without a valid token (another user's basket) showed the forged token was accepted after all. The lesson was to pick a check whose success and failure are unambiguous, which is why I added the control cases.

### The pre-built browser needed the right binary

The headless browser for the XSS test would not start against a freshly installed driver, because the environment ships its own matching browser build. Pointing the launcher at that bundled binary, in headless no-sandbox mode, let the payload run and raise its dialog.

## Limits

- This is a teaching app whose flaws are deliberate and clean. Real applications hide fewer, subtler versions of the same mistakes, and finding them takes far longer.
- The fixes are the standard, correct ones, but I applied them to my understanding of the code, not as patches to Juice Shop itself; that was not the goal here.
- I stopped at eight findings across the main categories rather than clearing every challenge. The point was depth of explanation, not a high score.

## Next steps

Rebuild a small, deliberately vulnerable API of my own and then fix it, commit by commit, so each change can be read next to the flaw it closes. That turns this lab from "I can break someone else's app" into "I can build one that does not break the same way".

## Reproduce it

You need Docker. The attack scripts are not part of the portfolio's Python package; they are a handful of `curl` commands and one short browser script, all shown above. Start the target with the `docker run` line near the top, then work through the findings in order. Stop and remove the container when you are done:

```bash
docker rm -f $(docker ps -q --filter ancestor=bkimminich/juice-shop:v18.0.0)
```

OWASP Juice Shop is MIT licensed. Attack only an instance you run yourself.
