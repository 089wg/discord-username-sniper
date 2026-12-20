# USER SNIPE (Discord)

A terminal tool that checks whether **Discord usernames** are free. It uses the same availability check the Discord client runs when you change your username, and tells you the moment a name comes back free.

- Pure Python, standard library only. Nothing to `pip install`.
- Menu-driven: pick what to snipe, press Ctrl+C to stop, and you're back at the menu.
- Themed word lists, extra name styles, and tools to verify your hits and recheck old names.
- Slow, polite pacing that backs off on rate limits and rests between bursts.
- Remembers every name it checked, so a restart carries on where it stopped.

## Read this first

Discord has no public username check, so this needs an **account token**, and automating a user account is **against Discord's Terms of Service**. The account can be flagged, locked or banned.

- Use a throwaway alt, never your main account.
- Never share your token. Anyone with it controls the account.
- The tool only reports free names. It never claims one; do that yourself in *Settings > My Account > Username*.

## Quick start

1. Install [Python 3.9+](https://www.python.org/downloads/) (on Windows, tick **Add python.exe to PATH**).
2. Give it your token, any one of:
   - set the `DISCORD_TOKEN` environment variable
   - put it alone in a file called `token.txt` next to the script
   - or just run it and paste it when asked (not saved). If pasting is blocked, use `token.txt`
3. Run it:

| System | How |
| --- | --- |
| Windows | double-click `run.bat` |
| macOS / Linux | `./run.sh` |
| Anywhere | `python discord_sniper.py` |

## The menu

Pick one or several types, separated by commas (`1,4,6`).

```
 1  one aesthetic words       lunar, velvet, mirage
 2  two aesthetic words       lunarvelvet
 3  word + tag                itsluna, lunacore, luna.xo
 4  one word + swap           m1rage, l4vender
 5  two words + swap          noprom1ses
 6  random 2 letters          ab
 7  random 2 letters+digits   a0
 8  random 3 letters          abc
 ...up to random 6 letters+digits
```

Tools: `v` verify your hits are still free, `c` recheck old taken names, `h` show hits, `e` export to `discord_hits.csv`, `t` change word theme (all, soft, dark, nature, cosmic).

## Command-line options

Passing `--mode` or `--patterns` skips the menu and runs once.

```
python discord_sniper.py --mode words
python discord_sniper.py --mode tags --theme dark
python discord_sniper.py --mode swap
python discord_sniper.py --mode random --patterns 3l 4l
python discord_sniper.py --mode verify
python discord_sniper.py --wordfile mine.txt
python discord_sniper.py --hits-only --quiet
```

## Pacing

Defaults are deliberately slow to protect your account.

```
--delay 3         starting pause between checks, in seconds
--min-delay 2     fastest allowed pause (never below 1)
--burst 0         checks before an automatic rest (0 = it learns the number)
--rest 2          minutes to rest between bursts
--fixed           no automatic speed changes
```

A 401 or 403 stops the run immediately (bad token, or the account was flagged) instead of retrying.

## Webhook alerts

Get pinged when a name is free. In Discord: Channel settings > Integrations > Webhooks > New Webhook > Copy Webhook URL. Then put the URL alone in `webhook.txt` next to the script (or set `DISCORD_WEBHOOK`, or pass `--webhook URL`). Press **w** in the menu to send a test. Treat the URL like a password, anyone with it can post to that channel.

## Word themes

`all` mixes everything. Themes: `soft`, `dark`, `nature`, `cosmic`, `myth`, `gaming`, `music`, `ocean`, `luxe`, `tech`, `animals`, `sweet`, `anime`, plus `slang` (rizz, sigma, brainrot, cope...) and `looks` (looksmaxxing and edgy-internet terms like mewing, mogger, dox, blackpill, larp). Press **t** in the menu, or `--theme looks`. Add your own with `--wordfile`, and cap word length with `--max-word 8`.

## Skins

Four colour skins: `blurple` (default), `ember`, `matrix`, `ice`. Press **s** in the menu to cycle them, or start with `--skin ember` (or set `SNIPE_SKIN`). The start-screen art is whatever is in `art.txt`, so swap in your own.

## Discord username rules

2-32 characters: lowercase letters, digits, underscore and period, with no two periods in a row. Very short names and plain words are almost always taken; two-word and swap names have much better odds.

## Files

| File | What it is |
| --- | --- |
| `discord_sniper.py` | the tool |
| `art.txt` | start-screen text art |
| `run.bat` / `run.sh` | launchers |
| `token.txt` | optional, your token (git-ignored) |
| `discord_hits.txt` | free names found |
| `discord_checked.txt` | every name checked, with the time |

## Disclaimer

Not affiliated with or endorsed by Discord. Discord can change or restrict this endpoint at any time. Use at your own risk, and don't use it to impersonate anyone or harass people.

## License

[MIT](LICENSE)
