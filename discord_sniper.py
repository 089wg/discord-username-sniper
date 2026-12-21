"""USER SNIPE, discord username sniper.

Checks whether Discord usernames are free using the same availability check
the Discord client uses when you change your username.

IMPORTANT: Discord has no public check. It needs a *user account token*, and
automating a user account is against Discord's Terms of Service. The account
can be flagged, locked or banned. Use a throwaway alt, never your main, and
keep the pace slow (the defaults are deliberately slow).

Tokens (one or many): put one token per line in tokens.txt (or token.txt) next to
this script, or set DISCORD_TOKEN (comma separated), or pass --tokens FILE, or paste
one when asked (not saved). Never share them with anyone.

Many accounts: every token runs as its own worker with its own pace, rate-limit
timer and rest cycle, all pulling names from one shared queue. A rate-limited or
rejected account never stops the others, and its name goes back to the queue.
    --tokens FILE     extra token file (one token per line, # for comments)

Proxies: put HTTP proxies in proxies.txt (one per line) or pass --proxies FILE.
Accepted lines: host:port, user:pass@host:port, host:port:user:pass, http://user:pass@host:port
(SOCKS needs extra libraries and is not supported). Dead proxies are tested at
start and dropped. It never falls back to your own IP when proxies are in use.
    --proxies FILE    proxy list (default: proxies.txt if it exists)
    --proxy-mode M    sticky (default): each account keeps one proxy, switches only if it fails
                      rotate: every request goes through the next proxy
    --no-proxy        ignore proxies.txt and connect directly
    --no-proxy-test   skip the start-up proxy test

Run it with no options and you get a menu. Pick what to snipe, and press
Ctrl+C any time to stop and come back to the menu.

    python discord_sniper.py                       menu
    python discord_sniper.py --mode words          skip the menu, run once
    python discord_sniper.py --mode tags --theme dark
    python discord_sniper.py --mode swap           both swap types
    python discord_sniper.py --mode random --patterns 3l 4l
    python discord_sniper.py --mode verify         check your saved hits are still free
    python discord_sniper.py --mode recheck        recheck old taken names
    python discord_sniper.py --wordfile mine.txt   add your own words (one per line)

Discord usernames: 2-32 characters, lowercase letters, digits, underscore and
period, no two periods in a row.

Pacing: slow on purpose. It speeds up a little while Discord keeps answering,
slows down on "too many requests", waits as long as Discord asks, and learns
how many checks it can do before resting.
    --delay 3         starting pause between checks, in seconds (per account)
    --min-delay 2     fastest it's allowed to go (never below 1)
    --burst 0         checks before an automatic rest (0 = it learns it)
    --rest 2          minutes to rest between bursts
    --fixed           no auto speed changes, always use --delay
    --quiet           no beep when a name is found
    --skin ember      colours: blurple (default), ember, matrix, ice (or press s in the menu)

It only tells you a name is free. It does not claim it; do that yourself in
Settings > My Account > Username.

Wordlists: put .txt files (lines, spaces or commas) in the wordlists/ folder.
    python discord_sniper.py --list wordlists/words.txt
    python discord_sniper.py --list words.txt --list-min 4 --list-max 6 --list-order az
    python discord_sniper.py --helper         clean up / filter / split a big list by length
In the menu: l checks a wordlist file, p opens the wordlist helper.

Verify on find: a name that looks free is checked once more before you're alerted, so
one-off flukes don't ping you. Turn it off with --no-verify.

Scores and stats: every hit gets a 0-100 score (short, readable, real-word names rank high)
and a tier: top, great, good, meh. The hit list, export and end-of-run summary are best-first.
Each run also adds to discord_stats.json; press i in the menu to see which name types and themes
actually find free names (free per 1,000 checks), so you can spend checks where they pay off.

Hit alerts: put a Discord webhook URL (Channel settings > Integrations > Webhooks)
in webhook.txt next to this script, or set DISCORD_WEBHOOK, or pass --webhook.
Every free name is posted to that channel. Press w in the menu to send a test.

Files next to this script:
    discord_hits.txt      free names
    discord_hits.csv      made by the export tool
    discord_checked.txt   every name checked (with the time), so restarts never recheck one

Needs Python 3.9+ and nothing else.
"""

from __future__ import annotations

import argparse
import collections
import concurrent.futures
import contextlib
import csv
import getpass
import http.client
import io
import json
import os
import random
import re
import secrets
import shutil
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
HITS = HERE / "discord_hits.txt"
HITS_CSV = HERE / "discord_hits.csv"
CHECKED = HERE / "discord_checked.txt"
ART = HERE / "art.txt"

URL = "https://discord.com/api/v9/users/@me/pomelo-attempt"
TOKEN_FILE = HERE / "token.txt"
TOKENS_FILE = HERE / "tokens.txt"
PROXY_FILE = HERE / "proxies.txt"
PROXY_TEST_URL = "https://discord.com/api/v9/gateway"  # unauthenticated, used only to test proxies
PROXY_COOLDOWN = 20.0   # first rest after a proxy failure, doubles each consecutive failure (max 15 min)
FREE_PROXY_SOURCES = [   # public lists of plain ip:port HTTP proxies, used by --auto-proxy
    "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt",
    "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/http.txt",
    "https://raw.githubusercontent.com/proxifly/free-proxy-list/main/proxies/protocols/http/data.txt",
]
FREE_PROXY_REFETCH = 300  # seconds before the lists are downloaded again when every proxy in them was already tried
PROXY_MAX_FAILS_AUTO = 2  # free proxies are flaky: drop them after this many failures in a row
PROXY_MAX_FAILS = 5     # this many failures in a row and the proxy is dropped for the rest of the session
DIRECT = urllib.request.build_opener()  # no explicit proxy (still honours HTTPS_PROXY from the environment)
WEBHOOK_FILE = HERE / "webhook.txt"
HOOK = {"url": "", "warned": False}
HOOK_RE = re.compile(r"^https://(?:(?:canary|ptb)\.)?discord(?:app)?\.com/api/(?:v\d+/)?webhooks/\d+/[\w-]+$")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) Gecko/20100101 Firefox/128.0"
CONTACT = "dm 089wg on dc for help/question"

LETTERS = "abcdefghijklmnopqrstuvwxyz"
ALNUM = LETTERS + "0123456789"

# Discord rules: 2-32 chars, lowercase letters, digits, underscore and period,
# no two periods in a row.
VALID = re.compile(r"^[a-z0-9_.]{2,32}$")

AESTHETIC = """
abyss amber angel arcane ash aura aurora azure bliss bloom blush bonsai breeze cadence calm cascade
celeste chime cinder citrine cloud clover cobalt comet coral cosmic crescent crimson crystal dahlia
dawn daydream delight dew dove dream drift dusk dust echo eclipse eden elixir ember enigma ethereal
euphoria fable fairy fantasy fawn feather fern fable flora flare fleur flicker flora fog frost gale
garnet gem ghost glacier glimmer glint gloam glow golden grace halo harbor haven haze hazel heaven
hollow honey hush indigo iris isle ivory ivy jade jasmine jewel juniper karma kismet lace lagoon
lantern lark lavender leaf lilac lily linen lotus lucid lumen luna lunar lush lyric magic marble
meadow melody mellow mercury mirage mist misty moon moonlit moss muse mystic myth nebula nectar
night nimbus noir nova nymph oasis ocean olive onyx opal orbit orchid pastel pearl petal phantom
phoenix pixie plume pluto poise prism pulse quartz quiet rain raven reverie ripple rose ruby rue
sable saffron sage satin scarlet seraph serene shade shadow shimmer silk silver sketch sky slumber
smoke snow solace solstice sonnet soul spark spell spirit spring star stardust stellar still storm
stream sugar summer sunbeam sunlit sunset swan sweet tea teal tempest thorn thunder tide tidal
twilight umbra unity valley vapor veil velvet venus vesper vibe violet vivid void waltz wander
whisper wild willow wind winter wisp wish wonder xenon yarn zen zenith zephyr zinc
""".split()

DARK = """
ashen alchemy bane belladonna blight bloodmoon bone burial cadaver cathedral chalice cemetery chaos
coffin corvid crypt curse dagger decay demon dirge doom dread elegy eerie exile fallen fang fate
fiend gallows gargoyle gloom gothic grave grim grimoire haunt hex hymn inferno lament lethal
macabre mausoleum mourn necro nightfall noctis obsidian omen oracle pallor plague poison relic
requiem reaper rot ruin rune shroud sinister sorrow specter spine tomb torment vampire venom vex
vigil vow warlock wraith wither witch wolfsbane wrath zealot
""".split()

NATURE = """
acorn alder aspen bamboo bark basil bay birch blossom bluebell bramble brook bud bumble buttercup
canopy cedar cherry chestnut clementine cliff cove creek daisy dandelion dune elm fennel fig finch
fir fjord flax fleece foxglove garden glade grove harvest hawthorn heather hickory honeysuckle
hyacinth lake larch laurel lichen magnolia mallow maple marigold mint mulberry nettle oak orchard
pebble peony pine plum poppy pond prairie primrose reed river rosemary sequoia sorrel spruce
sprout stone sunflower thistle thyme tulip twig vine walnut wheat wildflower wisteria yarrow yew
zinnia
""".split()

COSMIC = """
aether andromeda apollo astral asteroid atlas axis bolide cassiopeia celestial centauri cosmos
corona crater cygnus delta draco equinox exosphere flux galaxy gamma gemini gravity helios horizon
hyperion jupiter kepler komet lumina lunaris lyra magnetar mars meteor milkyway nadir neptune
neutron nexus oberon orion parsec perihelion photon pulsar quasar quantum radiant rigel saturn
sirius solaris spectra sputnik supernova taurus titan triton universe vega vector vortex zodiac
""".split()

SLANG = """
rizz sigma gigachad chad based cringe npc skibidi gyatt ohio aura bussin slay ratio nocap sus yeet bruh
lowkey highkey deadass smh fomo goat clutch sweaty tryhard noob pog poggers kek lmao rofl yolo flex drip
simp stan boomer zoomer doomer bloomer grind clout hype salty toxic lurker troll meme viral stonks hodl
ping rekt pwned owned nerf buff meta smurf carry feed camp spawn loot ragequit headshot glitch cursed
feral unhinged delulu yap yapper cooked glaze peak tilt cope seethe mald copium hopium copypasta banger
periodt degen wagmi ngmi touchgrass goblin gremlin goober blud fam dawg homie sheesh vibes menace
brainrot doomscroll lore canon mood ate era villain heroic npcs fanum aura farming looped sigmas
""".split()

LOOKS = """
mewing mewer looksmax looksmaxxing mogger mogged mogging jawline jawmax canthal hunter hunteye facial
glowup glowedup ascend ascended ascension softmax hardmax maxxing maxxed chadlite chadfish gigachad
sigma alpha beta omega stacy becky tyrone chin cheekbone cheekbones symmetry symmetrical frame framemax
heightmax skinmax hairmax fitmax gymmax gymcel aura auramaxxing blackpill redpill whitepill bluepill
greenpill dox doxx doxxed doomer normie ragebait flamewar shadowban banhammer copium hopium larp larper
nihilist anarchy exploit haxor hacker leet skid skiddie phreak cipher daemon kernel sudo segfault
overflow nullptr deepweb darkweb clearnet onion proxy glitchcore weirdcore doompost cancelled exiled
outcast loner recluse hermit rogue renegade outlaw bandit syndicate cartel mafia warlord tyrant
antihero sinner heretic infidel apostate defector rebel anon anonymous faceless nameless ghosted
burner throwaway sockpuppet
""".split()

MYTH = """
aegis titan oracle valkyrie griffin hydra kraken siren sphinx minotaur centaur cyclops pegasus
chimera banshee wyvern dragon drake dwarf golem goblin ogre lich sorcerer wizard druid paladin
ranger knight templar crusader avalon camelot asgard valhalla olympus atlantis elysium tartarus
hades zeus athena artemis ares hermes thor odin loki freya fenrir ragnarok yggdrasil excalibur
talisman amulet grimoire sorcery enchant relic artifact legend saga epic hero heroine quest oath vow
herald sentinel guardian warden shaman seer prophet nymph dryad satyr faun harpy gorgon medusa
selkie kelpie pixie sprite elf elven fae faerie unicorn leviathan behemoth basilisk manticore
""".split()

GAMING = """
arcade pixel joystick gamer boss quest raid guild dungeon sandbox console speedrun checkpoint
respawn cooldown headset keyboard controller level combo critical mana stamina inventory sidequest
gamertag streamer esports hitbox lobby ranked bracket champion veteran rookie sniper striker
tactician commander captain squad clan party healer tank support assassin berserker gladiator
duelist mercenary bounty trophy medal badge streak multiplier bonus powerup loadout cosmetic emote
avatar profile ladder season rank elite prime mythic epic rare common ultimate overdrive turbo nitro
drift racer pilot gunner
""".split()

MUSIC = """
melody rhythm harmony chorus bassline beat tempo treble vinyl cassette mixtape remix synth guitar
piano violin cello flute drum drummer vocal ballad anthem opera jazz blues groove riff crescendo
staccato encore festival headliner studio session acoustic electric lullaby serenade sonata symphony
concerto overture prelude interlude refrain verse lyric lyricist songbird harp lute banjo ukulele
trumpet saxophone clarinet trombone bassoon marimba piccolo tambourine cymbal maracas accordion
bagpipe
""".split()

OCEAN = """
reef wave surf anchor harbor lagoon kelp dolphin seahorse mariner voyage sailor captain compass
lighthouse shipwreck driftwood seashell current trench mermaid tidepool undertow whirlpool maelstrom
breaker swell shoreline seabed seaweed starfish jellyfish octopus squid whale porpoise narwhal
walrus seal penguin pelican seagull albatross barnacle clam oyster mussel scallop lobster crab
shrimp krill plankton island atoll peninsula cove bay gulf strait inlet harbour
""".split()

LUXE = """
couture runway designer tailor cashmere diamond emerald sapphire platinum gilded opulent lavish
regal royal crown tiara vogue chic glamour elegance prestige luxe heirloom velour brocade damask
chiffon taffeta organza tweed denim leather suede mink ermine topaz amethyst peridot gold silver
bronze copper chrome ebony mahogany monogram signature bespoke exquisite sublime majestic imperial
noble duchess baroness countess princess empress sovereign monarch regent dynasty empire
""".split()

TECH = """
binary vector matrix neon circuit cyber digital hologram android droid robot mecha nanobot firmware
network server terminal protocol encrypt algorithm bandwidth mainframe overclock payload hardware
software byte megabyte gigabyte terabyte silicon transistor processor compiler debugger database
router modem fiber laser plasma reactor turbine dynamo voltage circuitry satellite antenna radar
sonar beacon signal static feedback latency uplink download upload cache script syntax function
variable constant loop pointer stack queue thread socket buffer bitrate megapixel
""".split()

ANIMALS = """
wolf fox falcon panther lynx cobra viper tiger lion jaguar leopard cheetah stag elk bison otter
badger hawk eagle owl sparrow crow heron crane koi orca shark manta gecko lizard iguana chameleon
salamander dragonfly butterfly moth beetle firefly cricket mantis spider scorpion hornet wasp bee
ladybug swallow finch robin wren vulture condor osprey kestrel harrier mustang stallion bronco pony
zebra giraffe rhino hippo panda koala sloth lemur ocelot puma cougar bobcat coyote jackal hyena
mongoose meerkat ferret weasel marten stoat beaver hare rabbit hedgehog porcupine armadillo raccoon
""".split()

SWEET = """
cocoa caramel vanilla cinnamon nutmeg ginger peach mango berry cherry lemon lime melon mochi boba
latte mocha matcha espresso biscuit cookie pastry brownie cupcake donut waffle pancake honeycomb
sherbet sorbet gelato custard pudding truffle praline fudge toffee nougat marzipan macaron eclair
crepe strudel scone muffin crumble cobbler tart pie jam jelly syrup molasses almond hazelnut
pistachio pecan cashew peanut coconut pineapple papaya guava lychee apricot nectarine pear apple
grape raisin currant blueberry strawberry raspberry blackberry cranberry
""".split()

ANIME = """
sakura kitsune ronin ninja samurai katana shogun yokai oni tengu kami hikari tsuki yume kaze sora
hana neko kawaii senpai sensei otaku manga anime ramen sushi torii matsuri hanami ukiyo shinobi
kunoichi geisha miko bushido akuma yurei kappa tanuki kirin hoshi yuki ame kumo umi kawa yama mori
hayate arashi raijin fujin tsunami taiko koto shamisen origami ikebana wabi kintsugi ikigai komorebi
tsundere yandere waifu chibi shonen shojo isekai kaiju nakama
""".split()

AESTHETIC += """
adore alluring angelic aquarelle bashful beloved blossoming bluebird cherish cosmos cuddle cupid
darling dazzle dearest delicate demure dreamer dreamy enchanted evergreen fluffy gentle glisten
glittering gossamer graceful harmony heartfelt hushed idyllic illusion infinity innocence joyful
kindred lullaby luminous luscious moonbeam moonstone nostalgia pearly petite placid precious radiant
reverent rosy silken sleepy snowfall softly sparkle starlight sweetheart tender tranquil velvety
whimsical wistful yearning
""".split()

SLANG += """
ghost ghosted snatched slaps shook extra basic savage bougie boujee iconic legend queen king icon
tea spill receipts pressed triggered woke ratioed sweat ace diff gapped washed boosted carried
hardstuck tilted inting griefer camper hacker rizzler glazer opps drip lit fire vibin mood ick
""".split()

LOOKS += """
maxilla mandible zygomatic philtrum buccal bulking cutting shredded ripped jacked swole gains
lifting deadlift creatine protein retinol sunscreen skincare serum aesthetic aesthetics physique
chiseled sculpted angular hollow tanned fresh clean sharp crisp groomed
""".split()

THEMES = {
    "soft": AESTHETIC, "dark": DARK, "nature": NATURE, "cosmic": COSMIC, "slang": SLANG, "looks": LOOKS,
    "myth": MYTH, "gaming": GAMING, "music": MUSIC, "ocean": OCEAN, "luxe": LUXE, "tech": TECH,
    "animals": ANIMALS, "sweet": SWEET, "anime": ANIME,
}
THEME_ORDER = ("all",) + tuple(THEMES)

PREFIXES = "its the xo not real just only hey mx".split()
SUFFIXES = "core xo era wav ish zone club hq world diary archive files".split()


def build_words(theme: str, extra: list[str], max_word: int = 0) -> list[str]:
    """The word pool for a theme ("all" mixes every theme), plus any words from --wordfile."""
    pool = [w for ws in THEMES.values() for w in ws] if theme == "all" else list(THEMES[theme])
    pool += extra
    return [w for w in dict.fromkeys(x.lower() for x in pool) if w.isalpha() and len(w) >= 3 and (not max_word or len(w) <= max_word)]


# ---------------------------------------------------------------- terminal

os.system("")  # makes the Windows console understand colour codes
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except Exception:
        pass

COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
RST = "\033[0m" if COLOR else ""
BOLD = "\033[1m" if COLOR else ""
DIM = "\033[2m" if COLOR else ""


def fg(n: int) -> str:
    """256-colour foreground."""
    return f"\033[38;5;{n}m" if COLOR else ""


GREEN, YELLOW, RED, GREY = fg(84), fg(221), fg(203), fg(245)

# colour skins: accent (titles, numbers), main (rules, status), sub (prompt, scope), banner gradient
SKINS = {
    "blurple": dict(accent=105, main=63, sub=117, grad=[27, 33, 63, 69, 105]),
    "ember": dict(accent=209, main=166, sub=222, grad=[88, 124, 160, 196, 208]),
    "matrix": dict(accent=120, main=34, sub=84, grad=[22, 28, 34, 40, 46]),
    "ice": dict(accent=159, main=111, sub=195, grad=[24, 31, 38, 45, 51]),
}
SKIN_ORDER = tuple(SKINS)
SKIN = {"name": "blurple"}
PINK = PURPLE = CYAN = ""
GRADIENT = SKINS["blurple"]["grad"]


def apply_skin(name: str) -> None:
    """Switches the colour skin (takes effect on the next screen draw)."""
    global PINK, PURPLE, CYAN, GRADIENT
    sk = SKINS.get(name) or SKINS["blurple"]
    SKIN["name"] = name if name in SKINS else "blurple"
    PINK, PURPLE, CYAN, GRADIENT = fg(sk["accent"]), fg(sk["main"]), fg(sk["sub"]), sk["grad"]


def _early_skin() -> str:
    """Reads --skin from the command line before argparse runs, so colours are set at start."""
    for i, a in enumerate(sys.argv):
        if a == "--skin" and i + 1 < len(sys.argv):
            return sys.argv[i + 1]
        if a.startswith("--skin="):
            return a.split("=", 1)[1]
    return os.environ.get("SNIPE_SKIN", "blurple")


apply_skin(_early_skin())

FONT = {
    "U": ["█   █", "█   █", "█   █", "█   █", " ███ "],
    "S": [" ████", "█    ", " ███ ", "    █", "████ "],
    "E": ["█████", "█    ", "████ ", "█    ", "█████"],
    "R": ["████ ", "█   █", "████ ", "█  █ ", "█   █"],
    "N": ["█   █", "██  █", "█ █ █", "█  ██", "█   █"],
    "I": ["█████", "  █  ", "  █  ", "  █  ", "█████"],
    "P": ["████ ", "█   █", "████ ", "█    ", "█    "],
    " ": ["   ", "   ", "   ", "   ", "   "],
}

SCOPE = [
    "  ┌─┼─┐  ",
    " ┌┘ │ └┐ ",
    " ─┼─◎─┼─ ",
    " └┐ │ ┌┘ ",
    "  └─┼─┘  ",
]


def block_text(text: str) -> list[str]:
    rows = [""] * 5
    for ch in text:
        glyph = FONT[ch]
        for i in range(5):
            rows[i] += glyph[i] + " "
    return [r.rstrip() for r in rows]


def clear() -> None:
    if COLOR:
        sys.stdout.write("\033[2J\033[H")
        sys.stdout.flush()


BANNER_LINES = 15  # rows the banner takes, for fitting the art above it


def load_art() -> list[str] | None:
    """The text art from art.txt, or None if it's missing or won't fit the window."""
    if not ART.exists():
        return None
    art = ART.read_text(encoding="utf-8", errors="replace").rstrip().splitlines()
    size = shutil.get_terminal_size((80, 24))
    if not art or len(art) + BANNER_LINES + 3 > size.lines or max(len(a) for a in art) > size.columns - 4:
        return None
    return art


def show_banner(art: list[str] | None = None) -> None:
    width = shutil.get_terminal_size((80, 24)).columns
    letters = block_text("USER SNIPE")
    wide = max(len(r) for r in letters)
    with_scope = width >= wide + len(SCOPE[0]) + 8

    print()
    if art:
        for i, line in enumerate(art):
            print("  " + fg(GRADIENT[min(4, i * 5 // len(art))]) + line + RST)
        print()

    rule = "  " + PURPLE + "·" + "─" * (min(width - 6, wide + (len(SCOPE[0]) + 3 if with_scope else 0))) + "·" + RST
    print(rule)
    print()
    for i, row in enumerate(letters):
        scope = (CYAN + SCOPE[i] + RST + "   ") if with_scope else ""
        print("  " + scope + BOLD + fg(GRADIENT[i]) + row + RST)
    print()
    print("  " + PINK + "◆ " + RST + GREY + "discord username sniper" + RST + PINK + " ◆" + RST)
    print("  " + CYAN + CONTACT + RST)
    print()
    print(rule)


# ---------------------------------------------------------------- checking


def is_valid_shape(name: str) -> bool:
    return bool(VALID.match(name)) and ".." not in name


def _json_or_none(body: str):
    try:
        return json.loads(body)
    except (json.JSONDecodeError, ValueError):
        return None


def check(name: str, token: str, opener=DIRECT, timeout: float = 20) -> tuple[str, str]:
    """Returns (status, detail).

    Statuses: free, taken, invalid, limited (account rate limit, detail = seconds), auth (token
    unusable), gateway (non-JSON 429/403 from Cloudflare or a proxy: an IP problem, detail =
    "code|retry-after"), proxy_auth (proxy refused its login), net (could not connect), error.
    """
    req = urllib.request.Request(
        URL,
        data=json.dumps({"username": name}).encode(),
        method="POST",
        headers={
            "User-Agent": UA,
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Authorization": token,
        },
    )
    try:
        with opener.open(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        parsed = _json_or_none(body)
        is_json = isinstance(parsed, dict)
        if e.code == 407:
            return "proxy_auth", "proxy login rejected (407)"
        if e.code == 429:
            if is_json and "retry_after" in parsed:
                return "limited", str(parsed["retry_after"])
            return "gateway", f"429|{e.headers.get('Retry-After') or ''}"
        if e.code == 401 and is_json:
            return "auth", "token rejected (401), check your token"
        if e.code == 403:
            if is_json:
                return "auth", "account blocked or flagged (403)"
            return "gateway", f"403|{e.headers.get('Retry-After') or ''}"
        if e.code == 400:
            return "invalid", "not allowed"
        return "error", f"http {e.code}"
    except UnicodeEncodeError:
        return "auth", "token has odd characters, re-copy it"
    except urllib.error.URLError as e:
        if "407" in str(e.reason):
            return "proxy_auth", "proxy login rejected (407)"
        return "net", str(e.reason)[:60]
    except (TimeoutError, OSError, http.client.HTTPException) as e:
        return "net", (type(e).__name__)
    except json.JSONDecodeError:
        return "error", "bad answer"

    if not isinstance(data, dict):
        return "error", "bad answer"
    return ("taken" if data.get("taken") else "free"), ""


# ---------------------------------------------------------------- accounts and proxies


class Account:
    """One token and everything that is specific to it: pace, rate-limit timer, rest cycle."""

    def __init__(self, idx: int, token: str, args, start_offset: float = 0.0):
        self.idx = idx
        self.token = token
        self.label = f"#{idx}(…{token[-4:]})"
        self.delay = args.delay
        self.learned = 0.0       # pace that got this account rate limited; stay a bit slower than it
        self.burst = args.burst  # checks before a rest (0 = learns it after the first rate limit)
        self.since_rest = 0
        self.bad_run = 0
        self.backoff = 30
        self.sleep_until = 0.0
        self.start_offset = start_offset
        self.dead = False
        self.proxy: "Proxy | None" = None


class Proxy:
    def __init__(self, url: str):
        self.url = url
        self.label = url.rsplit("@", 1)[-1].split("://", 1)[-1]  # host:port, never the login
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": url, "https": url}))
        self.fails = 0
        self.cooldown_until = 0.0
        self.dead = False
        self.users = 0


class ProxyPool:
    """Hands out healthy proxies. sticky: an account keeps its proxy until it fails. rotate: round robin."""

    def __init__(self, urls: list[str], mode: str):
        self.mode = mode
        self.items = [Proxy(u) for u in urls]
        self.lock = threading.Lock()
        self._rr = 0
        self.auto = False            # --auto-proxy: keep searching for free proxies
        self.target = 0              # usable proxies to keep available when auto
        self.max_fails = PROXY_MAX_FAILS
        self.seen = set(urls)        # every proxy ever tried this session, good or bad
        self.sources: list[str] = []
        self.cache: list[str] = []
        self.cache_time = 0.0

    def add(self, urls: list[str]) -> int:
        with self.lock:
            if self.auto:
                self.items = [p for p in self.items if not p.dead]
            new = [u for u in urls if u not in {p.url for p in self.items}]
            self.seen.update(new)
            self.items += [Proxy(u) for u in new]
            return len(new)

    @staticmethod
    def _usable(p: Proxy, now: float) -> bool:
        return not p.dead and p.cooldown_until <= now

    def reset_assignments(self) -> None:
        with self.lock:
            for p in self.items:
                p.users = 0

    def pick(self, acct: Account) -> "Proxy | None":
        now = time.time()
        with self.lock:
            if self.mode == "sticky":
                cur = acct.proxy
                if cur is not None and self._usable(cur, now):
                    return cur
                if cur is not None:
                    cur.users -= 1
                    acct.proxy = None
            cands = [p for p in self.items if self._usable(p, now)]
            if not cands:
                return None
            if self.mode == "sticky":
                p = min(cands, key=lambda x: (x.users, random.random()))
                p.users += 1
                acct.proxy = p
                return p
            self._rr += 1
            return cands[self._rr % len(cands)]

    def wait_time(self) -> "float | None":
        """Seconds until some proxy is usable again, or None if every proxy is dead for good."""
        with self.lock:
            live = [p for p in self.items if not p.dead]
            if not live:
                return None
            return max(0.0, min(p.cooldown_until for p in live) - time.time())

    def ok(self, p: Proxy) -> None:
        with self.lock:
            p.fails = 0

    def fail(self, p: Proxy, cooldown: float = 0.0) -> float:
        with self.lock:
            p.fails += 1
            if p.fails >= self.max_fails and not cooldown:
                p.dead = True
            secs = cooldown or min(PROXY_COOLDOWN * 2 ** (p.fails - 1), 900)
            p.cooldown_until = time.time() + secs
            return secs

    def kill(self, p: Proxy) -> None:
        with self.lock:
            p.dead = True

    def usable_count(self) -> int:
        now = time.time()
        with self.lock:
            return sum(1 for p in self.items if self._usable(p, now))


def parse_proxy(line: str) -> tuple["str | None", str]:
    """One proxy line -> (http://[user:pass@]host:port, "") or (None, reason)."""
    s = line.strip()
    scheme = "http"
    m = re.match(r"^([a-zA-Z][a-zA-Z0-9+.-]*)://(.*)$", s)
    if m:
        scheme, s = m.group(1).lower(), m.group(2)
    if scheme != "http":
        return None, f"'{scheme}' proxies aren't supported (HTTP proxies only, no extra libraries)"
    s = s.rstrip("/")
    user = pwd = ""
    if "@" in s:
        cred, _, hostport = s.rpartition("@")
        user, _, pwd = cred.partition(":")
    else:
        hostport = s
        parts = s.split(":")
        if len(parts) >= 4 and not s.startswith("["):  # host:port:user:pass
            hostport = parts[0] + ":" + parts[1]
            user, pwd = parts[2], ":".join(parts[3:])
    host, sep, port = hostport.rpartition(":")
    if not (sep and port.isdigit() and 1 <= int(port) <= 65535 and re.fullmatch(r"[A-Za-z0-9.-]+|\[[0-9A-Fa-f:]+\]", host)):
        return None, "expected host:port"
    auth = f"{urllib.parse.quote(urllib.parse.unquote(user), safe='')}:{urllib.parse.quote(urllib.parse.unquote(pwd), safe='')}@" if user else ""
    return f"http://{auth}{host}:{port}", ""


def load_proxies(path: Path) -> tuple[list[str], list[str]]:
    """(proxy urls, problem messages) from a proxy file. Blank lines and # comments are ignored."""
    urls: list[str] = []
    problems: list[str] = []
    for n, ln in enumerate(path.read_text(encoding="utf-8-sig", errors="replace").splitlines(), 1):
        if not ln.strip() or ln.strip().startswith("#"):
            continue
        url, why = parse_proxy(ln)
        if url:
            urls.append(url)
        else:
            problems.append(f"line {n}: {why}")
    return list(dict.fromkeys(urls)), problems


def test_proxies(urls: list[str], quiet: bool = False, timeout: float = 12, workers: int = 32) -> list[str]:
    """Tests each proxy against Discord's public gateway endpoint (no login sent). Returns the working ones.
    A proxy only passes if the answer is real JSON from Discord, not an error or ad page."""
    def one(url: str) -> tuple[str, bool, str]:
        t0 = time.time()
        try:
            req = urllib.request.Request(PROXY_TEST_URL, headers={"User-Agent": UA})
            with Proxy(url).opener.open(req, timeout=timeout) as r:
                body = r.read(4096).decode("utf-8", "replace")
                good = r.status == 200 and isinstance(_json_or_none(body), dict) and "url" in _json_or_none(body)
                return url, good, f"{(time.time() - t0) * 1000:.0f} ms" if good else "not a Discord answer"
        except urllib.error.HTTPError as e:
            return url, False, f"http {e.code}"
        except Exception as e:
            return url, False, str(getattr(e, "reason", e))[:50] or type(e).__name__

    good: list[str] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(workers, max(1, len(urls)))) as ex:
        for url, ok, info in ex.map(one, urls):
            if ok:
                good.append(url)
            if quiet:
                continue
            label = Proxy(url).label
            if ok:
                print(f"   {GREEN}ok{RST}   {label:<28}{GREY}{info}{RST}")
            else:
                print(f"   {RED}dead{RST} {label:<28}{GREY}{info}{RST}")
    return good


def fetch_free_proxies(sources: list[str], say) -> list[str]:
    """ip:port lines from public proxy lists, as proxy urls."""
    out: list[str] = []
    for src in sources:
        host = urllib.parse.urlsplit(src).netloc
        try:
            req = urllib.request.Request(src, headers={"User-Agent": UA})
            with DIRECT.open(req, timeout=25) as r:
                text = r.read(8_000_000).decode("utf-8", "replace")
        except Exception as e:
            say(f"could not fetch proxy list from {host} ({type(e).__name__})")
            continue
        for ln in text.splitlines():
            tok = ln.strip().split()[:1]
            if tok:
                url, _ = parse_proxy(tok[0])
                if url and "@" not in url:
                    out.append(url)
    return list(dict.fromkeys(out))


def refill_proxies(pool: "ProxyPool", say, want: int = 0, budget: float = 120.0, cancel=None) -> int:
    """Tests fresh candidates from the free lists until `want` new working proxies are found (default: enough to
    reach pool.target), the lists run dry, or the time budget is spent. Returns how many were added."""
    want = want or max(1, pool.target - pool.usable_count())
    deadline = time.time() + budget
    added = 0
    while added < want and time.time() < deadline and not (cancel and cancel.is_set()):
        with pool.lock:
            cands = [u for u in pool.cache if u not in pool.seen]
        if not cands:
            if time.time() - pool.cache_time < FREE_PROXY_REFETCH:
                break  # the lists were fetched just now and every proxy in them was already tried
            say("fetching free proxy lists...")
            pool.cache = fetch_free_proxies(pool.sources, say)
            pool.cache_time = time.time()
            with pool.lock:
                cands = [u for u in pool.cache if u not in pool.seen]
            if not cands:
                break
        random.shuffle(cands)
        batch = cands[:150]
        with pool.lock:
            pool.seen.update(batch)
        good = test_proxies(batch, quiet=True, timeout=8, workers=48)
        if good:
            added += pool.add(good)
    if added:
        say(f"found {added} working free prox{'y' if added == 1 else 'ies'} ({pool.usable_count()} usable)")
    elif not (cancel and cancel.is_set()):
        say(f"no new working free proxies found right now ({pool.usable_count()} usable), will retry")
    return added


def read_history() -> dict[str, tuple[str, str | None]]:
    """name -> (last status, last time checked or None), from checked.txt."""
    out: dict[str, tuple[str, str | None]] = {}
    try:
        text = CHECKED.read_text(encoding="utf-8")
    except FileNotFoundError:
        return out
    for ln in text.splitlines():
        parts = [x.strip() for x in ln.split("\t")]
        if parts[0]:
            out[parts[0].lower()] = (parts[1] if len(parts) > 1 else "", parts[2] if len(parts) > 2 else None)
    return out


def read_hits() -> list[tuple[str, str, str]]:
    """(name, kind, time) for every hit in hits.txt, oldest first."""
    try:
        text = HITS.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    rows = []
    for ln in text.splitlines():
        parts = [x.strip() for x in ln.split("\t")]
        if parts[0]:
            rows.append((parts[0].lower(), parts[1] if len(parts) > 1 else "", parts[2] if len(parts) > 2 else ""))
    return rows


def old_taken(days: float) -> list[str]:
    """Names last seen as taken at least `days` ago (names with no saved time count as old)."""
    cutoff = datetime.now() - timedelta(days=days)
    out = []
    for name, (status, stamp) in read_history().items():
        if status != "taken":
            continue
        try:
            when = datetime.fromisoformat(stamp) if stamp else None
        except ValueError:
            when = None
        if when is None or when <= cutoff:
            out.append(name)
    random.shuffle(out)
    return out


def export_hits() -> int:
    rows = read_hits()
    with HITS_CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["name", "kind", "time", "score"])
        for name, kind, when in sorted(rows, key=lambda r: -score_name(r[0])):
            w.writerow([name, kind, when, score_name(name)])
    return len(rows)


def read_names(path: Path) -> set[str]:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return set()
    return {ln.split("\t")[0].strip().lower() for ln in text.splitlines() if ln.strip()}


# ---------------------------------------------------------------- name makers
# Each maker returns a function that gives the next untried name, or None
# when it has run out.


def make_words(words: list[str], done: set[str]):
    pool = [w for w in dict.fromkeys(words) if is_valid_shape(w) and w not in done]
    random.shuffle(pool)
    it = iter(pool)

    def nxt():
        for w in it:
            done.add(w)
            return w
        return None
    return nxt


def make_combos(words: list[str], done: set[str], max_len: int):
    pool = [w for w in dict.fromkeys(words) if w.isalpha()]

    def nxt():
        for _ in range(500):
            a, b = random.sample(pool, 2)
            name = a + b
            if len(name) <= max_len and name not in done and is_valid_shape(name):
                done.add(name)
                return name
        return None
    return nxt


def make_tagged(words: list[str], done: set[str], max_len: int):
    """A word with a tag: itsluna, the_luna, lunacore, luna.xo"""
    pool = [w for w in dict.fromkeys(words) if w.isalpha()]

    def nxt():
        for _ in range(500):
            w = random.choice(pool)
            sep = random.choice(("", "_", "."))
            name = random.choice(PREFIXES) + sep + w if random.random() < 0.5 else w + sep + random.choice(SUFFIXES)
            if len(name) <= max_len and name not in done and is_valid_shape(name):
                done.add(name)
                return name
        return None
    return nxt


def make_list(names: list[str]):
    """Goes through a fixed list of names once, in order."""
    it = iter(names)

    def nxt():
        return next(it, None)
    return nxt


SWAPS = {"i": "1", "o": "0", "e": "3", "a": "4", "s": "5"}


def swap_letters(name: str) -> str | None:
    """Swaps one letter (sometimes two) for a look-alike digit: mirage -> m1rage."""
    spots = [i for i, ch in enumerate(name) if ch in SWAPS]
    if not spots:
        return None
    count = 1 if random.random() < 0.7 or len(spots) == 1 else 2
    out = list(name)
    for i in random.sample(spots, count):
        out[i] = SWAPS[out[i]]
    return "".join(out)


def make_swap_words(words: list[str], done: set[str]):
    pool = [w for w in dict.fromkeys(words) if w.isalpha()]

    def nxt():
        for _ in range(500):
            name = swap_letters(random.choice(pool))
            if name and name not in done and is_valid_shape(name):
                done.add(name)
                return name
        return None
    return nxt


def make_swap_combos(words: list[str], done: set[str], max_len: int):
    pool = [w for w in dict.fromkeys(words) if w.isalpha()]

    def nxt():
        for _ in range(500):
            a, b = random.sample(pool, 2)
            name = swap_letters(a + b)
            if name and len(name) <= max_len and name not in done and is_valid_shape(name):
                done.add(name)
                return name
        return None
    return nxt


def make_random(patterns: list[str], done: set[str]):
    def build(p: str) -> str:
        n = int(p[0])
        if p[1] == "l":
            return "".join(secrets.choice(LETTERS) for _ in range(n))
        while True:  # letters + digits, at least one digit
            name = "".join(secrets.choice(ALNUM) for _ in range(n))
            if any(c.isdigit() for c in name) and not name.isdigit():
                return name

    def nxt():
        for _ in range(300):
            name = build(random.choice(patterns))
            if name not in done and is_valid_shape(name):
                done.add(name)
                return name
        return None
    return nxt


# ---------------------------------------------------------------- menu

# ---------------------------------------------------------------- ranking and stats

STATS = HERE / "discord_stats.json"
_KNOWN: set[str] = set()
THEMED_KINDS = {"word", "combo", "tagged", "swap-word", "swap-combo"}


def known_words() -> set[str]:
    if not _KNOWN:
        _KNOWN.update(build_words("all", []))
    return _KNOWN


def score_name(name: str) -> int:
    """0-100: how nice a name is to own. Short, readable, real-word names score high."""
    known = known_words()
    n = len(name)
    s = 40 + {2: 34, 3: 30, 4: 26, 5: 20, 6: 14, 7: 9, 8: 5, 9: 2, 10: 0}.get(n, -(n - 10) * 3)
    s -= 7 * sum(c.isdigit() for c in name)
    s -= 8 * (name.count("_") + name.count("."))
    letters = "".join(c for c in name if c.isalpha())
    if name in known:
        s += 24
    elif any(name[:i] in known and name[i:] in known for i in range(3, n - 2)):
        s += 14  # two real words joined
    elif letters:
        vowels = sum(c in "aeiou" for c in letters) / len(letters)
        s += 6 if 0.25 <= vowels <= 0.6 else -6  # roughly pronounceable
    if re.search(r"(.)\1\1", name):
        s -= 6
    return max(0, min(100, s))


def tier(score: int) -> str:
    return "top" if score >= 85 else "great" if score >= 70 else "good" if score >= 55 else "meh"


def stat_keys(kind: str, name: str, theme: str) -> list[str]:
    """Which stat buckets a checked name counts toward."""
    if kind in THEMED_KINDS:
        return [kind, f"theme:{theme}"]
    if kind == "list":
        return ["list"]
    if kind in ("verify", "recheck"):
        return []
    return [f"random:{len(name)}{'c' if any(c.isdigit() for c in name) else 'l'}"]


def load_stats() -> dict:
    try:
        data = json.loads(STATS.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def merge_stats(run_stats: dict) -> None:
    """Adds one run's {bucket: [checked, free]} into discord_stats.json."""
    if not run_stats:
        return
    total = load_stats()
    for key, (c, f) in run_stats.items():
        cur = total.setdefault(key, [0, 0])
        cur[0] += c
        cur[1] += f
    try:
        STATS.write_text(json.dumps(total, indent=1, sort_keys=True), encoding="utf-8")
    except OSError:
        pass


def stats_table(stats: dict, title: str) -> None:
    rows = [(k, c, f) for k, (c, f) in stats.items() if c]
    if not rows:
        return
    rows.sort(key=lambda r: (-r[2] / r[1], -r[1]))
    print("  " + BOLD + PINK + title + RST + GREY + "   checked · free · free per 1,000" + RST)
    for k, c, f in rows:
        print(f"   {k.replace('theme:', 'theme  '):<22}{c:>8,}{GREEN}{f:>7}{RST}{GREY}{f / c * 1000:>10.1f}{RST}")


# ---------------------------------------------------------------- bulk wordlists

WORDLISTS = HERE / "wordlists"


def load_wordlist(path: Path) -> list[str]:
    """Every name-like token in a text file (lines, spaces or commas), lowercased, junk stripped, deduped."""
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return []
    out = []
    for tok in re.split(r"[\s,;]+", text):
        tok = re.sub(r"[^a-z0-9_.]", "", tok.lower())
        if tok:
            out.append(tok)
    return list(dict.fromkeys(out))


def list_wordlist_files() -> list[Path]:
    return sorted(WORDLISTS.glob("*.txt")) if WORDLISTS.is_dir() else []


def make_file_list(cfg: dict, done: set[str]):
    """Checks every new name in a wordlist file once. cfg: path, min, max, order (shuffle / az / file)."""
    names = [n for n in load_wordlist(Path(cfg["path"]))
             if is_valid_shape(n) and n not in done and cfg["min"] <= len(n) <= cfg["max"]]
    if cfg["order"] == "shuffle":
        random.shuffle(names)
    elif cfg["order"] == "az":
        names.sort()
    nxt = make_list(names)
    nxt.total = len(names)
    return nxt


def wl_clean(path: Path) -> Path:
    """Writes <name>.clean.txt: one name per line, lowercase, junk stripped, deduped. Input is untouched."""
    WORDLISTS.mkdir(exist_ok=True)
    out = WORDLISTS / f"{path.stem}.clean.txt"
    out.write_text("\n".join(load_wordlist(path)) + "\n", encoding="utf-8")
    return out


def wl_filter(path: Path, lo: int, hi: int) -> Path:
    """Writes <name>.<lo>-<hi>.txt with only names of that length range."""
    WORDLISTS.mkdir(exist_ok=True)
    out = WORDLISTS / f"{path.stem}.{lo}-{hi}.txt"
    out.write_text("\n".join(w for w in load_wordlist(path) if lo <= len(w) <= hi) + "\n", encoding="utf-8")
    return out


def wl_split(path: Path) -> list[Path]:
    """Writes <name>.4char.txt, <name>.5char.txt ... one file per name length."""
    WORDLISTS.mkdir(exist_ok=True)
    groups: dict[int, list[str]] = {}
    for w in load_wordlist(path):
        groups.setdefault(len(w), []).append(w)
    outs = []
    for n in sorted(groups):
        out = WORDLISTS / f"{path.stem}.{n}char.txt"
        out.write_text("\n".join(groups[n]) + "\n", encoding="utf-8")
        outs.append(out)
    return outs


def ask_int(label: str, default: int) -> int:
    raw = input(f"  {label} [{default}]: ").strip()
    return int(raw) if raw.isdigit() else default


def pick_wordlist(label: str) -> Path | None:
    files = list_wordlist_files()
    print()
    for i, f in enumerate(files, 1):
        print(f"   {PINK}{i:>2}{RST}  {f.name:<34}{GREY}{len(load_wordlist(f)):,} names{RST}")
    if not files:
        print("  " + GREY + f"no .txt files in {WORDLISTS.name}/ yet, put yours there" + RST)
    print("  " + GREY + f"pick a number or type a file path ({label}), blank to cancel" + RST)
    raw = input("  " + CYAN + ">" + RST + " ").strip().strip('"')
    if not raw:
        return None
    if raw.isdigit() and 1 <= int(raw) <= len(files):
        return files[int(raw) - 1]
    p = Path(raw).expanduser()
    if not p.exists():
        p = WORDLISTS / raw
    return p if p.is_file() else None


def ask_list_config() -> dict | None:
    """Menu: choose a wordlist file and how to use it."""
    path = pick_wordlist("wordlist to check")
    if not path:
        return None
    lo, hi = ask_int("shortest name to keep", 2), ask_int("longest name to keep", 32)
    order = input("  order: shuffle, az or file [shuffle]: ").strip().lower()
    return {"path": str(path), "min": lo, "max": hi, "order": order if order in ("az", "file") else "shuffle"}


def wordlist_helper() -> str:
    """Interactive tools for big wordlists. They never overwrite the input file. Returns a status note."""
    print()
    print("  " + BOLD + PINK + "wordlist helper" + RST + GREY + "  (your original file is never changed)" + RST)
    path = pick_wordlist("file to process")
    if not path:
        return YELLOW + "wordlist helper cancelled" + RST
    print()
    print(f"   {PINK} 1{RST}  clean up         lowercase, strip junk, one name per line, remove duplicates")
    print(f"   {PINK} 2{RST}  filter by length keep only names of a length range")
    print(f"   {PINK} 3{RST}  split by length  one file per length (4char, 5char, ...)")
    choice = input("\n  " + CYAN + ">" + RST + " ").strip()
    if choice == "1":
        outs = [wl_clean(path)]
    elif choice == "2":
        outs = [wl_filter(path, ask_int("shortest", 2), ask_int("longest", 32))]
    elif choice == "3":
        outs = wl_split(path)
    else:
        return YELLOW + "wordlist helper cancelled" + RST
    print()
    for o in outs[:12]:
        print(f"   {GREEN}wrote{RST} {WORDLISTS.name}/{o.name}  {GREY}{len(load_wordlist(o)):,} names{RST}")
    if len(outs) > 12:
        print("  " + GREY + f"... and {len(outs) - 12} more files" + RST)
    input("\n  " + GREY + "press enter to go back" + RST + " ")
    return GREEN + f"wrote {len(outs)} file(s) in {WORDLISTS.name}/" + RST


# ---------------------------------------------------------------- menu

MENU = [
    ("words", "one aesthetic words", "lunar, velvet, mirage"),
    ("combos", "two aesthetic words", "lunarvelvet"),
    ("tagged", "word + tag", "itsluna, lunacore, luna.xo"),
    ("swapwords", "one word + swap", "m1rage, l4vender"),
    ("swapcombos", "two words + swap", "noprom1ses"),
    ("2l", "random 2 letters", "ab"),
    ("2c", "random 2 letters+digits", "a0"),
    ("3l", "random 3 letters", "abc"),
    ("4l", "random 4 letters", "abcd"),
    ("3c", "random 3 letters+digits", "a0b"),
    ("4c", "random 4 letters+digits", "a0bc"),
    ("5l", "random 5 letters", "abcde"),
    ("6l", "random 6 letters", "abcdef"),
    ("5c", "random 5 letters+digits", "a0bc1"),
    ("6c", "random 6 letters+digits", "a0bc1d"),
]
EVERYTHING = len(MENU) + 1


def show_menu(session: dict) -> None:
    print()
    print("  " + BOLD + PINK + "what do you want to snipe?" + RST)
    print()
    for i, (_, label, example) in enumerate(MENU, 1):
        print(f"   {PINK}{i:>2}{RST}  {label:<26}{DIM}{GREY}{example}{RST}")
    print(f"   {PINK}{EVERYTHING:>2}{RST}  {'everything above':<26}")
    print(f"   {GREY} 0  quit{RST}")
    print()
    print("  " + GREY + "pick one or more, separated by commas (example: 1,4,6)" + RST)

    hits = read_hits()
    old = len(old_taken(session["recheck_days"]))
    print()
    print("  " + BOLD + PINK + "tools" + RST)
    print(f"   {PINK} v{RST}  {'verify my hits':<26}{DIM}{GREY}{len(hits)} saved, check they're still free{RST}")
    print(f"   {PINK} c{RST}  {'recheck old names':<26}{DIM}{GREY}{old:,} taken names older than {session['recheck_days']:g} days{RST}")
    print(f"   {PINK} h{RST}  {'show my hits':<26}")
    print(f"   {PINK} e{RST}  {'export hits to hits.csv':<26}")
    print(f"   {PINK} t{RST}  {'word theme: ' + session['theme']:<26}{DIM}{GREY}press t to change ({', '.join(THEME_ORDER)}){RST}")
    print(f"   {PINK} s{RST}  {'colour skin: ' + SKIN['name']:<26}{DIM}{GREY}press s to change ({', '.join(SKIN_ORDER)}){RST}")
    print(f"   {PINK} w{RST}  {'webhook: ' + ('on' if HOOK['url'] else 'off'):<26}{DIM}{GREY}press w to send a test alert{RST}")
    print(f"   {PINK} i{RST}  {'hit stats':<26}{DIM}{GREY}which name types actually find free names{RST}")
    print(f"   {PINK} l{RST}  {'check a wordlist file':<26}{DIM}{GREY}every name in a .txt file, from {WORDLISTS.name}/{RST}")
    print(f"   {PINK} p{RST}  {'process wordlists':<26}{DIM}{GREY}clean up, filter or split big lists by length{RST}")

    live = len([t for t in session["tokens"] if t not in session["dead"]])
    px = f"{len(session['pool'].items)} proxies ({session['pool'].mode})" if session.get("pool") else "no proxies (direct)"
    print()
    print("  " + GREY + f"accounts: {live} · {px}" + RST)

    past = len(read_names(CHECKED))
    if past or hits:
        print()
        print("  " + GREY + f"history: {past:,} names checked (never rechecked) · {len(hits)} hits saved" + RST)
    if session["runs"]:
        print("  " + GREY + f"this session: {session['checked']} checked · " + RST + GREEN + f"{len(session['hits'])} free" + RST)
        if session["hits"]:
            print("  " + GREEN + "  " + ", ".join(session["hits"][-8:]) + RST)


def show_hits() -> None:
    rows = read_hits()
    print()
    if not rows:
        print("  " + GREY + "no hits yet" + RST)
        return
    rows = sorted(rows, key=lambda r: -score_name(r[0]))
    print("  " + BOLD + PINK + f"{len(rows)} hits" + RST + GREY + f"  (best score first, all saved in {HITS.name})" + RST)
    print()
    for name, kind, when in rows[:40]:
        sc = score_name(name)
        print(f"   {GREEN}{name:<24}{RST}{BOLD}{sc:>3}{RST} {GREY}{tier(sc):<6}{kind:<12}{when.replace('T', ' ')}{RST}")
    if len(rows) > 40:
        print("  " + GREY + f"... and {len(rows) - 40} more in {HITS.name}" + RST)
    print()
    print("  " + GREY + "copy-friendly: " + RST + ", ".join(n for n, _, _ in rows[:40]))


def ask_menu(session: dict) -> set[str] | None:
    """Shows the menu. Returns the picked name types, or None to quit. Tool keys are handled here."""
    note = ""
    while True:
        clear()
        show_banner()
        show_menu(session)
        if note:
            print("\n  " + note)
            note = ""
        try:
            raw = input("\n  " + CYAN + ">" + RST + " ").strip().lower().replace(" ", "")
        except (EOFError, KeyboardInterrupt):
            return None
        if raw in ("0", "q", "quit", "exit"):
            return None
        if raw in (str(EVERYTHING), "all", "a"):
            return {key for key, _, _ in MENU}
        if raw == "t":
            session["theme"] = THEME_ORDER[(THEME_ORDER.index(session["theme"]) + 1) % len(THEME_ORDER)]
            continue
        if raw == "i":
            st = load_stats()
            if not st:
                note = YELLOW + "no stats yet, run some checks first" + RST
                continue
            print()
            stats_table(st, "all-time hit rates")
            print()
            print("  " + GREY + "higher free-per-1,000 = worth running more. Delete discord_stats.json to reset." + RST)
            try:
                input("\n  " + GREY + "press enter to go back" + RST + " ")
            except (EOFError, KeyboardInterrupt):
                return None
            continue
        if raw == "l":
            try:
                cfg = ask_list_config()
            except (EOFError, KeyboardInterrupt):
                cfg = None
            if not cfg:
                note = YELLOW + "no wordlist chosen" + RST
                continue
            session["list"] = cfg
            return {"list"}
        if raw == "p":
            try:
                note = wordlist_helper()
            except (EOFError, KeyboardInterrupt):
                note = YELLOW + "wordlist helper cancelled" + RST
            continue
        if raw == "w":
            if HOOK["url"]:
                notify("test alert from USER SNIPE, webhook works")
                note = GREEN + "test alert sent, check your Discord channel" + RST
            else:
                note = YELLOW + "no webhook set. Put a webhook URL in webhook.txt, or use --webhook" + RST
            continue
        if raw == "s":
            apply_skin(SKIN_ORDER[(SKIN_ORDER.index(SKIN["name"]) + 1) % len(SKIN_ORDER)])
            continue
        if raw == "h":
            show_hits()
            try:
                input("\n  " + GREY + "press enter to go back" + RST + " ")
            except (EOFError, KeyboardInterrupt):
                return None
            continue
        if raw == "e":
            note = GREEN + f"exported {export_hits()} hits to {HITS_CSV.name}" + RST
            continue
        if raw == "v":
            if not read_hits():
                note = YELLOW + "no hits saved yet, nothing to verify" + RST
                continue
            return {"verify"}
        if raw == "c":
            if not old_taken(session["recheck_days"]):
                note = YELLOW + f"no taken names older than {session['recheck_days']:g} days yet" + RST
                continue
            return {"recheck"}
        picks = set()
        for part in raw.split(","):
            if part.isdigit() and 1 <= int(part) <= len(MENU):
                picks.add(MENU[int(part) - 1][0])
            elif part:
                picks = set()
                break
        if picks:
            return picks
        note = RED + "x" + RST + f" type numbers from 1 to {EVERYTHING}, like 2 or 1,4,6 (or v, c, h, e, t, s, w, i, l, p, 0)"


# ---------------------------------------------------------------- running


def run(chosen: set[str], words: list[str], args, session: dict) -> None:
    """Checks names with every account at once until Ctrl+C (or the names run out), then returns."""
    done = read_names(CHECKED) | read_names(HITS)
    makers = {}
    if "verify" in chosen:
        makers["verify"] = make_list(list(dict.fromkeys(n for n, _, _ in read_hits())))
    if "recheck" in chosen:
        makers["recheck"] = make_list(old_taken(args.recheck_days))
    if "words" in chosen:
        makers["word"] = make_words(words, done)
    if "combos" in chosen:
        makers["combo"] = make_combos(words, done, args.max_len)
    if "tagged" in chosen:
        makers["tagged"] = make_tagged(words, done, args.max_len)
    if "swapwords" in chosen:
        makers["swap-word"] = make_swap_words(words, done)
    if "swapcombos" in chosen:
        makers["swap-combo"] = make_swap_combos(words, done, args.max_len)
    patterns = [p for p in ("2l", "2c", "3l", "4l", "3c", "4c", "5l", "6l", "5c", "6c") if p in chosen]
    if patterns:
        makers["+".join(patterns)] = make_random(patterns, done)
    if "list" in chosen:
        makers["list"] = make_file_list(session["list"], done)
        print("  " + GREY + f"wordlist: {makers['list'].total:,} new names queued from "
              f"{Path(session['list']['path']).name}" + RST)

    pool: "ProxyPool | None" = session.get("pool")
    live_tokens = [(i, t) for i, t in enumerate(session["tokens"], 1) if t not in session["dead"]]
    if not live_tokens:
        print("  " + RED + "x no usable accounts left (every token was rejected earlier this session)" + RST)
        time.sleep(1.5)
        return
    if pool:
        pool.reset_assignments()
    accounts = [Account(i, t, args, start_offset=n * args.delay / len(live_tokens) + random.uniform(0, 0.5))
                for n, (i, t) in enumerate(live_tokens)]

    kinds = list(makers)
    filt = session.get("filters") or dict(DEFAULT_FILTERS)
    filt_on = filters_active(filt)
    rejects: dict[str, int] = {}
    lock = threading.RLock()       # guards counters, queues, files and the screen
    stop = threading.Event()
    pending: collections.deque = collections.deque()  # (kind, name) waiting for a retry
    S = {"checked": 0, "free": 0, "turn": 0, "inflight": 0}
    found: list[str] = []
    stat: dict[str, list[int]] = {}   # bucket -> [checked, free], saved to discord_stats.json at the end
    tries: dict[str, int] = {}
    last_hit = [""]
    bell = "" if args.quiet else "\a"
    started = time.time()

    def alive() -> list:
        return [a for a in accounts if not a.dead]

    def draw(note: str = "") -> None:
        """The live status line, always the last line on screen."""
        if not COLOR:
            return
        with lock:
            now = time.time()
            secs = max(now - started, 0.01)
            clock = f"{int(secs) // 3600}:{int(secs) % 3600 // 60:02d}:{int(secs) % 60:02d}"
            live = alive()
            ready = sum(1 for a in live if a.sleep_until <= now)
            px = f" · {pool.usable_count()}/{len(pool.items)} proxies" if pool else ""
            segs = [("▸ ", PURPLE), ("searched ", GREY), (f"{S['checked']:,}", BOLD), ("   hits ", GREY),
                    (str(S["free"]), BOLD + GREEN),
                    (f"   · {ready}/{len(live)} accts{px} · ~{S['checked'] / (secs / 60):.0f}/min · {clock}", GREY)]
            if note:
                segs.append(("   " + note, YELLOW))
            elif last_hit[0]:
                segs.append(("   last: " + last_hit[0], GREEN))
            room = shutil.get_terminal_size((80, 24)).columns - 4
            out, used = "", 0
            for text, color in segs:
                if used + len(text) > room:
                    break
                out += color + text + RST
                used += len(text)
            sys.stdout.write("\r\033[K  " + out)
            sys.stdout.flush()

    def emit(msg: str) -> None:
        """Prints a line above the status line, then redraws the status line."""
        with lock:
            if COLOR:
                sys.stdout.write("\r\033[K")
            print(msg)
            draw()

    def now_stamp() -> str:
        return GREY + datetime.now().strftime("%H:%M:%S") + RST

    print()
    print("  " + BOLD + PINK + "sniping" + RST + "  " + CYAN + ", ".join(kinds) + RST)
    px_note = f" · {len(pool.items)} proxies ({pool.mode})" if pool else " · direct connection"
    print("  " + GREY + f"{len(accounts)} account(s){px_note} · ~{args.delay:g}s between checks per account" + RST)
    if pool and len(pool.items) < len(accounts) and pool.mode == "sticky":
        print("  " + YELLOW + f"{len(accounts)} accounts share {len(pool.items)} proxies, some accounts will use the same IP" + RST)
    if filt_on:
        print("  " + GREY + "search filter: " + filter_summary(filt) + RST)
    extra = f" · rests {args.rest:g} min after every {args.burst} checks" if args.burst else ""
    print("  " + GREY + "ctrl+c to stop and go back to the menu" + extra + RST)
    print()
    draw()

    with HITS.open("a", encoding="utf-8") as hits, CHECKED.open("a", encoding="utf-8") as log:

        def next_job():
            """A retry first, otherwise the next fresh name. None if nothing is available right now."""
            with lock:
                if pending:
                    S["inflight"] += 1
                    return pending.popleft()
                while kinds:
                    kind = kinds[S["turn"] % len(kinds)]
                    S["turn"] += 1
                    name = makers[kind]()
                    if name is None:
                        kinds.remove(kind)
                        emit("  " + GREY + f"ran out of {kind} names" + RST)
                        continue
                    if filt_on and kind not in ("verify", "recheck") and not passes_filters(name, filt):
                        rejects[kind] = rejects.get(kind, 0) + 1
                        if rejects[kind] >= 5000:  # nothing passes: stop spinning on this kind
                            kinds.remove(kind)
                            emit("  " + YELLOW + f"search filter is too strict for {kind} names, skipping them" + RST)
                        continue
                    rejects[kind] = 0
                    S["inflight"] += 1
                    return kind, name
                return None

        def acquire(acct):
            """(proxy, opener) for the next request. Waits while every proxy cools down.
            (None, None) if the run is stopping or no proxy can ever work again."""
            if not pool:
                return None, DIRECT
            while not stop.is_set():
                p = pool.pick(acct)
                if p:
                    return p, p.opener
                wait = pool.wait_time()
                if wait is None and pool.auto:
                    stop.wait(2.0)  # the background search is looking for new proxies
                    continue
                if wait is None:
                    if not stop.is_set():
                        emit(f"  {now_stamp()}  {RED}x every proxy is dead or rejected, stopping "
                             f"(it won't fall back to your own IP; use --no-proxy to run direct){RST}")
                        stop.set()
                    return None, None
                stop.wait(min(max(wait, 0.5), 5.0))
            return None, None

        def process(acct, kind: str, name: str) -> bool:
            """Checks one name with one account. True = put the name back in the queue."""
            proxy, opener = acquire(acct)
            if opener is None:
                return True
            status, detail = check(name, acct.token, opener, 12 if pool and pool.auto else 20)
            if status == "error" and pool and pool.auto:
                status = "net"  # free proxies often answer with junk (502s, ad pages): treat as the proxy's fault
            if status == "net" and not pool:
                status, detail = "error", "network"

            if status == "auth":
                acct.dead = True
                session["dead"].add(acct.token)
                left = len(alive())
                emit(f"  {now_stamp()}  {RED}x account {acct.label}: {detail}, dropped ({left} left){RST}")
                if not left:
                    stop.set()
                return True
            if status == "proxy_auth":
                if proxy:
                    pool.kill(proxy)
                    emit(f"  {now_stamp()}  {RED}x proxy {proxy.label} rejected its login (407), removed{RST}")
                else:
                    emit(f"  {now_stamp()}  {RED}x proxy login rejected (407){RST}")
                return True
            if status == "net":  # only reachable with a pool: the proxy is the likely culprit
                secs = pool.fail(proxy)
                gone = " , dropped after repeated failures" if proxy.dead else f", retry in {secs:.0f}s"
                emit(f"  {now_stamp()}  {YELLOW}!{RST} {YELLOW}proxy {proxy.label} failed ({detail}), "
                     f"switching{gone.replace(' ,', ',')}{RST}")
                return True
            if status == "gateway":
                code, _, retry = detail.partition("|")
                try:
                    secs = float(retry)
                except ValueError:
                    secs = 0.0
                if pool and pool.auto:
                    pool.kill(proxy)
                    emit(f"  {now_stamp()}  {YELLOW}!{RST} {YELLOW}proxy {proxy.label} blocked by the gateway "
                         f"({code}), dropped{RST}")
                elif pool:
                    cool = pool.fail(proxy, min(max(secs, 60.0), 900.0))
                    emit(f"  {now_stamp()}  {YELLOW}!{RST} {YELLOW}proxy {proxy.label} blocked by the gateway "
                         f"({code}), resting it {cool:.0f}s{RST}")
                else:
                    wait_for = min(max(secs, acct.backoff), 900.0)
                    acct.backoff = min(acct.backoff * 2, 600)
                    acct.sleep_until = time.time() + wait_for
                    emit(f"  {now_stamp()}  {YELLOW}!{RST} {YELLOW}{acct.label} blocked by the gateway ({code}), "
                         f"waiting {wait_for:.0f}s{RST}")
                return True
            if status == "limited":
                if not args.fixed:
                    acct.learned = acct.delay * 1.25
                    acct.delay = min(max(acct.delay * 1.5, acct.delay + 0.5), 30.0)
                if acct.burst:
                    acct.burst = max(15, int(acct.burst * 0.7))
                elif acct.since_rest >= 30:  # learn: from now on rest a bit before the point that limited us
                    acct.burst = int(acct.since_rest * 0.8)
                try:  # Discord may say how long to wait
                    wait_for = min(max(float(detail), 5.0), 900.0) + random.uniform(0.5, 1.2)
                except ValueError:
                    wait_for = acct.backoff
                acct.backoff = min(acct.backoff * 2, 600)
                acct.since_rest = 0
                acct.sleep_until = time.time() + wait_for
                emit(f"  {now_stamp()}  {YELLOW}!{RST} {YELLOW}{acct.label} rate limited, waiting {wait_for:.0f}s, "
                     f"slower pace ({acct.delay:.1f}s)" + (f", shorter bursts ({acct.burst})" if acct.burst else "") + RST)
                return True
            if status == "error":
                if proxy:
                    pool.ok(proxy)  # the proxy answered
                now = time.time()
                if detail != "network":
                    acct.bad_run += 1
                    if acct.bad_run >= 5:  # something's wrong; ease off instead of hammering
                        emit(f"  {now_stamp()}  {YELLOW}!{RST} {YELLOW}{acct.label}: lots of errors in a row, pausing 1 minute{RST}")
                        acct.delay = max(acct.delay, 2.0)
                        acct.bad_run = 0
                        acct.sleep_until = now + 60
                acct.sleep_until = max(acct.sleep_until, now + (10 if detail == "network" else acct.delay))
                with lock:
                    tries[name] = tries.get(name, 0) + 1
                    retry = tries[name] < 3
                if not args.hits_only:
                    emit(f"  {now_stamp()}  {YELLOW}?{RST} {YELLOW}{name:<20}{detail}{RST}")
                return retry

            # taken / free / invalid: a real answer
            if proxy:
                pool.ok(proxy)
            acct.backoff = 30
            acct.bad_run = 0
            acct.since_rest += 1
            theme = session.get("theme", "all")
            when = datetime.now().isoformat(timespec="seconds")
            with lock:
                S["checked"] += 1
                for key in stat_keys(kind, name, theme):
                    stat.setdefault(key, [0, 0])[0] += 1
                log.write(f"{name}\t{status}\t{when}\n")
                log.flush()
            stamp = now_stamp()
            if kind == "verify":
                with lock:
                    if status == "free":
                        S["free"] += 1
                        emit(f"  {stamp}  {BOLD}{GREEN}✓ {name:<22}still free{RST}")
                    else:
                        emit(f"  {stamp}  {RED}✗ {name:<22}{status} now{RST}")
            elif status == "free":
                sure = "yes"
                if not args.no_verify:  # check once more before alerting, so one-off flukes don't ping you
                    if stop.wait(max(1.0, acct.delay)):
                        sure = "unsure"
                    else:
                        _, op2 = acquire(acct)
                        again = check(name, acct.token, op2, 12 if pool and pool.auto else 20)[0] if op2 else "error"
                        sure = "yes" if again == "free" else ("no" if again == "taken" else "unsure")
                with lock:
                    if sure == "no":
                        log.write(f"{name}\ttaken\t{datetime.now().isoformat(timespec='seconds')}\n")
                        log.flush()
                        emit(f"  {stamp}  {YELLOW}~ {name:<22}false alarm, taken on recheck{RST}")
                    else:
                        tag = " (unconfirmed)" if sure == "unsure" else ""
                        sc = score_name(name)
                        for key in stat_keys(kind, name, theme):
                            stat[key][1] += 1
                        S["free"] += 1
                        found.append(name)
                        last_hit[0] = name
                        session["hits"].append(name)
                        hits.write(f"{name}\t{kind}\t{when}\n")
                        hits.flush()
                        notify(f"★ **{name}** is free ({kind}){tag} · score {sc} ({tier(sc)}), claim it now: Settings > My Account > Username")
                        emit(f"  {stamp}  {BOLD}{GREEN}★ {name:<22}FREE{RST}  {GREY}({kind}){tag} · {RST}{BOLD}{sc}{RST} {GREY}{tier(sc)}{RST}{bell}")
            elif not args.hits_only:
                emit(f"  {stamp}  {DIM}{GREY}- {name:<20}{status}{RST}")
            draw()

            if not args.fixed:
                acct.learned *= 0.995  # slowly forget the old limit and probe a little faster again
                acct.delay = max(args.min_delay, acct.learned, acct.delay * 0.97)
            acct.sleep_until = time.time() + acct.delay + random.uniform(0.0, 0.3)
            if acct.burst and acct.since_rest >= acct.burst:
                emit(f"  {stamp}  {PURPLE}~{RST} {GREY}{acct.label}: {acct.since_rest} checked, resting "
                     f"{args.rest:g} min to stay under the limit{RST}")
                acct.sleep_until = time.time() + args.rest * 60
                acct.since_rest = 0
            return False

        def worker(acct) -> None:
            try:
                if stop.wait(acct.start_offset):
                    return
                while not stop.is_set() and not acct.dead:
                    wait = acct.sleep_until - time.time()
                    if wait > 0:
                        stop.wait(min(wait, 1.0))
                        continue
                    job = next_job()
                    if job is None:
                        with lock:
                            if not pending and S["inflight"] == 0:
                                return  # nothing left anywhere
                        stop.wait(0.5)
                        continue
                    retry = True
                    try:
                        retry = process(acct, *job)
                    finally:
                        with lock:
                            S["inflight"] -= 1
                            if retry:
                                pending.append(job)
            except Exception as e:  # one broken worker must not stall the rest silently
                acct.dead = True
                emit(f"  {RED}x {acct.label} stopped: {type(e).__name__}: {e}{RST}")
                if not alive():
                    stop.set()

        def refiller() -> None:
            say = lambda m: None if stop.is_set() else emit(f"  {now_stamp()}  {GREY}proxies: {m}{RST}")
            while not stop.wait(5):
                if pool.usable_count() < pool.target:
                    try:
                        refill_proxies(pool, say, cancel=stop)
                    except Exception as e:
                        say(f"search failed ({type(e).__name__}: {e})")
                        stop.wait(30)

        if pool and pool.auto:
            threading.Thread(target=refiller, daemon=True).start()
        threads = [threading.Thread(target=worker, args=(a,), daemon=True) for a in accounts]
        for t in threads:
            t.start()
        try:
            while any(t.is_alive() for t in threads):
                draw()
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass
        stop.set()
        try:
            deadline = time.time() + 25  # an in-flight request can take up to 20s
            for t in threads:
                t.join(max(0.0, deadline - time.time()))
        except KeyboardInterrupt:
            pass

    checked, free = S["checked"], S["free"]
    if COLOR:
        sys.stdout.write("\r\033[K")
    session["checked"] += checked
    session["runs"] += 1
    print()
    minutes = max((time.time() - started) / 60, 0.01)
    label = "still free" if "verify" in chosen else "free"
    print("  " + PURPLE + "stopped" + RST + f"  {checked} checked · " + GREEN + f"{free} {label}" + RST
          + GREY + f" · ~{checked / minutes:.0f} per minute" + RST
          + (GREY + f" · saved in {HITS.name}" + RST if found else ""))
    if found:
        best = sorted(found, key=score_name, reverse=True)
        print("  " + GREEN + "found, best first: " + ", ".join(f"{n} ({score_name(n)})" for n in best) + RST)
    if stat:
        print()
        stats_table(stat, "this run")
        print("  " + GREY + "press i in the menu for all-time hit rates" + RST)
        merge_stats(stat)
    if session.get("menu"):  # keep the results on screen until the user is done reading them
        try:
            input("\n  " + GREY + "press enter to go back to the menu" + RST + " ")
        except (EOFError, KeyboardInterrupt):
            pass
    else:
        time.sleep(1.5)


# ---------------------------------------------------------------- arrow-key menu

DEFAULT_PICKS = ["words", "combos", "tagged", "swapwords", "swapcombos"]
DEFAULT_FILTERS = {"min_len": 0, "max_len": 0, "starts": "", "ends": "", "contains": "", "excludes": "",
                   "digits": True, "symbols": True, "min_score": 0}
SETTINGS_FILE = HERE / "discord_settings.json"
SAVED_ARGS = {  # attribute -> command-line flag. A flag you type always beats a saved value.
    "delay": "--delay", "min_delay": "--min-delay", "burst": "--burst", "rest": "--rest", "fixed": "--fixed",
    "proxy_mode": "--proxy-mode", "auto_proxy": "--auto-proxy", "auto_proxy_count": "--auto-proxy-count",
    "no_proxy": "--no-proxy", "no_verify": "--no-verify", "hits_only": "--hits-only", "quiet": "--quiet",
    "max_len": "--max-len", "max_word": "--max-word",
}


def _alts(text: str) -> list[str]:
    return [t for t in (x.strip().lower() for x in re.split(r"[,\s]+", text or "")) if t]


def passes_filters(name: str, f: dict) -> bool:
    """True if a name is allowed by the search filter. Pure, so it can be checked without Discord."""
    n = len(name)
    if f["min_len"] and n < f["min_len"]:
        return False
    if f["max_len"] and n > f["max_len"]:
        return False
    if f["starts"] and not any(name.startswith(a) for a in _alts(f["starts"])):
        return False
    if f["ends"] and not any(name.endswith(a) for a in _alts(f["ends"])):
        return False
    if f["contains"] and not any(a in name for a in _alts(f["contains"])):
        return False
    if f["excludes"] and any(a in name for a in _alts(f["excludes"])):
        return False
    if not f["digits"] and any(c.isdigit() for c in name):
        return False
    if not f["symbols"] and ("_" in name or "." in name):
        return False
    if f["min_score"] and score_name(name) < f["min_score"]:
        return False
    return True


def filters_active(f: dict) -> bool:
    return any(f.get(k) != v for k, v in DEFAULT_FILTERS.items())


def filter_summary(f: dict) -> str:
    parts = []
    if f["min_len"] or f["max_len"]:
        parts.append(f"length {f['min_len'] or 1}-{f['max_len'] or 32}")
    for key, label in (("starts", "starts with"), ("ends", "ends with"), ("contains", "contains"), ("excludes", "without")):
        if f[key]:
            parts.append(f"{label} {f[key]}")
    if not f["digits"]:
        parts.append("no digits")
    if not f["symbols"]:
        parts.append("no _ or .")
    if f["min_score"]:
        parts.append(f"score {f['min_score']}+")
    return " · ".join(parts) or "none, every name is allowed"


def clamp_args(args) -> None:
    args.max_len = max(6, min(20, args.max_len))
    args.max_word = max(0, args.max_word)
    args.delay = max(1.0, args.delay)
    args.min_delay = max(1.0, min(args.min_delay, args.delay))
    args.burst = max(0, args.burst)
    args.rest = max(0.5, args.rest)
    args.auto_proxy_count = max(1, args.auto_proxy_count)


def _same_kind(cur, val) -> bool:
    if isinstance(cur, bool):
        return isinstance(val, bool)
    if isinstance(cur, (int, float)):
        return isinstance(val, (int, float)) and not isinstance(val, bool)
    return isinstance(val, str)


def load_settings() -> dict:
    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def apply_saved_settings(saved: dict, args) -> tuple[list[str], dict]:
    """Puts saved menu settings into args (never over a flag typed now). Returns (picks, filters)."""
    def given(flag: str) -> bool:
        return any(a == flag or a.startswith(flag + "=") for a in sys.argv)

    values = saved.get("args") if isinstance(saved.get("args"), dict) else {}
    for attr, flag in SAVED_ARGS.items():
        cur, val = getattr(args, attr), values.get(attr)
        if attr in values and not given(flag) and _same_kind(cur, val):
            if attr == "proxy_mode" and val not in ("sticky", "rotate"):
                continue
            setattr(args, attr, val if isinstance(cur, (bool, str)) else type(cur)(val))
    if saved.get("theme") in THEME_ORDER and not given("--theme"):
        args.theme = saved["theme"]
    if saved.get("skin") in SKINS and not given("--skin"):
        apply_skin(saved["skin"])
    valid = [k for k, _, _ in MENU]
    picks = [k for k in valid if k in saved["picks"]] if isinstance(saved.get("picks"), list) else list(DEFAULT_PICKS)
    filters = dict(DEFAULT_FILTERS)
    for k, v in (saved.get("filters") if isinstance(saved.get("filters"), dict) else {}).items():
        if k in filters and _same_kind(filters[k], v):
            filters[k] = v
    return picks, filters


def save_settings(session: dict, args) -> None:
    data = {"picks": session["picks"], "filters": session["filters"], "theme": session["theme"],
            "skin": SKIN["name"], "args": {a: getattr(args, a) for a in SAVED_ARGS}}
    try:
        SETTINGS_FILE.write_text(json.dumps(data, indent=1), encoding="utf-8")
    except OSError:
        pass


# ---- keys and screen

def _win_key(getwch) -> str:
    ch = getwch()
    if ch in ("\x00", "\xe0"):
        return {"H": "up", "P": "down", "K": "left", "M": "right", "G": "home", "O": "end"}.get(getwch(), "other")
    return {"\r": "enter", "\n": "enter", "\x1b": "esc", " ": "space", "\x03": "esc"}.get(ch, ch)


def _posix_key(fd: int) -> str:
    import select

    def ready() -> bool:
        return bool(select.select([fd], [], [], 0.05)[0])

    ch = os.read(fd, 1)
    if ch == b"":
        raise EOFError
    if ch == b"\x1b":
        if not ready():
            return "esc"
        nxt = os.read(fd, 1)
        if nxt not in (b"[", b"O") or not ready():
            return "other"
        code = os.read(fd, 1)
        key = {b"A": "up", b"B": "down", b"C": "right", b"D": "left", b"H": "home", b"F": "end"}.get(code, "other")
        while key == "other" and ready():  # swallow the rest of a longer sequence such as ESC [ 3 ~
            os.read(fd, 1)
        return key
    if ch in (b"\r", b"\n"):
        return "enter"
    if ch == b" ":
        return "space"
    return ch.decode("utf-8", "ignore")


@contextlib.contextmanager
def raw_mode():
    """Single key presses without waiting for enter (a no-op on Windows, where msvcrt does it)."""
    if os.name == "nt" or not sys.stdin.isatty():
        yield
        return
    import termios
    import tty
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd)
        yield
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def read_key() -> str:
    if os.name == "nt":
        import msvcrt
        return _win_key(msvcrt.getwch)
    return _posix_key(sys.stdin.fileno())


def _show_cursor(show: bool) -> None:
    sys.stdout.write("\033[?25h" if show else "\033[?25l")
    sys.stdout.flush()


def screen_clear() -> None:
    sys.stdout.write("\033[2J\033[H")
    sys.stdout.flush()


def _term() -> tuple[int, int]:
    size = shutil.get_terminal_size((80, 24))
    return size.columns, size.lines


def _header() -> list[str]:
    cols, rows = _term()
    if rows >= 40:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            show_banner()
        return buf.getvalue().rstrip("\n").split("\n")
    rule = "  " + PURPLE + "·" + "─" * max(4, min(cols - 6, 60)) + "·" + RST
    return ["", "  " + BOLD + PINK + "USER SNIPE" + RST + GREY + "   discord username sniper" + RST, rule]


def _paint(lines: list[str]) -> None:
    _, rows = _term()
    sys.stdout.write("\033[H" + "".join(ln + "\033[K\n" for ln in lines[: rows - 1]) + "\033[J")
    sys.stdout.flush()


def _frame(title: str, rows: list, cur: int, hint: str, note: str) -> list[str]:
    cols, term_rows = _term()
    out = _header() + ["", "  " + BOLD + PINK + title + RST, ""]
    desc = rows[cur][2] if len(rows[cur]) > 2 else ""
    if len(desc) > cols - 6:
        desc = desc[: cols - 7] + "…"
    foot = ([""] + ["  " + note] if note else []) + ["", "  " + GREY + (desc or " ") + RST, "  " + GREY + hint + RST]
    avail = max(4, term_rows - len(out) - len(foot) - 1)
    top = min(max(0, cur - avail // 2), len(rows) - avail) if len(rows) > avail else 0
    lw = max(len(r[0]) for r in rows) + 2
    room = max(8, cols - lw - 8)
    for i in range(top, min(len(rows), top + avail)):
        label, value = rows[i][0], rows[i][1]
        value = value if len(value) <= room else value[: room - 1] + "…"
        if i == cur:
            out.append("  " + PINK + "▸ " + RST + BOLD + label.ljust(lw) + RST + CYAN + value + RST)
        else:
            out.append("    " + label.ljust(lw) + GREY + value + RST)
    if len(rows) > avail:
        foot[-1] += GREY + f"   ({cur + 1}/{len(rows)})" + RST
    return out + foot


def choose(title: str, rows: list, cur: int = 0, hint: str = "↑/↓ move · enter select · esc back", note: str = "") -> tuple[str, int]:
    """Shows a list of (label, value[, description]) rows and waits for a key.
    Returns (key, row): key is enter, space, left, right or esc."""
    cur = max(0, min(cur, len(rows) - 1))
    screen_clear()
    _show_cursor(False)
    try:
        with raw_mode():
            while True:
                _paint(_frame(title, rows, cur, hint, note))
                try:
                    key = read_key()
                except (KeyboardInterrupt, EOFError):
                    return "esc", cur
                if key in ("up", "k"):
                    cur = (cur - 1) % len(rows)
                elif key in ("down", "j"):
                    cur = (cur + 1) % len(rows)
                elif key == "home":
                    cur = 0
                elif key == "end":
                    cur = len(rows) - 1
                elif key in ("enter", "space", "left", "right", "esc"):
                    return key, cur
                elif key == "q":
                    return "esc", cur
    finally:
        _show_cursor(True)


def page(title: str, lines: list[str] = ()) -> None:
    """A plain screen (cooked terminal) for prompts and results."""
    screen_clear()
    sys.stdout.write("\n".join(_header()) + "\n\n  " + BOLD + PINK + title + RST + "\n\n")
    for ln in lines:
        sys.stdout.write("  " + ln + "\n")
    sys.stdout.flush()


def pause(msg: str = "press any key to go back") -> None:
    sys.stdout.write("\n  " + GREY + msg + RST + "\n")
    sys.stdout.flush()
    _show_cursor(False)
    try:
        with raw_mode():
            try:
                read_key()
            except (KeyboardInterrupt, EOFError):
                pass
    finally:
        _show_cursor(True)


def prompt_text(label: str) -> "str | None":
    try:
        return input("\n  " + label + ": ").strip()
    except (EOFError, KeyboardInterrupt):
        return None


def prompt_number(label: str, cur, lo, hi, cast=int):
    raw = prompt_text(f"{label} [{cur}] ({lo} to {hi})")
    if not raw:
        return cur
    try:
        return max(lo, min(hi, cast(raw)))
    except ValueError:
        return cur


def cycle(options: list, cur, key: str):
    i = options.index(cur) if cur in options else 0
    return options[(i + (-1 if key == "left" else 1)) % len(options)]


def on_off(v: bool) -> str:
    return "on" if v else "off"


def confirm(title: str, yes: str) -> bool:
    key, idx = choose(title, [("No, go back", ""), (yes, "")], 0, hint="↑/↓ move · enter select")
    return key == "enter" and idx == 1


# ---- helpers for the screens

def me_url() -> str:
    return URL.rsplit("/", 1)[0]  # .../users/@me


def check_token(token: str, opener=DIRECT) -> tuple[str, str]:
    """Asks Discord who a token belongs to (read-only, the same call the app makes). (status, text)."""
    req = urllib.request.Request(me_url(), headers={"User-Agent": UA, "Accept": "application/json", "Authorization": token})
    try:
        with opener.open(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
        who = data.get("username") if isinstance(data, dict) else None
        return "ok", f"works · {who}" if who else "works"
    except urllib.error.HTTPError as e:
        is_json = isinstance(_json_or_none(e.read().decode("utf-8", "replace")), dict)
        if e.code == 401 and is_json:
            return "auth", "rejected (401), replace it"
        if e.code == 403:
            return ("auth", "account flagged or locked (403)") if is_json else ("net", "blocked by the gateway")
        if e.code == 429:
            return "net", "rate limited, try later"
        return "net", f"http {e.code}"
    except UnicodeEncodeError:
        return "auth", "token has odd characters"
    except Exception as e:
        return "net", f"network ({type(e).__name__})"


def append_line(path: Path, line: str) -> None:
    prefix = ""
    if path.is_file() and path.stat().st_size and not path.read_text(encoding="utf-8", errors="replace").endswith("\n"):
        prefix = "\n"
    with path.open("a", encoding="utf-8") as f:
        f.write(prefix + line + "\n")


def remove_token_from_files(tok: str) -> None:
    for f in (TOKENS_FILE, TOKEN_FILE):
        if not f.is_file():
            continue
        try:
            lines = f.read_text(encoding="utf-8-sig").splitlines()
            keep = [ln for ln in lines if (parse_token_lines(ln)[0] or [None])[0] != tok]
            if len(keep) != len(lines):
                f.write_text("\n".join(keep) + ("\n" if keep else ""), encoding="utf-8")
        except OSError:
            pass


def ensure_pool(session: dict, args) -> bool:
    """Builds the proxy pool if the settings changed. False if proxies are on but none could be set up."""
    if session["pool_dirty"]:
        session["pool"], session["pool_ok"] = build_pool(args, max(1, len(session["tokens"])), fatal=False)
        session["pool_dirty"] = False
    return session["pool_ok"]


def proxy_summary(session: dict, args) -> str:
    if args.no_proxy:
        return "off, direct connection"
    pool = session["pool"]
    cfg = "auto-search" if args.auto_proxy else ("proxy file" if (args.proxies or PROXY_FILE.is_file()) else "none set up")
    if cfg == "none set up":
        return "none set up, direct connection"
    if session["pool_dirty"]:
        return f"{cfg}, loads when you start"
    if not session["pool_ok"]:
        return "could not load, see Proxies"
    if pool is None:
        return "none set up, direct connection"
    return f"{pool.usable_count()} usable of {len(pool.items)} · {pool.mode}" + (" · auto" if pool.auto else "")


def live_tokens(session: dict) -> list[str]:
    return [t for t in session["tokens"] if t not in session["dead"]]


# ---- sub menus

def pick_types(session: dict, args) -> None:
    cur = 0
    keys = [k for k, _, _ in MENU]
    while True:
        picks = set(session["picks"])
        rows = [(("[x] " if k in picks else "[ ] ") + label, example) for k, label, example in MENU]
        rows += [("Select all", ""), ("Select none", ""), ("Back", "")]
        key, cur = choose("Name types to search", rows, cur, hint="↑/↓ move · space or enter tick · esc back")
        if key == "esc" or cur == len(MENU) + 2:
            return
        if cur < len(MENU):
            picks ^= {keys[cur]}
        else:
            picks = set(keys) if cur == len(MENU) else set()
        session["picks"] = [k for k in keys if k in picks]
        save_settings(session, args)


def settings_menu(session: dict, args) -> None:
    cur = 0
    while True:
        rows = [
            ("Name types", f"{len(session['picks'])} selected", "which kinds of names to try. Two-word, tagged and swap names find free ones most often."),
            ("Word theme", session["theme"], "which word list the word-based names use (←/→ to change)"),
            ("Longest two-word name", str(args.max_len), "two words joined are skipped above this many characters (6 to 20)"),
            ("Longest single word", str(args.max_word) if args.max_word else "no limit", "skip dictionary words longer than this (0 = no limit)"),
            ("Double-check free names", on_off(not args.no_verify), "check a free name a second time before alerting you, so flukes don't ping"),
            ("Show only hits", on_off(args.hits_only), "hide the taken names and only print free ones"),
            ("Beep on a hit", on_off(not args.quiet), "play a sound when a free name is found"),
            ("Back", ""),
        ]
        key, cur = choose("Search settings", rows, cur, hint="↑/↓ move · enter or ←/→ change · esc back")
        if key == "esc" or cur == 7:
            return
        if cur == 0:
            pick_types(session, args)
        elif cur == 1:
            session["theme"] = cycle(list(THEME_ORDER), session["theme"], key)
        elif cur == 2:
            page("Longest two-word name")
            args.max_len = prompt_number("characters", args.max_len, 6, 20)
        elif cur == 3:
            page("Longest single word")
            args.max_word = prompt_number("characters (0 = no limit)", args.max_word, 0, 32)
        elif cur == 4:
            args.no_verify = not args.no_verify
        elif cur == 5:
            args.hits_only = not args.hits_only
        elif cur == 6:
            args.quiet = not args.quiet
        clamp_args(args)
        save_settings(session, args)


def filter_menu(session: dict, args) -> None:
    cur = 0
    f = session["filters"]
    text_keys = {2: ("starts", "Starts with", "letters the name must start with. Several allowed, separated by commas (a, x)"),
                 3: ("ends", "Ends with", "letters the name must end with. Several allowed, separated by commas"),
                 4: ("contains", "Contains", "the name must contain at least one of these (comma separated)"),
                 5: ("excludes", "Leave out names containing", "skip names containing any of these (comma separated)")}
    while True:
        rows = [
            ("Shortest name", str(f["min_len"]) if f["min_len"] else "any", "skip names shorter than this many characters"),
            ("Longest name", str(f["max_len"]) if f["max_len"] else "any", "skip names longer than this many characters"),
            ("Starts with", f["starts"] or "any", text_keys[2][2]),
            ("Ends with", f["ends"] or "any", text_keys[3][2]),
            ("Contains", f["contains"] or "any", text_keys[4][2]),
            ("Leave out names containing", f["excludes"] or "nothing", text_keys[5][2]),
            ("Allow digits", on_off(f["digits"]), "off = only names made of letters (and _ . if allowed)"),
            ("Allow _ and .", on_off(f["symbols"]), "off = skip names with an underscore or period"),
            ("Minimum score", str(f["min_score"]) if f["min_score"] else "any", "skip names that would score below this (0-100). Saves checks on names you wouldn't want."),
            ("Reset all filters", "", "go back to checking every name"),
            ("Back", ""),
        ]
        key, cur = choose("Search filter  ·  " + filter_summary(f), rows, cur, hint="↑/↓ move · enter change · esc back")
        if key == "esc" or cur == 10:
            return
        if cur == 0:
            page("Shortest name"); f["min_len"] = prompt_number("characters (0 = any)", f["min_len"], 0, 32)
        elif cur == 1:
            page("Longest name"); f["max_len"] = prompt_number("characters (0 = any)", f["max_len"], 0, 32)
        elif cur in text_keys:
            k, label, _ = text_keys[cur]
            page(label)
            raw = prompt_text(f"{label.lower()} (blank clears it)")
            if raw is not None:
                f[k] = ",".join(_alts(raw))
        elif cur == 6:
            f["digits"] = not f["digits"]
        elif cur == 7:
            f["symbols"] = not f["symbols"]
        elif cur == 8:
            page("Minimum score"); f["min_score"] = prompt_number("score (0 = any)", f["min_score"], 0, 100)
        elif cur == 9:
            f.clear(); f.update(DEFAULT_FILTERS)
        save_settings(session, args)


def speed_menu(session: dict, args) -> None:
    cur = 0
    while True:
        rows = [
            ("Delay between checks", f"{args.delay:g}s per account", "starting pause per account. More accounts means more checks per minute overall."),
            ("Fastest allowed delay", f"{args.min_delay:g}s per account", "the auto speed-up never goes below this (minimum 1)"),
            ("Rest after N checks", str(args.burst) if args.burst else "learns it", "checks before an automatic rest. 0 = it learns a safe number after the first rate limit."),
            ("Rest length", f"{args.rest:g} min", "how long an account rests between bursts"),
            ("Auto speed", on_off(not args.fixed), "on = speeds up while Discord answers, slows down on rate limits. Off = always the delay above."),
            ("Back", ""),
        ]
        key, cur = choose("Speed & safety", rows, cur, hint="↑/↓ move · enter change · esc back")
        if key == "esc" or cur == 5:
            return
        if cur == 0:
            page("Delay between checks"); args.delay = prompt_number("seconds per account", args.delay, 1.0, 60.0, float)
        elif cur == 1:
            page("Fastest allowed delay"); args.min_delay = prompt_number("seconds per account", args.min_delay, 1.0, 60.0, float)
        elif cur == 2:
            page("Rest after N checks"); args.burst = prompt_number("checks (0 = learn it)", args.burst, 0, 10000)
        elif cur == 3:
            page("Rest length"); args.rest = prompt_number("minutes", args.rest, 0.5, 60.0, float)
        elif cur == 4:
            args.fixed = not args.fixed
        clamp_args(args)
        save_settings(session, args)


def tokens_menu(session: dict, args) -> None:
    cur, note = 0, ""
    while True:
        toks = session["tokens"]
        n = len(toks)
        rows = []
        for i, t in enumerate(toks, 1):
            st = "dropped, Discord rejected it" if t in session["dead"] else session["tok_status"].get(t, "not checked yet")
            rows.append((f"Account #{i}   …{t[-4:]}", st, "enter: remove this account"))
        rows += [("Add a token", "", "paste a token. It is hidden while you type and saved to tokens.txt."),
                 ("Check all tokens", "", "asks Discord who each token belongs to (read-only) and shows which ones still work"),
                 ("Reload from files", "", "read tokens.txt, token.txt and DISCORD_TOKEN again"),
                 ("Back", "")]
        key, cur = choose(f"Tokens  ·  {len(live_tokens(session))} usable of {n}", rows, min(cur, len(rows) - 1), note=note)
        note = ""
        if key == "esc" or cur == n + 3:
            return
        if cur < n:
            if confirm(f"Remove account #{cur + 1} (…{toks[cur][-4:]})?", "Yes, remove it"):
                tok = toks.pop(cur)
                session["dead"].discard(tok)
                session["tok_status"].pop(tok, None)
                remove_token_from_files(tok)
                session["pool_dirty"] = session["pool_dirty"] or bool(session["pool"])
                note = GREEN + "removed" + RST
        elif cur == n:
            page("Add a token", ["Paste the token and press enter. Nothing shows while you type.",
                                 "Use an alt account. Never share a token or post it in a screenshot."])
            try:
                raw = getpass.getpass("\n  token: ")
            except (EOFError, KeyboardInterrupt):
                raw = ""
            found, _ = parse_token_lines(raw)
            if not found:
                note = YELLOW + "that doesn't look like a token, nothing added" + RST
            elif found[0] in toks:
                note = YELLOW + "that token is already in the list" + RST
            else:
                toks.append(found[0])
                try:
                    append_line(TOKENS_FILE, found[0])
                    note = GREEN + f"added, saved to {TOKENS_FILE.name}" + RST
                except OSError:
                    note = YELLOW + "added for this session, but it could not be saved to tokens.txt" + RST
        elif cur == n + 1:
            page("Checking tokens")
            if not ensure_pool(session, args):
                pause("proxies are switched on but none work, so tokens are not checked over your own IP. press any key")
                continue
            pool = session["pool"]
            for i, t in enumerate(list(toks), 1):
                acct = Account(i, t, args)
                opener, status = DIRECT, "net"
                if pool:
                    p = pool.pick(acct)
                    opener = p.opener if p else None
                if opener is None:
                    session["tok_status"][t] = "no proxy available, try again"
                else:
                    session["dead"].discard(t)
                    status, text = check_token(t, opener)
                    session["tok_status"][t] = text
                    if status == "auth":
                        session["dead"].add(t)
                color = GREEN if status == "ok" else (RED if status == "auth" else YELLOW)
                print(f"  #{i}  …{t[-4:]}   {color}{session['tok_status'][t]}{RST}")
                time.sleep(1.0)
            pause()
        elif cur == n + 2:
            page("Reloading tokens")
            fresh = load_tokens(args.tokens, prompt=False)
            toks[:] = fresh
            session["dead"].clear()
            session["tok_status"].clear()
            pause()


def proxies_menu(session: dict, args) -> None:
    cur, note = 0, ""
    while True:
        pool = session["pool"]
        rows = [
            ("Use proxies", on_off(not args.no_proxy), "off = connect directly from your own IP"),
            ("Auto-search free proxies", on_off(args.auto_proxy), "finds free HTTP proxies from public lists and replaces dead ones while it runs"),
            ("Free proxies to keep ready", str(args.auto_proxy_count), "how many working free proxies the search tries to keep available"),
            ("Mode", args.proxy_mode, "sticky: each account keeps one proxy until it fails. rotate: a new proxy every request."),
            ("Load and test now", proxy_summary(session, args), "reads proxies.txt and/or searches for free ones right now, so you can see if they work"),
            ("Show proxies", f"{len(pool.items)}" if pool else "0", "list the proxies in use and their state"),
            ("Add a proxy", "", "host:port, user:pass@host:port or host:port:user:pass. Saved to proxies.txt."),
            ("Back", ""),
        ]
        key, cur = choose("Proxies  ·  " + proxy_summary(session, args), rows, cur, note=note)
        note = ""
        if key == "esc" or cur == 7:
            return
        if cur == 0:
            args.no_proxy = not args.no_proxy
            session["pool_dirty"] = True
        elif cur == 1:
            args.auto_proxy = not args.auto_proxy
            session["pool_dirty"] = True
        elif cur == 2:
            page("Free proxies to keep ready")
            args.auto_proxy_count = prompt_number("proxies", args.auto_proxy_count, 1, 200)
            if pool and pool.auto:
                pool.target = args.auto_proxy_count
        elif cur == 3:
            args.proxy_mode = cycle(["sticky", "rotate"], args.proxy_mode, key)
            if pool:
                pool.mode = args.proxy_mode
        elif cur == 4:
            page("Loading proxies")
            session["pool_dirty"] = True
            ensure_pool(session, args)
            pause()
        elif cur == 5:
            page("Proxies in use")
            if not pool or not pool.items:
                print("  none loaded yet")
            else:
                now = time.time()
                for p in pool.items[:40]:
                    state = "dead" if p.dead else ("resting" if p.cooldown_until > now else "ready")
                    print(f"  {p.label:<28}{GREEN if state == 'ready' else YELLOW if state == 'resting' else RED}{state}{RST}")
                if len(pool.items) > 40:
                    print(f"  ... and {len(pool.items) - 40} more")
            pause()
        elif cur == 6:
            page("Add a proxy")
            raw = prompt_text("proxy")
            if raw:
                url, why = parse_proxy(raw)
                if not url:
                    note = YELLOW + why + RST
                else:
                    try:
                        append_line(Path(args.proxies) if args.proxies else PROXY_FILE, raw)
                    except OSError:
                        pass
                    if pool:
                        pool.add([url])
                    else:
                        session["pool_dirty"] = True
                    note = GREEN + "proxy added" + RST
        save_settings(session, args)


def hits_menu(session: dict, args) -> "set[str] | None":
    cur, note = 0, ""
    while True:
        hits = read_hits()
        old = len(old_taken(session["recheck_days"]))
        rows = [
            ("Show my hits", f"{len(hits)} saved", "free names found so far, best score first"),
            ("Verify my hits", "", "check that your saved hits are still free"),
            ("Recheck old taken names", f"{old:,} older than {session['recheck_days']:g} days", "names can free up later, check the old taken ones again"),
            ("Export to discord_hits.csv", "", "a spreadsheet file with scores"),
            ("Back", ""),
        ]
        key, cur = choose("Hits", rows, cur, note=note)
        note = ""
        if key == "esc" or cur == 4:
            return None
        if cur == 0:
            page("Hits")
            show_hits()
            pause()
        elif cur == 1:
            if hits:
                return {"verify"}
            note = YELLOW + "no hits saved yet" + RST
        elif cur == 2:
            if old:
                return {"recheck"}
            note = YELLOW + "no taken names that old yet" + RST
        elif cur == 3:
            note = GREEN + f"exported {export_hits()} hits to {HITS_CSV.name}" + RST


def stats_screen() -> None:
    page("Hit stats")
    st = load_stats()
    if st:
        stats_table(st, "all-time hit rates")
        print("\n  " + GREY + "higher free-per-1,000 = worth running more. Delete discord_stats.json to reset." + RST)
    else:
        print("  " + GREY + "no stats yet, run some checks first" + RST)
    pause()


def wordlists_menu(session: dict, args) -> "set[str] | None":
    cur, note = 0, ""
    while True:
        rows = [
            ("Check a wordlist file", f"{len(list_wordlist_files())} files in {WORDLISTS.name}/", "check every name in a .txt file. It starts right away."),
            ("Process big lists", "", "clean up, filter by length or split a huge list into one file per length"),
            ("Back", ""),
        ]
        key, cur = choose("Wordlists", rows, cur, note=note)
        note = ""
        if key == "esc" or cur == 2:
            return None
        if cur == 0:
            page("Check a wordlist file")
            try:
                cfg = ask_list_config()
            except (EOFError, KeyboardInterrupt):
                cfg = None
            if cfg:
                session["list"] = cfg
                return {"list"}
            note = YELLOW + "no wordlist chosen" + RST
        else:
            page("Wordlist helper")
            try:
                note = wordlist_helper()
            except (EOFError, KeyboardInterrupt):
                note = YELLOW + "cancelled" + RST


def alerts_menu(session: dict, args) -> None:
    cur, note = 0, ""
    while True:
        url = HOOK["url"]
        rows = [
            ("Webhook", ("on · …" + url[-6:]) if url else "off", "a Discord channel that gets a message for every free name"),
            ("Set webhook URL", "", "Channel settings > Integrations > Webhooks > Copy Webhook URL. Saved to webhook.txt."),
            ("Send a test alert", "", "posts a test message to the webhook"),
            ("Remove webhook", "", "stop sending alerts"),
            ("Back", ""),
        ]
        key, cur = choose("Alerts", rows, cur, note=note)
        note = ""
        if key == "esc" or cur == 4:
            return
        if cur in (0, 1):
            page("Set webhook URL", ["Treat the URL like a password. Anyone who has it can post to that channel."])
            raw = prompt_text("webhook URL")
            if raw:
                clean = "".join(raw.split()).strip("\"'")
                if HOOK_RE.match(clean):
                    HOOK["url"] = clean
                    try:
                        WEBHOOK_FILE.write_text(clean + "\n", encoding="utf-8")
                        note = GREEN + "webhook saved" + RST
                    except OSError:
                        note = YELLOW + "webhook set for this session, could not save webhook.txt" + RST
                else:
                    note = YELLOW + "that doesn't look like a Discord webhook URL" + RST
        elif cur == 2:
            if HOOK["url"]:
                notify("test alert from USER SNIPE, webhook works")
                note = GREEN + "test alert sent, check your Discord channel" + RST
            else:
                note = YELLOW + "no webhook set" + RST
        elif cur == 3:
            HOOK["url"] = ""
            try:
                WEBHOOK_FILE.unlink()
            except OSError:
                pass
            note = GREEN + "webhook removed" + RST


def launch(session: dict, args, chosen: "set[str]") -> str:
    """Starts a run from the menu. Returns a note to show when it could not start."""
    if not live_tokens(session):
        return YELLOW + "no usable accounts yet: open Tokens and add one" + RST
    if not chosen:
        return YELLOW + "no name types picked: open Search settings > Name types" + RST
    if not args.no_proxy and session["pool_dirty"]:
        page("Getting proxies ready")
    if not ensure_pool(session, args):
        pause("proxies are switched on but none could be loaded, so it won't search over your own IP. "
              "Fix them in Proxies or switch them off. press any key")
        return YELLOW + "proxies are on but none work" + RST
    screen_clear()
    sys.stdout.write("\n".join(_header()) + "\n")
    run(chosen, build_words(session["theme"], session["extra_words"], args.max_word), args, session)
    return ""


def main_rows(session: dict, args) -> list:
    n_live = len(live_tokens(session))
    hits = len(read_hits())
    stats = sum(c for c, _ in load_stats().values()) if load_stats() else 0
    return [
        ("Start searching", f"{n_live} account(s) · proxies {proxy_summary(session, args)} · {len(session['picks'])} name types",
         "starts checking names with every account at once. Ctrl+C stops and shows your stats."),
        ("Search settings", f"{len(session['picks'])} name types · theme {session['theme']}", "what kinds of names to try, word theme, verify and sound options"),
        ("Search filter", filter_summary(session["filters"]), "only check names with a certain length, start, end, letters or score"),
        ("Speed & safety", f"{args.delay:g}s per account · " + ("auto speed" if not args.fixed else "fixed speed"), "delay, rests and automatic speed per account"),
        ("Tokens", f"{n_live} usable of {len(session['tokens'])}", "add, remove and check your accounts. More accounts = more checks per minute."),
        ("Proxies", proxy_summary(session, args), "your own proxies or automatic free-proxy search"),
        ("Hits", f"{hits} saved", "see, verify and export the free names you found"),
        ("Stats", f"{stats:,} names tracked" if stats else "no runs yet", "which name types actually find free names"),
        ("Wordlists", f"{len(list_wordlist_files())} files", "check a whole .txt file of names, or clean and split big lists"),
        ("Alerts", "webhook " + ("on" if HOOK["url"] else "off"), "get a Discord message when a free name is found"),
        ("Appearance", f"colour skin: {SKIN['name']}", "enter or ←/→ to change the colours"),
        ("Exit", "close the program", "quit and close this window"),
    ]


def tui(session: dict, args) -> None:
    cur, note = 0, ""
    try:
        while True:
            key, cur = choose("Main menu", main_rows(session, args), cur, note=note,
                              hint="↑/↓ move · enter select · esc quit")
            note = ""
            if key == "esc":
                if confirm("Quit?", "Yes, quit"):
                    return
                continue
            if cur == 0:
                note = launch(session, args, set(session["picks"]))
            elif cur == 1:
                settings_menu(session, args)
            elif cur == 2:
                filter_menu(session, args)
            elif cur == 3:
                speed_menu(session, args)
            elif cur == 4:
                tokens_menu(session, args)
            elif cur == 5:
                proxies_menu(session, args)
            elif cur == 6:
                chosen = hits_menu(session, args)
                if chosen:
                    note = launch(session, args, chosen)
            elif cur == 7:
                stats_screen()
            elif cur == 8:
                chosen = wordlists_menu(session, args)
                if chosen:
                    note = launch(session, args, chosen)
            elif cur == 9:
                alerts_menu(session, args)
            elif cur == 10:
                apply_skin(cycle(list(SKIN_ORDER), SKIN["name"], key))
                save_settings(session, args)
            elif cur == 11:
                return
    finally:
        _show_cursor(True)


PATTERNS = ("2l", "2c", "3l", "4l", "3c", "4c", "5l", "6l", "5c", "6c")


def parse_token_lines(text: str) -> tuple[list[str], int]:
    """Tokens from text, one per line. Blank lines and # comments are ignored; prose lines are counted as skipped."""
    toks: list[str] = []
    skipped = 0
    for ln in text.splitlines():
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        for prefix in ("authorization:", "bearer "):
            if ln.lower().startswith(prefix):
                ln = ln[len(prefix):].strip()
        ln = ln.strip("\"'")
        if len(ln.split()) != 1 or len(ln) < 20:
            skipped += 1
            continue
        toks.append(ln)
    return toks, skipped


def load_tokens(extra_file: "str | None", prompt: bool = True) -> list[str]:
    """Every token from DISCORD_TOKEN (comma separated), --tokens FILE, tokens.txt and token.txt, or a prompt."""
    sources: list[tuple[str, str]] = []
    env = os.environ.get("DISCORD_TOKEN", "")
    if env.strip():
        sources.append(("DISCORD_TOKEN variable", env.replace(",", "\n")))
    files = ([Path(extra_file)] if extra_file else []) + [TOKENS_FILE, TOKEN_FILE]
    for f in files:
        if f.is_file():
            sources.append((f.name, f.read_text(encoding="utf-8-sig", errors="replace")))

    tokens: list[str] = []
    parts: list[str] = []
    skipped = 0
    for where, text in sources:
        toks, sk = parse_token_lines(text)
        skipped += sk
        new = [t for t in toks if t not in tokens]
        tokens += new
        if new:
            parts.append(f"{where}: {len(new)}")
    if not tokens and prompt:
        try:
            print("  " + GREY + "tip: easier to put your tokens in tokens.txt (one per line) next to this script" + RST)
            raw = input("  paste your discord token (shown on screen, not saved): ").strip()
        except (EOFError, KeyboardInterrupt):
            raw = ""
        toks, _ = parse_token_lines(raw)
        tokens = toks
        parts = ["prompt"] if tokens else []
    if tokens:
        odd = sum(1 for t in tokens if not (len(t) >= 50 and t.count(".") == 2))
        print("  " + GREY + f"accounts loaded: {len(tokens)} ({', '.join(parts)})" + RST)
        if odd:
            print("  " + YELLOW + f"{odd} token(s) look WRONG (expected 2 dots and ~70 characters), they will probably be rejected" + RST)
        if skipped:
            print("  " + GREY + f"{skipped} line(s) in the token files were not tokens and were skipped" + RST)
    return tokens


def load_webhook(cli_url: str | None) -> str:
    """Webhook URL from --webhook, DISCORD_WEBHOOK, or webhook.txt. Empty string if none/invalid."""
    url = (cli_url or os.environ.get("DISCORD_WEBHOOK", "")).strip()
    if not url and WEBHOOK_FILE.exists():
        url = WEBHOOK_FILE.read_text(encoding="utf-8-sig").strip()
    url = "".join(url.split()).strip("\"'")
    if url and not HOOK_RE.match(url):
        print("  " + YELLOW + "webhook ignored: that doesn't look like a Discord webhook URL" + RST)
        return ""
    return url


def notify(text: str) -> None:
    """Posts a message to the webhook in the background, so checking never waits on it."""
    if not HOOK["url"]:
        return

    def send() -> None:
        req = urllib.request.Request(
            HOOK["url"],
            data=json.dumps({"content": text, "allowed_mentions": {"parse": []}}).encode(),
            method="POST",
            headers={"User-Agent": UA, "Content-Type": "application/json"},
        )
        try:
            urllib.request.urlopen(req, timeout=10).read()
        except Exception as e:  # never let an alert problem stop the sniper
            if not HOOK["warned"]:
                HOOK["warned"] = True
                sys.stdout.write(f"\n  {YELLOW}webhook failed ({type(e).__name__}), alerts may not arrive{RST}\n")

    threading.Thread(target=send, daemon=True).start()


def splash() -> None:
    """Start screen with the text art. Skipped if there's no art or the window is too small."""
    art = load_art()
    if not art:
        return
    clear()
    show_banner(art)
    try:
        input("\n  " + GREY + "press enter to start" + RST + " ")
    except (EOFError, KeyboardInterrupt):
        pass


def build_pool(args, n_tokens: int, fatal: bool = True):
    """Builds the proxy pool from proxies.txt and/or --auto-proxy. Returns (pool or None, ok).
    ok is False only when proxies were asked for but none could be set up."""
    def bad(msg: str):
        if fatal:
            sys.exit("  x " + msg)
        print("  " + RED + "x " + msg + RST)
        return None, False

    if args.no_proxy:
        return None, True
    urls: list[str] = []
    pf = Path(args.proxies) if args.proxies else PROXY_FILE
    if args.proxies and not pf.is_file():
        return bad(f"can't find {args.proxies}")
    if pf.is_file():
        urls, problems = load_proxies(pf)
        for msg in problems[:5]:
            print("  " + YELLOW + f"{pf.name} {msg}" + RST)
        if len(problems) > 5:
            print("  " + YELLOW + f"... and {len(problems) - 5} more bad proxy lines" + RST)
        if not urls and not args.auto_proxy:
            if args.proxies:
                return bad(f"no usable proxies in {pf.name}")
            print("  " + GREY + f"{pf.name} has no proxies, connecting directly" + RST)
        if urls and not args.no_proxy_test:
            print("  " + GREY + f"testing {len(urls)} proxies..." + RST)
            urls = test_proxies(urls)
            if not urls and not args.auto_proxy:
                return bad("no working proxies. Fix proxies.txt, or switch proxies off to connect directly.")
    if not urls and not args.auto_proxy:
        return None, True
    pool = ProxyPool(urls, args.proxy_mode)
    if args.auto_proxy:
        pool.auto = True
        pool.max_fails = PROXY_MAX_FAILS_AUTO
        pool.target = max(1, args.auto_proxy_count)
        pool.sources = args.proxy_source or list(FREE_PROXY_SOURCES)
        need = min(pool.target, n_tokens) - pool.usable_count()
        if need > 0:
            print("  " + GREY + f"searching free proxy lists (need {need} to start, up to 2 minutes)..." + RST)
            refill_proxies(pool, lambda m: print("  " + GREY + m + RST), want=need)
        if not pool.usable_count():
            print("  " + YELLOW + "no working free proxy yet. It keeps searching in the background and "
                  "waits for one, it won't use your own IP." + RST)
    print("  " + GREY + f"proxies: {pool.usable_count()} usable ({args.proxy_mode}"
          + (f", auto-search keeps {pool.target}" if pool.auto else "") + ")" + RST)
    return pool, True


def main() -> None:
    ap = argparse.ArgumentParser(description="USER SNIPE: checks whether Discord usernames are free.")
    ap.add_argument("--mode", choices=("all", "words", "combos", "tags", "swap", "random", "verify", "recheck", "list"),
                    default="all")
    ap.add_argument("--patterns", nargs="+", choices=PATTERNS, default=list(PATTERNS),
                    help="random names to try (default: all)")
    ap.add_argument("--theme", choices=THEME_ORDER, default="all", help="which word list to use (default: all)")
    ap.add_argument("--skin", choices=SKIN_ORDER, default=SKIN["name"], help="colour skin (default blurple)")
    ap.add_argument("--list", metavar="FILE", help="check every name in a wordlist file (see also --helper)")
    ap.add_argument("--list-min", type=int, default=2, help="shortest name to take from --list (default 2)")
    ap.add_argument("--list-max", type=int, default=32, help="longest name to take from --list (default 32)")
    ap.add_argument("--list-order", choices=("shuffle", "az", "file"), default="shuffle", help="order for --list")
    ap.add_argument("--helper", action="store_true", help="open the wordlist helper (clean, filter, split by length)")
    ap.add_argument("--no-verify", action="store_true", help="don't double-check a free name before alerting")
    ap.add_argument("--webhook", help="Discord webhook URL for hit alerts (or use webhook.txt / DISCORD_WEBHOOK)")
    ap.add_argument("--max-word", type=int, default=0, help="longest single word to use (default 0 = no limit)")
    ap.add_argument("--wordfile", help="extra words, one per line (added to the built-in lists)")
    ap.add_argument("--max-len", type=int, default=14, help="longest two-word combo (default 14, max 20)")
    ap.add_argument("--tokens", metavar="FILE", help="extra token file, one token per line (also read: tokens.txt, token.txt, DISCORD_TOKEN)")
    ap.add_argument("--proxies", metavar="FILE", help="HTTP proxy list, one per line (default: proxies.txt if it exists)")
    ap.add_argument("--proxy-mode", choices=("sticky", "rotate"), default="sticky",
                    help="sticky: each account keeps one proxy until it fails (default). rotate: next proxy every request")
    ap.add_argument("--auto-proxy", action="store_true",
                    help="search public free-proxy lists, test them, and keep replacing dead ones (adds to proxies.txt if present)")
    ap.add_argument("--auto-proxy-count", type=int, default=10, metavar="N",
                    help="usable free proxies to keep available with --auto-proxy (default 10)")
    ap.add_argument("--proxy-source", action="append", metavar="URL",
                    help="proxy list URL for --auto-proxy, plain ip:port lines (repeatable; replaces the built-in lists)")
    ap.add_argument("--no-proxy", action="store_true", help="ignore proxies.txt and connect directly")
    ap.add_argument("--no-proxy-test", action="store_true", help="skip the start-up proxy test")
    ap.add_argument("--delay", type=float, default=3.0, help="starting seconds between checks, per account (default 3)")
    ap.add_argument("--min-delay", type=float, default=2.0, help="fastest allowed pause (default 2, minimum 1)")
    ap.add_argument("--fixed", action="store_true", help="don't change speed automatically")
    ap.add_argument("--burst", type=int, default=0,
                    help="checks before an automatic rest (default 0 = it learns a safe number after the first rate limit)")
    ap.add_argument("--rest", type=float, default=2.0, help="minutes to rest between bursts (default 2)")
    ap.add_argument("--recheck-days", type=float, default=14.0,
                    help="recheck taken names older than this many days (default 14)")
    ap.add_argument("--classic-menu", action="store_true", help="use the old numbered menu instead of the arrow-key menu")
    ap.add_argument("--hits-only", action="store_true", help="only print free names")
    ap.add_argument("--quiet", action="store_true", help="no beep when a name is found")
    args = ap.parse_args()
    if args.helper:
        print(wordlist_helper().replace(GREEN, "").replace(YELLOW, "").replace(RST, ""))
        return
    one_shot = "--mode" in sys.argv or "--patterns" in sys.argv or bool(args.list)
    use_tui = not one_shot and not args.classic_menu and sys.stdin.isatty() and sys.stdout.isatty()
    picks, filters = list(DEFAULT_PICKS), dict(DEFAULT_FILTERS)
    if not one_shot:
        picks, filters = apply_saved_settings(load_settings(), args)
    clamp_args(args)

    if args.mode == "list" and not args.list:
        sys.exit("  x --mode list needs --list FILE")
    if args.list and not Path(args.list).is_file() and not (WORDLISTS / args.list).is_file():
        sys.exit(f"  x can't find {args.list}")

    if args.tokens and not Path(args.tokens).is_file():
        sys.exit(f"  x can't find {args.tokens}")
    tokens = load_tokens(args.tokens, prompt=not use_tui)
    if not tokens and not use_tui:
        sys.exit("  x no token. Put them in tokens.txt (one per line), set DISCORD_TOKEN, or paste one when asked.")
    if not use_tui:
        print("  " + YELLOW + "note: automating a user account breaks Discord's ToS. Use alts, keep it slow." + RST)
    if use_tui:
        pool, pool_ok = None, True  # built when you start searching, so the menu opens instantly
    else:
        pool, pool_ok = build_pool(args, len(tokens), fatal=True)
    HOOK["url"] = load_webhook(args.webhook)
    if HOOK["url"]:
        print("  " + GREY + "webhook alerts: on" + RST)

    extra_words: list[str] = []
    if args.wordfile:
        path = Path(args.wordfile)
        if not path.exists():
            sys.exit(f"  x can't find {args.wordfile}")
        extra_words = [w for w in (ln.strip().lower() for ln in path.read_text(encoding="utf-8").splitlines()) if w]

    session = {"checked": 0, "hits": [], "runs": 0, "theme": args.theme, "recheck_days": args.recheck_days,
               "tokens": tokens, "pool": pool, "dead": set(), "picks": picks, "filters": filters,
               "pool_dirty": use_tui, "pool_ok": pool_ok, "tok_status": {}, "extra_words": extra_words}

    # --mode or --patterns given: run once and exit. Otherwise: menu, and back to it after every stop.
    if args.list:
        lp = Path(args.list) if Path(args.list).is_file() else WORDLISTS / args.list
        session["list"] = {"path": str(lp), "min": args.list_min, "max": args.list_max, "order": args.list_order}

    if one_shot:
        chosen = set()
        if args.mode in ("all", "words"):
            chosen.add("words")
        if args.mode in ("all", "combos"):
            chosen.add("combos")
        if args.mode in ("all", "tags"):
            chosen.add("tagged")
        if args.mode in ("all", "swap"):
            chosen.update(("swapwords", "swapcombos"))
        if args.mode in ("all", "random"):
            chosen.update(args.patterns)
        if args.mode == "verify":
            chosen = {"verify"}
        if args.mode == "recheck":
            chosen = {"recheck"}
        if args.list:
            chosen = {"list"}
        show_banner()
        run(chosen, build_words(args.theme, extra_words, args.max_word), args, session)
        return

    session["menu"] = True
    if use_tui:
        try:
            tui(session, args)
        except KeyboardInterrupt:
            pass
        _show_cursor(True)
        print("\n  " + PINK + "bye ◆" + RST + "\n")
        return
    try:
        splash()
        while True:
            chosen = ask_menu(session)
            if chosen is None:
                break
            run(chosen, build_words(session["theme"], extra_words, args.max_word), args, session)
    except KeyboardInterrupt:
        pass
    print("\n  " + PINK + "bye ◆" + RST + "\n")


if __name__ == "__main__":
    main()
