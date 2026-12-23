# Security

## Reporting a problem

Please do not open a public issue. Use GitHub's private form:
[report a vulnerability](../../security/advisories/new), also found under **Security** → **Report a vulnerability**. You can write
in English or Portuguese.

Say what you ran, on which system and commit, what happened, and what someone could do with it. Remove keys and personal data
from logs first. This is a small project without a guaranteed response time.

## Supported versions

Only the latest version on the main branch gets fixes.

## What to expect from the software

**The panel**

- It listens only on `127.0.0.1`. It has no login: treat anyone who can use your account on that machine as able to see it.
  Do not expose the port to a network or put it behind a public proxy.
- Requests that change something need the page's own origin and a token.
- It stores short summaries of what sessions do in `estudio/dados/`, which stays out of git. Known secret formats are masked before
  writing, but no mask is perfect. Look before you share that folder.
- To count tokens, it reads Claude Code's session files on your disk. Their text is not sent anywhere.

**The agents**

- They run through Claude Code, with your user's access to files and commands and the permissions you give them there.
- By design, a card that passes its checks is committed, merged and pushed to the game's main branch without asking. Use branch
  protection on your git host if you want a hard limit.
- Text that agents read (cards, web pages, issues) can try to give them orders. Be careful with boards that strangers can write to.

**The hooks**

- They can refuse an action, such as publishing a version you have not released. They only act in Claude Code sessions that load
  them. They reduce accidents; they do not stop someone who wants to get around them.

**Keys**

- No command asks you to type a password, key or token. The two optional integrations (Trello reading, Instagram) read a file that
  you fill in yourself, outside the repository and readable only by you. If a key ever reaches git, revoke it.
