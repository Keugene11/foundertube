"""Founders for the 'Founders Up Close' feed: searched on YouTube by extra.py, and matched in titles by build.py."""
import re

PEOPLE = [
    "Elon Musk", "Jeff Bezos", "Mark Zuckerberg", "Bill Gates", "Paul Allen", "Steve Jobs", "Steve Wozniak", "Larry Page",
    "Sergey Brin", "Jensen Huang", "Sam Altman", "Greg Brockman", "Ilya Sutskever", "Dario Amodei", "Daniela Amodei",
    "Brian Chesky", "Joe Gebbia", "Nathan Blecharczyk", "Travis Kalanick", "Garrett Camp", "Patrick Collison",
    "John Collison", "Jack Dorsey", "Evan Williams", "Biz Stone", "Reid Hoffman", "Peter Thiel", "Max Levchin",
    "Drew Houston", "Arash Ferdowsi", "Stewart Butterfield", "Daniel Ek", "Martin Lorentzon", "Evan Spiegel",
    "Bobby Murphy", "Kevin Systrom", "Mike Krieger", "Jan Koum", "Brian Acton", "Tony Xu", "Apoorva Mehta", "Vlad Tenev",
    "Baiju Bhatt", "Brian Armstrong", "Fred Ehrsam", "Vitalik Buterin", "Changpeng Zhao", "Tobi Lutke", "Marc Benioff",
    "Larry Ellison", "Michael Dell", "Reed Hastings", "Marc Randolph", "Jack Ma", "Pony Ma", "Zhang Yiming",
    "Ren Zhengfei", "Masayoshi Son", "Eric Yuan", "Melanie Perkins", "Cliff Obrecht", "Whitney Wolfe Herd",
    "Sara Blakely", "Dylan Field", "Evan Wallace", "Ivan Zhao", "Alexandr Wang", "Lucy Guo", "Michael Truell",
    "Aman Sanger", "Amjad Masad", "Guillermo Rauch", "Arthur Mensch", "Aravind Srinivas", "Mustafa Suleyman",
    "Demis Hassabis", "Palmer Luckey", "Alex Karp", "Joe Lonsdale", "Ben Silbermann", "Evan Sharp", "Steve Huffman",
    "Alexis Ohanian", "Chad Hurley", "Steve Chen", "Jawed Karim", "Niklas Zennstrom", "Janus Friis", "Pierre Omidyar",
    "Jerry Yang", "David Filo", "Jessica Livingston", "Paul Graham", "Rahul Vohra", "Logan Green", "John Zimmer",
    "Ryan Petersen", "Emmett Shear", "Justin Kan", "Mira Murati",
    # added by request
    "Roy Lee Cluely", "Ben Horowitz", "Martin Shkreli", "Scott Wu Cognition", "Marc Andreessen", "Steve Ballmer",
]
ANGLES = ["interview", "early interview", "day in the life", "behind the scenes", "documentary", "talk"]

# title matcher: every full name (search-only qualifiers like "Cluely" dropped), plus unambiguous surnames/nicknames
_names = [re.sub(r" (Cluely|Cognition)$", "", p) for p in PEOPLE]
_extra = ["musk", "zuckerberg", "zuck", "bezos", "wozniak", "woz", "ballmer", "chesky", "kalanick", "amodei", "shkreli",
          "blecharczyk", "sutskever", "levchin", "benioff", "lütke", "hassabis", "andreessen", "ohanian", "omidyar"]
FOUNDER_RX = re.compile(r"\b(" + "|".join(re.escape(n.lower()) for n in _names + _extra) + r")\b", re.I)
