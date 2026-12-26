"""Names of well-known games, films and brands. Where anyone can upload, a free license on something named after one says nothing about the design:
that isn't the uploader's to give away. This only makes the tool say so; the user decides."""
import re

# Names that hardly mean anything else.
_SURE = """half[- ]?life|hl2|gordon freeman|black mesa|counter[- ]?strike|cs[: ]?go|cs2|csgo|team fortress|tf2|left 4 dead|l4d2?|gmod|garry'?s mod|pubg|playerunknown|fortnite|call of duty|warzone|battlefield [0-9v]+
s\\.t\\.a\\.l\\.k\\.e\\.r\\.?|fallout (?:[1-4]|76|new vegas)|new vegas|vault ?boy|nuka[- ]?cola|skyrim|morrowind|elder scrolls|dark souls|elden ring|bloodborne|witcher 3|geralt|cyberpunk 2077|gta ?(?:[3-6]|iv|v|vi|san andreas|vice city)|grand theft auto
amnesia the dark descent|killing floor|kf2|castlevania|slender ?man|slendytubb(?:y|ies)|minecraft|roblox|among us|terraria|stardew valley|hollow knight|undertale|deltarune|cuphead|five nights at freddy'?s|fnaf|freddy fazbear|poppy playtime|huggy wuggy|bendy and the ink|baldi'?s basics|skibidi
super mario|mario (?:kart|bros\\.?|party|64|odyssey)|luigi|yoshi|bowser|princess peach|goomba|koopa|nintendo|pok[eé]mon|pikachu|charizard|bulbasaur|squirtle|charmander|eevee|mewtwo|pok[eé] ?ball|legend of zelda|hyrule|ganon(?:dorf)?|master sword|triforce|kirby|donkey kong|metroid|samus|splatoon|animal crossing|tom nook
sonic the hedgehog|knuckles the echidna|crash bandicoot|spyro|pac[- ]?man|mega ?man|street fighter|chun[- ]?li|mortal kombat|tekken|resident evil|silent hill|pyramid head|metal gear solid|solid snake|final fantasy|sephiroth|chocobo|kingdom hearts|tomb raider|lara croft|god of war|kratos|uncharted 4|last of us|halo (?:infinite|reach|wars|combat|[2-5])|master chief|gears of war|doom ?(?:guy|slayer|marine|eternal)|doomguy|cacodemon|quake (?:champions|iii|3|2)|overwatch|d\\.?va|tracer overwatch|league of legends|dota ?2?|valorant|apex legends|genshin|warcraft|world of warcraft|starcraft|diablo (?:ii|iii|iv|[2-4])|borderlands|claptrap|bioshock|big daddy bioshock|dead space|mass effect|assassin'?s creed|warhammer 40[k,0]*|titanfall|portal gun|companion cube|glados|plants vs\\.? zombies|angry birds|subway surfers|rust game|destiny 2
star wars|light ?saber|darth|stormtrooper|mandalorian|baby yoda|yoda|grogu|r2[- ]?d2|c-?3po|bb-?8|x-?wing|tie[- ]fighter|millen+ium falcon|death star|star trek|starship enterprise|lord of the rings|lotr|gandalf|gollum|sauron|hobbiton|harry potter|hogwarts|dumbledore|voldemort|game of thrones
marvel|avengers|iron ?man|spider-?man|captain america|thanos|deadpool|x-?men|venom marvel|batman|batmobile|superman|wonder woman|harley quinn|dc comics|optimus prime|bumblebee transformer|megatron|ghostbusters|jurassic (?:park|world)|terminator t-?\\d+|t-?800|xenomorph|alien vs\\.? predator|godzilla|king kong|john wick|mad max|walking dead|stranger things|demogorgon|squid game|rick and morty
sponge ?bob|patrick star|squidward|bikini bottom|simpsons?|homer simpson|south park|family guy|futurama|scooby[- ]?doo|tom and jerry|looney tunes|bugs bunny|mickey mouse|minnie mouse|donald duck|disney|pixar|shrek|minions?(?: despicable)|despicable me|toy story|buzz lightyear|elsa frozen|lightning mcqueen|peppa pig|paw patrol|teletubb(?:y|ies)|hello kitty|totoro|naruto|sasuke|dragon ?ball|goku|vegeta|one piece luffy|sailor moon|hatsune miku|evangelion|gundam|my little pony|teenage mutant ninja|ninja turtles?|lego|barbie|hot wheels|nerf gun"""
_NAMES = re.compile(rf"(?<![a-z0-9])(?:{'|'.join(_SURE.splitlines())})(?![a-z0-9])(?![- ]?(?:like|style|styled|inspired|type)\b)", re.I)  # "Metroid-like" is only a kind of game
_FAN = re.compile(r"(?<![a-z])(?:fan[- ]?art|fan[- ]?made|from the (?:video ?)?(?:game|movie|film|series|anime)|video ?game character)(?![a-z])", re.I)


# Free for real: their makers gave the art away. But players can know it from the game it was made for.
_GAMES = (("Glitch", re.compile(r"glitchthegame|tiny ?speck|(?<![a-z])glitch[- ](?:assets|achievements|alpine|avatar|background assets|firebog|food|furniture|groddle|ilmenskie|inhabitants|ix|misc)(?![a-z])|from glitch(?![a-z])", re.I)),
          ("Duelyst", re.compile(r"(?<![a-z])duelyst(?![a-z])", re.I)))


def released(asset):
    """The released game this art was made for and given away from, "" when none is known."""
    text = f"{asset.id} | {asset.title} | {asset.pack} | {asset.author}".replace("_", " ")
    return next((game for game, names in _GAMES if names.search(text)), "")


# The tune of a cover belongs to whoever wrote it, whatever the one who plays it allows.
_COVER = re.compile(r"\((?:[^)]* )?covers?\)|(?<![a-z])(?:(?:nes|snes|chiptune|8[- ]?bit|16[- ]?bit|metal|rock|piano|guitar|synth(?:wave)?) covers?|cover (?:of|version)|tribute to|(?<=\d )tribute)(?![a-z])", re.I)


def cover(asset):
    """Whether a piece of music says it plays someone else's tune."""
    return asset.kind == "audio" and bool(_COVER.search(asset.title.replace("_", " ")))


def named(asset):
    """The known name an uploader gave a piece, "" when there is none. A model's tags count too; those of a picture or a sound mostly say what it is good for."""
    text = f"{asset.title} | {asset.tags if asset.kind == 'model' else ''}".replace("_", " ")
    if m := _NAMES.search(text):
        return " ".join(m[0].split())
    return "fan art" if _FAN.search(text) else ""
