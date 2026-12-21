# USER SNIPE (Discord)

A terminal tool that checks whether **Discord usernames** are free. It runs the same availability check the Discord client uses when you change your username, and tells you the moment a name comes back free.

- Pure Python, standard library only. Nothing to `pip install`.
- Arrow-key menu with everything on one screen: start, settings, filters, speed, tokens, proxies, hits, stats and more. Press Ctrl+C to stop and you're back at the menu.
- 16 word themes (about 1,500 words), 15 name styles, and tools to verify and recheck your hits.
- Webhook alerts, so Discord pings you when a name is free.
- Verify on find: a free name is checked twice before it alerts you, so flukes don't ping you.
- Name scores and hit stats: every hit is ranked 0 to 100, and you can see which name types actually find free names.
- Bulk wordlists: check whole `.txt` files, and clean up, filter or split huge lists by length.
- **Many accounts at once:** every token in `tokens.txt` is its own worker with its own pace and rate-limit timer, sharing one queue of names.
- **Proxies:** HTTP proxies from `proxies.txt`, or `--auto-proxy` to find free ones for you and replace dead ones as it runs. Tested at start, one per account (sticky) or rotating, with automatic failover.
- Slow, polite pacing that backs off on rate limits and rests between bursts.
- Remembers every name it checked, so a restart carries on where it stopped.
- 4 colour skins.

## Read this first

Discord has no public username check, so this tool needs an **account token**, and automating a user account is **against Discord's Terms of Service**. The account can be flagged, locked or banned.

- Use a **throwaway alt account**, never your main.
- **Never share your token.** Anyone who has it controls that account without needing a password.
- The tool only *reports* free names. It never claims one. You claim it yourself in *Settings > My Account > Username*.

## Contents

1. [Setup](#1-setup)
2. [Get your token](#2-get-your-token)
3. [Run it](#3-run-it)
4. [Using the menu](#4-using-the-menu)
5. [Reading the screen](#5-reading-the-screen)
6. [Claiming a name](#6-claiming-a-name)
7. [Webhook alerts](#7-webhook-alerts)
8. [Wordlist files](#8-wordlist-files)
9. [Word themes](#9-word-themes)
10. [Speed and staying safe](#10-speed-and-staying-safe)
    - [Multiple accounts](#multiple-accounts-tokenstxt) and [proxies](#proxies-proxiestxt)
11. [Command-line options](#11-command-line-options)
12. [Troubleshooting](#12-troubleshooting)
13. [Files](#13-files)

## 1. Setup

1. Install [Python 3.9 or newer](https://www.python.org/downloads/). On Windows, tick **Add python.exe to PATH** in the installer.
2. Download this repo (green **Code** button > **Download ZIP**) and unzip it anywhere.

That's all. There's nothing else to install.

## 2. Get your token

Log in to your **alt account** in a browser at `discord.com/app`, then:

1. Press **F12** to open DevTools and click the **Network** tab.
2. Type `api` in the filter box.
3. Click any channel or server in Discord so requests appear in the list.
4. Click a request such as `messages?limit=50` (not `public?...` ones, which may not carry a login header).
5. In the panel that opens, choose **Headers** and scroll to **Request Headers**.
6. Copy the value next to `authorization`. It's one long string with two dots in it.

If you can't see the panel, widen DevTools or undock it into its own window (⋮ menu > Dock side > Undock).

Then give the token to the tool, in one of three ways:

- **`tokens.txt` or `token.txt` (easiest):** create the file in the same folder as `discord_sniper.py`, paste the token on one line, and save. Make sure it isn't saved as `tokens.txt.txt` (turn on *View > File name extensions* in Windows to check). For more accounts, put one token per line (see [Multiple accounts](#multiple-accounts-tokenstxt)).
- **Environment variable:** set `DISCORD_TOKEN` (several tokens separated by commas).
- **Paste when asked:** run the tool and paste it at the prompt. It isn't saved.

> **Warning:** never paste code into the DevTools console because someone told you to. That is how tokens get stolen. The steps above only *read* a header, and nothing is pasted into the browser. Never post your token in a screenshot, chat or issue.

## 3. Run it

| System | How |
| --- | --- |
| Windows | double-click `run.bat` |
| macOS / Linux | `./run.sh` |
| Anywhere | `python discord_sniper.py` |

On start it prints how many accounts it found:

```
accounts loaded: 3 (tokens.txt: 3)
```

If it says `look WRONG`, you copied the wrong value or only part of it. Copy it again. A user token is a single string of about 70 characters with exactly 2 dots.

## 4. Using the menu

The menu opens with everything on one screen. Move with the **↑ / ↓** arrow keys, press **Enter** to open an item, **Esc** to go back. Each line shows its current setting, and a short explanation of the selected line appears under the list.

```
  ▸ Start searching   3 account(s) · proxies auto-search · 5 name types
    Search settings   5 name types · theme all
    Search filter     length 4-6 · no digits
    Speed & safety    3s per account · auto speed
    Tokens            3 usable of 3
    Proxies           8 usable of 8 · sticky · auto
    Hits              27 saved
    Stats             4,210 names tracked
    Wordlists         2 files
    Alerts            webhook on
    Appearance        colour skin: blurple
    Exit              close the program
```

| Item | What it does |
| --- | --- |
| **Start searching** | Runs with your current settings, using every account at once. **Ctrl+C** stops; your stats stay on screen until you press Enter. |
| **Search settings** | Pick the name types (space ticks them), the word theme, max word lengths, double-check on find, show only hits, beep. |
| **Search filter** | Only check names that match: shortest/longest, starts with, ends with, contains, leave out, digits and `_ .` on/off, minimum score. Filters save checks. |
| **Speed & safety** | Delay, fastest delay, rest after N checks, rest length, auto speed. All per account. |
| **Tokens** | See your accounts, add one (hidden input, saved to `tokens.txt`), remove one, check which still work, reload the files. |
| **Proxies** | Use proxies on/off, auto-search free proxies, how many to keep, sticky/rotate, load and test now, see the list, add one. |
| **Hits** | Show your hits (best score first), verify they are still free, recheck old taken names, export to CSV. |
| **Stats** | Which name types find the most free names. |
| **Wordlists** | Check a whole `.txt` file, or clean up, filter and split big lists. |
| **Alerts** | Set, test or remove the webhook that pings Discord on a hit. |
| **Appearance** | Press Enter or ←/→ to change the colour skin. |
| **Exit** | Close the program. |

Your menu choices (name types, filters, speed, proxy options, theme and skin) are saved in `discord_settings.json` and come back next time. A command-line flag you type always wins over a saved value. Tokens and proxies are never stored there, only in `tokens.txt` and `proxies.txt`.

If the arrow-key menu doesn't work in your terminal, start with `--classic-menu` for the old numbered menu. It also appears automatically when the program isn't running in a normal terminal.

**What gives the best results:** very short names and plain dictionary words are almost always taken. Two-word, tagged and swap names find free names far more often than random 2 to 4 character names do. Those are ticked by default.

## 5. Reading the screen

```
  02:14:09  - lunarvelvet        taken
  02:14:12  ★ noprom1ses         FREE  (swap-combo)
  ▸ searched 142   hits 1   · ~18/min · 3.0s · 0:07:51   last: noprom1ses
```

- `-` is a name that's taken.
- `★ ... FREE` is a name that's free. It beeps (`--quiet` turns that off) and is saved to `discord_hits.txt`.
- The bottom line is the live status: names checked, hits, accounts ready out of total, usable proxies, speed, elapsed time and the last hit.
- `~ ... false alarm` means a name looked free but was taken on the second check, so you weren't alerted.
- `(unconfirmed)` means the second check couldn't run (for example a rate limit), so treat that hit with caution.
- `!` lines are rate limits or errors. It waits as long as Discord asks, plus a little extra, and resumes on its own.

### Scores

Every hit gets a score from 0 to 100 and a tier, for example `★ moonlight FREE (combo) · 91 top`. Short names, real words and two real words joined score high. Digits, underscores, periods, long names and unpronounceable strings score lower. The tiers are `top` (85+), `great` (70+), `good` (55+) and `meh`. The hit list (**h**), the CSV export and the end-of-run summary are all sorted best first, and the webhook alert includes the score, so with several hits you know which to claim first.

### Stats

At the end of each run you get a table of how each name type did, and the numbers add up across runs in `discord_stats.json`. Press **i** in the menu for the all-time table. The key column is **free per 1,000**, meaning free names found per 1,000 checks. If one style keeps finding free names and another never does, spend your checks on the first. Delete `discord_stats.json` to reset.

## 6. Claiming a name

The tool never claims names. When you see a ★:

1. Open Discord > **Settings > My Account > Username > Edit**.
2. Type the name and your password, then save.

Do it quickly, because anyone else can take it in the meantime. Press `v` in the menu first if you want to double-check it's still free. A name showing as free isn't a guarantee. Discord can still refuse some names when you try to set them (reserved or filtered words, for example).

## 7. Webhook alerts

Get a Discord message when a name is free, so you can leave the tool running.

1. In a server you own: **Channel settings > Integrations > Webhooks > New Webhook > Copy Webhook URL**.
2. Create `webhook.txt` next to the script and paste the URL on one line. You can also set `DISCORD_WEBHOOK`, or pass `--webhook URL`.
3. Run the tool and press **w** in the menu to send a test. The start screen also says `webhook alerts: on`.

Treat the webhook URL like a password. Anyone who has it can post to that channel.

## 8. Wordlist files

Put your own `.txt` wordlists in the `wordlists/` folder. Names can be one per line, or separated by spaces or commas, in any case. Junk characters are stripped and duplicates removed.

**Check a whole file:** press **l** in the menu, pick the file, then choose the shortest and longest name to keep and the order (`shuffle`, `az` or `file`). Or from the command line:

```
python discord_sniper.py --list wordlists/example.txt
python discord_sniper.py --list words.txt --list-min 4 --list-max 6 --list-order az
```

Names already in `discord_checked.txt` are skipped, so you can stop and restart freely.

**Process big lists:** press **p** in the menu, or run `python discord_sniper.py --helper`. It can:

1. **Clean up:** lowercase, strip junk, one name per line, remove duplicates, saved as `name.clean.txt`.
2. **Filter by length:** keep only a length range, saved as `name.4-6.txt`.
3. **Split by length:** one file per length, `name.4char.txt`, `name.5char.txt` and so on.

Your original file is never changed. All output goes into `wordlists/`.

## 9. Word themes

Press **t** in the menu to cycle, or use `--theme name`.

`all` (default, about 1,500 words), `soft`, `dark`, `nature`, `cosmic`, `myth`, `gaming`, `music`, `ocean`, `luxe`, `tech`, `animals`, `sweet`, `anime`, `slang`, `looks`.

- Add your own words with `--wordfile mywords.txt` (one word per line).
- Limit word length with `--max-word 8`.
- Change colours with `--skin` (`blurple`, `ember`, `matrix`, `ice`), or press **s** in the menu.
- The start-screen art is whatever is in `art.txt`. Replace it with your own.

## 10. Speed and staying safe

The defaults are deliberately slow to protect your account: about 3 seconds per check, speeding up to 2 seconds while Discord keeps answering. On a rate limit it waits as long as Discord asks, slows down, and learns how many checks it can do before resting.

| Goal | Command |
| --- | --- |
| Safest | `python discord_sniper.py --delay 5 --min-delay 4 --burst 60 --rest 5 --fixed` |
| Balanced | the default |
| Faster (riskier) | `python discord_sniper.py --delay 2 --min-delay 1.5 --burst 100 --rest 3` |

Speeds below are **per account**. Three accounts at 3 seconds each check about three times as many names per minute as one.

### Multiple accounts (`tokens.txt`)

Put one token per line in `tokens.txt` (blank lines and lines starting with `#` are ignored). You can also use `token.txt`, `--tokens FILE` or `DISCORD_TOKEN`; all of them are combined and duplicates are removed.

- Each account is a worker with its **own** delay, rate-limit timer, burst size and rest cycle, and the workers start staggered so they don't fire together.
- All workers pull from **one shared queue**, so no name is checked twice. If an account gets rate limited, only that account waits, and its name goes back to the queue for another account.
- A token Discord rejects (401) or flags (403) is dropped for the rest of the session; the others carry on. The run only stops when no accounts are left.
- Tokens are never printed in full. Accounts show as `#2(…ab12)`.

### Proxies (`proxies.txt`)

If `proxies.txt` exists next to the script (or you pass `--proxies FILE`), every request goes through your proxies. One proxy per line, in any of these forms:

```
host:port
user:pass@host:port
host:port:user:pass
http://user:pass@host:port
```

Only **HTTP proxies** are supported, since that needs no extra libraries. `socks4`/`socks5` lines are reported and skipped.

- **At start** every proxy is tested against Discord's public gateway endpoint (no login is sent) and dead ones are dropped. Use `--no-proxy-test` to skip this.
- `--proxy-mode sticky` (default): each account keeps one proxy, and the least-used one is chosen first. It only moves to another proxy if its own fails. This looks the most like normal use of an account.
- `--proxy-mode rotate`: every request uses the next proxy in turn.
- A proxy that can't connect rests 20 seconds, then 40, 80 and so on, and is dropped after 5 failures in a row. A proxy that rejects its login (407) is dropped at once.
- A block page from Discord's gateway (a 429 or 403 that isn't JSON) rests that **proxy**, not the account. A normal Discord rate limit (JSON with `retry_after`) rests the **account**.
- **It never falls back to your own IP.** If every proxy is dead it stops and tells you. Use `--no-proxy` if you want a direct connection.

### Free proxies, found automatically (`--auto-proxy`)

```
python discord_sniper.py --auto-proxy
```

No `proxies.txt` needed. It downloads public free HTTP proxy lists, tests hundreds of them against Discord's gateway endpoint, keeps the ones that really work, and **keeps searching while it runs**: when a proxy fails twice in a row or gets blocked by Discord's gateway it is dropped, and a background search finds new ones to keep `--auto-proxy-count` (default 10) usable. If `proxies.txt` also exists, those proxies are used too and the free ones top them up.

- It starts as soon as every account has a working proxy, then fills up to the target in the background.
- If the pool runs dry it waits for the search instead of using your own IP.
- Use your own lists with `--proxy-source URL` (plain `ip:port` lines, repeat for several). That replaces the built-in lists (TheSpeedX, monosans and proxifly on GitHub).
- Expect a low success rate: often only 1 to 3 in 100 free proxies work with Discord, and each one lasts minutes to hours. The first search can take up to 2 minutes, and speed will be slower and less steady than paid proxies.
- Your token stays safe in transit: requests go through an encrypted tunnel (HTTPS CONNECT) and certificates are still checked, so a free proxy sees only that you connected to discord.com, not your token or the answers.

Which limit actually slows you down (per account or per IP) is decided by Discord and can change. More accounts raise the per-account ceiling, and proxies keep many accounts from sharing one IP. If you only have one account, proxies mostly help with IP-level limits.

Tips:
- Run in sessions of about an hour instead of non-stop for days.
- Stop right away on a 403, a captcha or a verification prompt.
- Don't use an account you'd hate to lose. If you run several accounts, give them proxies rather than one shared connection.

## 11. Command-line options

Passing `--mode` or `--patterns` skips the menu and runs once.

```
python discord_sniper.py --mode words
python discord_sniper.py --mode combos
python discord_sniper.py --mode tags --theme dark
python discord_sniper.py --mode swap
python discord_sniper.py --mode random --patterns 3l 4l
python discord_sniper.py --mode verify
python discord_sniper.py --mode recheck
python discord_sniper.py --wordfile mine.txt
python discord_sniper.py --list wordlists/example.txt
python discord_sniper.py --helper
python discord_sniper.py --no-verify
python discord_sniper.py --hits-only --quiet
python discord_sniper.py --classic-menu
```

Accounts and proxies:

```
--tokens FILE         extra token file (also read: tokens.txt, token.txt, DISCORD_TOKEN)
--proxies FILE        proxy list (default: proxies.txt if it exists)
--proxy-mode sticky   sticky (default) or rotate
--auto-proxy          search free proxy lists and keep replacing dead ones
--auto-proxy-count 10 usable free proxies to keep (with --auto-proxy)
--proxy-source URL    your own proxy list URL for --auto-proxy (repeatable)
--no-proxy            ignore proxies.txt, connect directly
--no-proxy-test       skip the start-up proxy test
```

All pacing options:

```
--delay 3         starting pause between checks, in seconds (per account)
--min-delay 2     fastest allowed pause (never below 1)
--burst 0         checks before an automatic rest (0 = it learns the number)
--rest 2          minutes to rest between bursts
--fixed           no automatic speed changes
--max-len 14      longest two-word name
--max-word 0      longest single word (0 = no limit)
```

## 12. Troubleshooting

| You see | What it means and what to do |
| --- | --- |
| `token rejected (401)` | Discord doesn't accept the token. Check the `looks right` line at start. Re-copy the token, make sure the account still logs in normally, and note that changing the password or logging out everywhere invalidates old tokens. Also check that no old `DISCORD_TOKEN` variable is overriding `token.txt`. |
| `account blocked or flagged (403)` | The token is valid but Discord is restricting the account. Stop using this account for the tool. |
| `rate limited, waiting ...` | Normal. That account waits and resumes, the others continue. If it happens constantly, raise `--delay`. |
| `lots of errors in a row` | Probably a network problem or a Discord outage. It pauses for a minute by itself. |
| `no token` | It couldn't find a token. Check `tokens.txt` is in the same folder and isn't named `tokens.txt.txt`. |
| `account #2(…ab12): token rejected (401), dropped` | That one account is unusable, the others keep running. Replace its line in `tokens.txt`. |
| `proxy ... failed`, `resting it` | Normal with unreliable proxies. It switches to another one. Free proxy lists are mostly dead; the start-up test drops them for you. |
| `every proxy is dead or rejected, stopping` | No proxy works any more. Replace them, or run with `--no-proxy`. |
| `'socks5' proxies aren't supported` | Only HTTP proxies work. Ask your provider for the HTTP endpoint, or use a different list. |
| Can't paste into the prompt | Use `token.txt` instead. |
| `python is not recognized` | Reinstall Python and tick **Add python.exe to PATH**. |
| Webhook test does nothing | Check the URL starts with `https://discord.com/api/webhooks/` and that the webhook wasn't deleted. |

## 13. Files

| File | What it is |
| --- | --- |
| `discord_sniper.py` | the tool |
| `art.txt` | start-screen text art |
| `run.bat` / `run.sh` | launchers for Windows / macOS and Linux |
| `tokens.txt` / `token.txt` | your tokens, one per line (you create it, git-ignored; see `tokens.example.txt`) |
| `proxies.txt` | your HTTP proxies, one per line (you create it, git-ignored; see `proxies.example.txt`) |
| `webhook.txt` | your webhook URL (you create it, git-ignored) |
| `discord_hits.txt` | free names found |
| `discord_checked.txt` | every name checked, with the time, so it never repeats one |
| `discord_hits.csv` | made by the export tool, with scores |
| `discord_stats.json` | running hit-rate stats per name type and theme |
| `discord_settings.json` | your saved menu settings (made by the program, git-ignored) |
| `wordlists/` | your wordlist `.txt` files, and the helper's output |

## Disclaimer

Not affiliated with, endorsed by or sponsored by Discord Inc. "Discord" is a trademark of its owner. Automating a user account violates Discord's Terms of Service, and accounts that do it can be limited or banned. Discord can change or restrict the endpoint this tool uses at any time. Use it at your own risk, keep the request rate low, and don't use it to impersonate anyone, harass people, or take names to sell.

## Help

dm **089wg** on Discord for help or questions.

## License

[MIT](LICENSE)
