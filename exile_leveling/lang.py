"""Language constants, 1:1 from Exile-UI data/english/UI.txt and client.txt.

The guide logic compares against these strings (like Lang_Trans in the original).
"""

# UI.txt
MS_LEVELING_TRACKER = "act-tracker"          # ms_leveling tracker
GEARREADY = "gear rdy"                       # lvltracker_gearready
ENDREACHED = "can't go further"              # lvltracker_endreached
FASTFORWARDERROR = "current location is not\nincluded in any remaining step"
EXP = "lvl-diff:"                            # lvltracker_exp
ITEMBUY = "buy items"                        # lvltracker_itembuy
GEMREWARD = "take:"                          # lvltracker_gemreward
GEMBUY = "buy gems"                          # lvltracker_gembuy (1)
GEMBUY2 = "(hold omni-key)"                  # lvltracker_gembuy (2)
RECOMMENDED = ["recommended level:", "farm level:"]  # lvltracker_recommended
FORMAT_KILL = "kill"                         # lvltracker_format_kill
FORMAT_ACT = "a"                             # lvltracker_format_act
FORMAT_EPILOGUE = "epilogue"                 # lvltracker_format_epilogue
FORMAT_OPTIONAL = "optional:"                # lvltracker_format_optional
FORMAT_LEAGUE = "leaguestart:"               # lvltracker_format_league
FORMAT_TWINK = "twinkrun:"                   # lvltracker_format_twink
GLOBAL_COLON = ":"                           # global_colon
GLOBAL_ACT = "act"

# client.txt (log pattern)
LOG_LEVEL = "is now level"                   # log_level
LOG_ACT = "act"                              # log_act
SYSTEM_PARENTHESIS = ("(", ")")              # system_parenthesis "(#)"

# quest names (client.txt)
QUEST_LILLY = "lilly"
QUEST_TARKLEIGH = "tarkleigh"
QUEST_FIXTURE = "a fixture of fate"
QUEST_MERCY = "mercy mission"
QUEST_FALLEN = "fallen from grace"
QUEST_BREAKING = "breaking some eggs"

# act names like vars.leveltracker.acts (PoE1): "a1".."a10", 11 = "epilogue"
ACTS = [FORMAT_ACT + str(i) for i in range(1, 11)] + [FORMAT_EPILOGUE]
ACTS_DICT = {i + 1: name for i, name in enumerate(ACTS)}

BANDITS = ["none", "alira", "kraityn", "oak"]

# starter gems per class (Init_leveltracker)
STARTER_GEMS = {
    "witch": ["fireball", "arcane surge"],
    "shadow": ["viper strike", "chance to poison"],
    "ranger": ["burning arrow", "momentum"],
    "duelist": ["double strike", "chance to bleed"],
    "marauder": ["heavy strike", "ruthless"],
    "templar": ["holy strike", "hallow"],
    "scion": ["spectral throw", "prismatic burst"],
}

STAT_COLORS = ["D81C1C", "00BF40", "0077FF"]         # str/dex/int (Leveltracker_Load)
STAT_COLORS_POB = ["d81c1c", "00bf40", "0077FF", "White"]
