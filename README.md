# USER SNIPE (Discord)

A terminal tool that checks whether **Discord usernames** are free. It runs the same availability check the Discord client uses when you change your username, and tells you the moment a name comes back free.

- Pure Python, standard library only. Nothing to `pip install`.
- Menu-driven: pick what to check, press Ctrl+C to stop, and you're back at the menu.
- 16 word themes (about 1,500 words), 15 name styles, and tools to verify and recheck your hits.
- Webhook alerts, so Discord pings you when a name is free.
- Verify on find: a free name is checked twice before it alerts you, so flukes don't ping you.
- Name scores and hit stats: every hit is ranked 0 to 100, and you can see which name types actually find free names.
- Bulk wordlists: check whole `.txt` files, and clean up, filter or split huge lists by length.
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

- **`token.txt` (easiest):** create a file called `token.txt` in the same folder as `discord_sniper.py`, paste the token on one line, and save. Make sure it isn't saved as `token.txt.txt` (turn on *View > File name extensions* in Windows to check).
- **Environment variable:** set `DISCORD_TOKEN`.
- **Paste when asked:** run the tool and paste it at the prompt. It isn't saved.

> **Warning:** never paste code into the DevTools console because someone told you to. That is how tokens get stolen. The steps above only *read* a header, and nothing is pasted into the browser. Never post your token in a screenshot, chat or issue.

## 3. Run it

| System | How |
| --- | --- |
| Windows | double-click `run.bat` |
| macOS / Linux | `./run.sh` |
| Anywhere | `python discord_sniper.py` |

On start it prints one line about your token:

```
token loaded from token.txt: 68 characters, 2 dots (looks right)
```

If it says `looks WRONG`, you copied the wrong value or only part of it. Copy it again. A user token is a single string of about 70 characters with exactly 2 dots.

## 4. Using the menu

Type the number of what you want to check. You can pick several at once, separated by commas, like `1,4,6`. Press **Ctrl+C** at any time to stop and return to the menu.

| Pick | What it tries | Example |
| --- | --- | --- |
| one aesthetic words | single words | `lunar`, `velvet` |
| two aesthetic words | two words joined | `lunarvelvet` |
| word + tag | a word with a prefix or suffix | `itsluna`, `lunacore`, `luna.xo` |
| one word + swap | a letter swapped for a look-alike digit | `m1rage`, `l4vender` |
| two words + swap | two words with a swap | `noprom1ses` |
| random 2 to 6 letters | random letters | `abcd` |
| random 2 to 6 letters+digits | random letters and digits | `a0bc1` |
| everything | all of the above | |

**Tools** (type the letter):

| Key | What it does |
| --- | --- |
| `v` | verify your saved hits are still free |
| `c` | recheck old taken names (names can free up later) |
| `h` | show your hits, best score first |
| `e` | export hits to `discord_hits.csv` |
| `t` | change the word theme |
| `s` | change the colour skin |
| `w` | send a test webhook alert |
| `i` | hit stats: which name types find free names |
| `l` | check every name in a wordlist file |
| `p` | wordlist helper: clean up, filter or split big lists |

**What gives the best results:** very short names and plain dictionary words are almost always taken. Two-word, tagged and swap names (menu options 2 to 5) find free names far more often than random 2 to 4 character names do.

## 5. Reading the screen

```
  02:14:09  - lunarvelvet        taken
  02:14:12  ★ noprom1ses         FREE  (swap-combo)
  ▸ searched 142   hits 1   · ~18/min · 3.0s · 0:07:51   last: noprom1ses
```

- `-` is a name that's taken.
- `★ ... FREE` is a name that's free. It beeps (`--quiet` turns that off) and is saved to `discord_hits.txt`.
- The bottom line is the live status: names checked, hits, speed, current delay, elapsed time and the last hit.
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

Tips:
- Run in sessions of about an hour instead of non-stop for days.
- Stop right away on a 403, a captcha or a verification prompt.
- Don't use the same account you'd hate to lose, and don't run several accounts from one connection.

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
```

All pacing options:

```
--delay 3         starting pause between checks, in seconds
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
| `rate limited, waiting ...` | Normal. It waits and resumes. If it happens constantly, raise `--delay`. |
| `lots of errors in a row` | Probably a network problem or a Discord outage. It pauses for a minute by itself. |
| `no token` | It couldn't find a token. Check `token.txt` is in the same folder and isn't named `token.txt.txt`. |
| Can't paste into the prompt | Use `token.txt` instead. |
| `python is not recognized` | Reinstall Python and tick **Add python.exe to PATH**. |
| Webhook test does nothing | Check the URL starts with `https://discord.com/api/webhooks/` and that the webhook wasn't deleted. |

## 13. Files

| File | What it is |
| --- | --- |
| `discord_sniper.py` | the tool |
| `art.txt` | start-screen text art |
| `run.bat` / `run.sh` | launchers for Windows / macOS and Linux |
| `token.txt` | your token (you create it, git-ignored) |
| `webhook.txt` | your webhook URL (you create it, git-ignored) |
| `discord_hits.txt` | free names found |
| `discord_checked.txt` | every name checked, with the time, so it never repeats one |
| `discord_hits.csv` | made by the export tool, with scores |
| `discord_stats.json` | running hit-rate stats per name type and theme |
| `wordlists/` | your wordlist `.txt` files, and the helper's output |

## Disclaimer

Not affiliated with, endorsed by or sponsored by Discord Inc. "Discord" is a trademark of its owner. Automating a user account violates Discord's Terms of Service, and accounts that do it can be limited or banned. Discord can change or restrict the endpoint this tool uses at any time. Use it at your own risk, keep the request rate low, and don't use it to impersonate anyone, harass people, or take names to sell.

## Help

dm **089wg** on Discord for help or questions.

## License

[MIT](LICENSE)
