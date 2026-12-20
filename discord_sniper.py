"""USER SNIPE, discord username sniper.

Checks whether Discord usernames are free using the same availability check
the Discord client uses when you change your username.

IMPORTANT: Discord has no public check. It needs a *user account token*, and
automating a user account is against Discord's Terms of Service. The account
can be flagged, locked or banned. Use a throwaway alt, never your main, and
keep the pace slow (the defaults are deliberately slow).

Token: set DISCORD_TOKEN, or put it in token.txt next to this script, or paste
it when asked (not saved). Never share it with anyone.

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
    --delay 3         starting pause between checks, in seconds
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
import csv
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
AUTH = {"token": ""}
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


def check(name: str) -> tuple[str, str]:
    """Returns (status, detail): free, taken, invalid, limited, auth or error."""
    req = urllib.request.Request(
        URL,
        data=json.dumps({"username": name}).encode(),
        method="POST",
        headers={
            "User-Agent": UA,
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Authorization": AUTH["token"],
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        if e.code == 429:
            try:
                return "limited", str(json.loads(body).get("retry_after", ""))
            except (json.JSONDecodeError, AttributeError):
                return "limited", str(e.headers.get("Retry-After") or "")
        if e.code == 401:
            return "auth", "token rejected (401), check your token"
        if e.code == 403:
            return "auth", "account blocked or flagged (403)"
        if e.code == 400:
            return "invalid", "not allowed"
        return "error", f"http {e.code}"
    except UnicodeEncodeError:
        return "auth", "token has odd characters, re-copy it"
    except (urllib.error.URLError, TimeoutError, OSError):
        return "error", "network"
    except json.JSONDecodeError:
        return "error", "bad answer"

    return ("taken" if data.get("taken") else "free"), ""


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
    """Checks names until Ctrl+C, then returns."""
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

    kinds = list(makers)
    checked = free = 0
    found: list[str] = []
    stat: dict[str, list[int]] = {}   # bucket -> [checked, free], saved to discord_stats.json at the end
    last_hit = ""
    tries: dict[str, int] = {}
    backoff = 30
    delay = args.delay   # adapts: faster while all is well, slower after a rate limit
    learned = 0.0        # pace that got rate limited last time; we stay a bit slower than it
    bad_run = 0          # errors in a row (not counting dropped connections)
    burst = args.burst   # checks before a rest (0 = learns it after the first rate limit)
    since_rest = 0
    bell = "" if args.quiet else "\a"
    started = time.time()
    pending: tuple[str, str] | None = None  # a name being retried
    turn = 0

    def draw(note: str = "") -> None:
        """The live status line, always the last line on screen."""
        if not COLOR:
            return
        secs = max(time.time() - started, 0.01)
        clock = f"{int(secs) // 3600}:{int(secs) % 3600 // 60:02d}:{int(secs) % 60:02d}"
        segs = [("▸ ", PURPLE), ("searched ", GREY), (f"{checked:,}", BOLD), ("   hits ", GREY),
                (str(free), BOLD + GREEN), (f"   · ~{checked / (secs / 60):.0f}/min · {delay:.1f}s · {clock}", GREY)]
        if note:
            segs.append(("   " + note, YELLOW))
        elif last_hit:
            segs.append(("   last: " + last_hit, GREEN))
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
        if COLOR:
            sys.stdout.write("\r\033[K")
        print(msg)
        draw()

    def pause(seconds: float, label: str) -> None:
        """Waits with a countdown on the status line. Ctrl+C still stops everything."""
        for left in range(int(seconds), 0, -1):
            draw(f"{label} {left // 60}:{left % 60:02d}")
            time.sleep(1)
        draw()

    print()
    print("  " + BOLD + PINK + "sniping" + RST + "  " + CYAN + ", ".join(kinds) + RST)
    extra = f" · rests {args.rest:g} min after every {burst} checks" if burst else ""
    print("  " + GREY + "ctrl+c to stop and go back to the menu" + extra + RST)
    print()
    draw()

    with HITS.open("a", encoding="utf-8") as hits, CHECKED.open("a", encoding="utf-8") as log:
        try:
            while kinds:
                if pending:
                    kind, name = pending
                    pending = None
                else:
                    kind = kinds[turn % len(kinds)]
                    turn += 1
                    name = makers[kind]()
                    if name is None:
                        kinds.remove(kind)
                        emit("  " + GREY + f"ran out of {kind} names" + RST)
                        continue

                status, detail = check(name)
                stamp = GREY + datetime.now().strftime("%H:%M:%S") + RST

                if status == "auth":
                    emit(f"  {stamp}  {RED}x {detail}, stopping{RST}")
                    break
                if status == "limited":
                    if not args.fixed:
                        learned = delay * 1.25
                        delay = min(max(delay * 1.5, delay + 0.5), 30.0)
                    if burst:
                        burst = max(15, int(burst * 0.7))
                    elif since_rest >= 30:  # learn: from now on rest a bit before the point that limited us
                        burst = int(since_rest * 0.8)
                    try:  # Discord may say how long to wait
                        wait_for = min(max(float(detail), 5.0), 900.0) + random.uniform(0.5, 1.2)  # Discord's time plus a little jitter
                    except ValueError:
                        wait_for = backoff
                    emit(f"  {stamp}  {YELLOW}!{RST} {YELLOW}rate limited, waiting {wait_for:.0f}s, "
                         f"slower pace ({delay:.1f}s)" + (f", shorter bursts ({burst})" if burst else "") + RST)
                    pending = (kind, name)
                    pause(wait_for, "rate limited, resuming in")
                    backoff = min(backoff * 2, 600)
                    since_rest = 0
                    continue
                if status == "error":
                    if detail != "network":
                        bad_run += 1
                        if bad_run >= 5:  # something's wrong; ease off instead of hammering
                            emit(f"  {stamp}  {YELLOW}!{RST} {YELLOW}lots of errors in a row, pausing 1 minute{RST}")
                            delay = max(delay, 2.0)
                            bad_run = 0
                            pause(60, "errors, resuming in")
                    tries[name] = tries.get(name, 0) + 1
                    if tries[name] < 3:
                        pending = (kind, name)
                    if not args.hits_only:
                        emit(f"  {stamp}  {YELLOW}?{RST} {YELLOW}{name:<20}{detail}{RST}")
                    time.sleep(10 if detail == "network" else delay)
                    continue

                backoff = 30
                bad_run = 0
                checked += 1
                since_rest += 1
                for key in stat_keys(kind, name, session.get("theme", "all")):
                    stat.setdefault(key, [0, 0])[0] += 1
                when = datetime.now().isoformat(timespec="seconds")
                log.write(f"{name}\t{status}\t{when}\n")
                log.flush()
                if kind == "verify":
                    if status == "free":
                        free += 1
                        emit(f"  {stamp}  {BOLD}{GREEN}✓ {name:<22}still free{RST}")
                    else:
                        emit(f"  {stamp}  {RED}✗ {name:<22}{status} now{RST}")
                elif status == "free":
                    sure = "yes"
                    if not args.no_verify:  # check once more before alerting, so one-off flukes don't ping you
                        time.sleep(max(1.0, delay))
                        again, _ = check(name)
                        sure = "yes" if again == "free" else ("no" if again == "taken" else "unsure")
                    if sure == "no":
                        log.write(f"{name}\ttaken\t{datetime.now().isoformat(timespec='seconds')}\n")
                        log.flush()
                        emit(f"  {stamp}  {YELLOW}~ {name:<22}false alarm, taken on recheck{RST}")
                    else:
                        tag = " (unconfirmed)" if sure == "unsure" else ""
                        sc = score_name(name)
                        for key in stat_keys(kind, name, session.get("theme", "all")):
                            stat[key][1] += 1
                        free += 1
                        found.append(name)
                        last_hit = name
                        session["hits"].append(name)
                        hits.write(f"{name}\t{kind}\t{when}\n")
                        hits.flush()
                        notify(f"★ **{name}** is free ({kind}){tag} · score {sc} ({tier(sc)}), claim it now: Settings > My Account > Username")
                        emit(f"  {stamp}  {BOLD}{GREEN}★ {name:<22}FREE{RST}  {GREY}({kind}){tag} · {RST}{BOLD}{sc}{RST} {GREY}{tier(sc)}{RST}{bell}")
                elif not args.hits_only:
                    emit(f"  {stamp}  {DIM}{GREY}- {name:<20}{status}{RST}")
                draw()
                if not args.fixed:
                    learned *= 0.995  # slowly forget the old limit and probe a little faster again
                    delay = max(args.min_delay, learned, delay * 0.97)
                time.sleep(delay + random.uniform(0.0, 0.3))
                if burst and since_rest >= burst:
                    emit(f"  {stamp}  {PURPLE}~{RST} {GREY}{since_rest} checked, resting {args.rest:g} min "
                         f"to stay under the limit{RST}")
                    pause(args.rest * 60, "resting")
                    since_rest = 0
        except KeyboardInterrupt:
            pass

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
    time.sleep(1.5)


PATTERNS = ("2l", "2c", "3l", "4l", "3c", "4c", "5l", "6l", "5c", "6c")


def load_token() -> str:
    """Token from DISCORD_TOKEN, token.txt, or a hidden prompt."""
    tok = os.environ.get("DISCORD_TOKEN", "").strip()
    where = "DISCORD_TOKEN variable" if tok else ""
    if not tok and TOKEN_FILE.exists():
        tok = TOKEN_FILE.read_text(encoding="utf-8-sig").strip()
        where = "token.txt"
    if not tok:
        try:
            print("  " + GREY + "tip: easier to put the token in token.txt next to this script" + RST)
            tok = input("  paste your discord token (shown on screen, not saved): ").strip()
        except (EOFError, KeyboardInterrupt):
            tok = ""
    tok = "".join(tok.split()).strip("\"'")  # drop any spaces/newlines inside, and quotes
    for prefix in ("Authorization:", "Bearer"):
        if tok.startswith(prefix):
            tok = tok[len(prefix):]
    if tok:
        dots = tok.count(".")
        print("  " + GREY + f"token loaded from {where or 'prompt'}: {len(tok)} characters, {dots} dots "
              + ("(looks right)" if len(tok) >= 50 and dots == 2 else "(looks WRONG: expected 2 dots and ~70 characters)")
              + RST)
    return tok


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
    ap.add_argument("--delay", type=float, default=3.0, help="starting seconds between checks (default 3)")
    ap.add_argument("--min-delay", type=float, default=2.0, help="fastest allowed pause (default 2, minimum 1)")
    ap.add_argument("--fixed", action="store_true", help="don't change speed automatically")
    ap.add_argument("--burst", type=int, default=0,
                    help="checks before an automatic rest (default 0 = it learns a safe number after the first rate limit)")
    ap.add_argument("--rest", type=float, default=2.0, help="minutes to rest between bursts (default 2)")
    ap.add_argument("--recheck-days", type=float, default=14.0,
                    help="recheck taken names older than this many days (default 14)")
    ap.add_argument("--hits-only", action="store_true", help="only print free names")
    ap.add_argument("--quiet", action="store_true", help="no beep when a name is found")
    args = ap.parse_args()
    if args.helper:
        print(wordlist_helper().replace(GREEN, "").replace(YELLOW, "").replace(RST, ""))
        return
    args.max_len = max(6, min(20, args.max_len))
    args.delay = max(1.0, args.delay)
    args.min_delay = max(1.0, min(args.min_delay, args.delay))
    args.burst = max(0, args.burst)
    args.rest = max(0.5, args.rest)

    if args.mode == "list" and not args.list:
        sys.exit("  x --mode list needs --list FILE")
    if args.list and not Path(args.list).is_file() and not (WORDLISTS / args.list).is_file():
        sys.exit(f"  x can't find {args.list}")

    AUTH["token"] = load_token()
    if not AUTH["token"]:
        sys.exit("  x no token. Set DISCORD_TOKEN, use token.txt, or paste it when asked.")
    print("  " + YELLOW + "note: automating a user account breaks Discord's ToS. Use an alt, keep it slow." + RST)
    HOOK["url"] = load_webhook(args.webhook)
    if HOOK["url"]:
        print("  " + GREY + "webhook alerts: on" + RST)

    extra_words: list[str] = []
    if args.wordfile:
        path = Path(args.wordfile)
        if not path.exists():
            sys.exit(f"  x can't find {args.wordfile}")
        extra_words = [w for w in (ln.strip().lower() for ln in path.read_text(encoding="utf-8").splitlines()) if w]

    session = {"checked": 0, "hits": [], "runs": 0, "theme": args.theme, "recheck_days": args.recheck_days}

    # --mode or --patterns given: run once and exit. Otherwise: menu, and back to it after every stop.
    if args.list:
        lp = Path(args.list) if Path(args.list).is_file() else WORDLISTS / args.list
        session["list"] = {"path": str(lp), "min": args.list_min, "max": args.list_max, "order": args.list_order}

    if "--mode" in sys.argv or "--patterns" in sys.argv or args.list:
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
