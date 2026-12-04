"""Multilingual sentiment & intent lexicons: English, Hinglish (romanised Hindi) and Devanagari.

Scores are -1..1. Hinglish spelling variants are normalised by `normalise_hinglish` first.
Extend these from analyst feedback (M10) - they are the cheapest way to add client slang.
"""
POSITIVE = {
    # English
    "good": .6, "great": .8, "excellent": .9, "amazing": .9, "awesome": .9, "love": .9, "loved": .9,
    "lovely": .8, "nice": .6, "best": .8, "tasty": .7, "delicious": .9, "yummy": .8, "fresh": .5,
    "polite": .6, "friendly": .6, "helpful": .6, "quick": .5, "fast": .4, "clean": .5, "cozy": .5,
    "worth": .5, "recommend": .7, "recommended": .7, "perfect": .9, "beautiful": .8, "cute": .7,
    "happy": .7, "superb": .9, "fantastic": .9, "wonderful": .9, "courteous": .6, "affordable": .5,
    "thanks": .4, "thank": .4, "on time": .5, "value for money": .7, "must try": .8, "wow": .7,
    "enjoyed": .7, "hot": .2, "crispy": .5, "generous": .6, "fabulous": .9, "awsome": .8, "gud": .5,
    # Hinglish
    "accha": .6, "acha": .6, "achha": .6, "badhiya": .8, "badiya": .8, "mast": .8, "zabardast": .9,
    "jabardast": .9, "shandar": .9, "shaandaar": .9, "mazedaar": .9, "mazedar": .9, "swaad": .3,
    "swadisht": .9, "pyara": .8, "pyari": .8, "pyaara": .8, "sundar": .8, "khush": .7, "sasta": .3,
    "paisa vasool": .8, "paisa wasool": .8, "kamaal": .8, "kamal": .6, "behtareen": .9, "lajawab": .9,
    "jaldi": .3, "saaf": .5, "maza": .7, "mazaa": .7, "dil khush": .9, "ekdum": .2, "waah": .7, "waha": .5,
    "wah": .7, "badhia": .8, "shukriya": .5, "dhanyavaad": .5,
    # Devanagari
    "अच्छा": .6, "बढ़िया": .8, "शानदार": .9, "स्वादिष्ट": .9, "मज़ेदार": .9, "मजेदार": .9, "सुंदर": .8,
    "धन्यवाद": .5, "प्यारा": .8, "बहुत अच्छा": .8,
}
NEGATIVE = {
    # English
    "bad": -.7, "worst": -.95, "terrible": -.9, "horrible": -.9, "awful": -.9, "poor": -.6, "rude": -.8,
    "slow": -.5, "late": -.5, "cold": -.4, "stale": -.8, "bland": -.6, "dirty": -.8, "expensive": -.5,
    "overpriced": -.7, "costly": -.4, "disappointed": -.8, "disappointing": -.8, "never again": -.9,
    "waste": -.8, "pathetic": -.9, "disgusting": -.95, "hate": -.9, "spilled": -.6, "noisy": -.4,
    "tasteless": -.7, "oily": -.4, "small": -.2, "wrong": -.5, "missing": -.5, "delay": -.5,
    "delayed": -.5, "angry": -.7, "unhygienic": -.9, "hair": -.6, "cockroach": -.95, "refund": -.4,
    "complaint": -.6, "issue": -.4, "problem": -.5, "not worth": -.7, "sick": -.7, "raw": -.4,
    "burnt": -.6, "soggy": -.6, "ignored": -.6, "unprofessional": -.7, "cheated": -.9, "scam": -.9,
    "waited": -.4, "careless": -.6, "smell": -.5, "smelly": -.7, "worse": -.7,
    # Hinglish
    "bekar": -.8, "bekaar": -.8, "bakwas": -.9, "bakwaas": -.9, "ganda": -.8, "gandi": -.8, "gande": -.8,
    "kharab": -.8, "kharaab": -.8, "mehenga": -.5, "mehnga": -.5, "mehngi": -.5, "badtameez": -.9,
    "der": -.4, "thanda": -.4, "bura": -.7, "buri": -.7, "faltu": -.7, "ghatiya": -.9, "bewakoof": -.7,
    "kam": -.3, "nikamma": -.8, "intezaar": -.3, "pareshan": -.6, "pareshaan": -.6, "dhokha": -.9,
    "berukhi": -.6, "besura": -.4, "besvaad": -.7, "beswaad": -.7, "bekar hai": -.8,
    # Devanagari
    "बुरा": -.7, "बेकार": -.8, "गंदा": -.8, "खराब": -.8, "ख़राब": -.8, "महंगा": -.5, "बेस्वाद": -.7,
    "बदतमीज़": -.9, "देर": -.4, "घटिया": -.9,
}
NEGATORS = {"not", "no", "never", "nahi", "nahin", "nai", "na", "mat", "nhi", "didn't", "didnt", "don't",
            "dont", "isn't", "isnt", "wasn't", "wasnt", "nahee", "नहीं", "ना", "न"}
INTENSIFIERS = {"very": 1.4, "so": 1.3, "really": 1.3, "too": 1.3, "extremely": 1.6, "bahut": 1.4,
                "bohot": 1.4, "bahot": 1.4, "boht": 1.4, "ekdum": 1.4, "bilkul": 1.3, "itna": 1.3,
                "zyada": 1.3, "jyada": 1.3, "बहुत": 1.4, "super": 1.3, "most": 1.2}

# Romanised Hindi function words: used to detect Hinglish.
HINGLISH_MARKERS = {
    "hai", "hain", "ho", "tha", "thi", "ka", "ki", "ke", "ko", "se", "me", "mein", "main", "hum",
    "aap", "ap", "tum", "kya", "kab", "kaise", "kaisa", "kyu", "kyun", "kaha", "kahan", "kaun", "kitna",
    "bahut", "bohot", "bahot", "nahi", "nahin", "accha", "acha", "achha", "yaar", "bhai", "ji", "aur",
    "lekin", "par", "pe", "wala", "wali", "raha", "rahe", "rahi", "gaya", "gayi", "kar", "karo", "karna",
    "hua", "hue", "hui", "abhi", "sab", "kuch", "bhi", "toh", "to", "ja", "jaa", "aaye", "aaya", "khana",
    "thoda", "zyada", "jyada", "mast", "ekdum", "bilkul", "matlab", "wahi", "yeh", "ye", "woh", "wo",
    "dekho", "chahiye", "liye", "kyunki", "phir", "fir", "bachcha", "bacha", "ghumne", "buaji", "mazedaar",
    "swaad", "ganda", "mehenga", "sasta", "der", "jaldi", "kam", "pyara", "pyari", "waha", "wah",
}
ENGLISH_MARKERS = {
    "the", "is", "was", "and", "a", "an", "to", "of", "in", "it", "for", "on", "with", "this", "that",
    "very", "but", "not", "are", "were", "be", "food", "service", "staff", "place", "good", "great",
    "bad", "we", "i", "my", "our", "you", "your", "they", "had", "have", "has", "at", "so", "too",
}
QUESTION_WORDS = {"what", "when", "where", "why", "how", "which", "who", "can", "could", "do", "does", "is",
                  "kya", "kab", "kaise", "kyu", "kyun", "kaha", "kahan", "kaun", "kitna", "kitne", "kidhar",
                  "क्या", "कब", "कैसे", "कहाँ", "क्यों"}
SUGGESTION_MARKERS = ("should", "please add", "pls add", "plz add", "kindly", "suggest", "would be nice",
                      "would be great", "wish", "need more", "chahiye", "karna chahiye", "add more",
                      "please start", "please open", "improve", "consider", "better if", "hona chahiye")
PROBLEM_MARKERS = ("cold", "late", "rude", "dirty", "stale", "wrong", "missing", "hair", "cockroach",
                   "refund", "complaint", "never again", "worst", "ganda", "kharab", "badtameez", "der",
                   "waited", "delay", "spilled", "overpriced", "issue", "problem", "sick", "bakwas", "bekar")

HINGLISH_VARIANTS = {
    "pyaara": "pyara", "pyarA": "pyara", "achha": "accha", "acha": "accha", "bohot": "bahut", "bahot": "bahut",
    "boht": "bahut", "mazedar": "mazedaar", "mehnga": "mehenga", "bekaar": "bekar", "bakwaas": "bakwas",
    "kahan": "kaha", "nahin": "nahi", "nhi": "nahi", "nai": "nahi", "swad": "swaad", "kharaab": "kharab",
    "jabardast": "zabardast", "badiya": "badhiya", "badhia": "badhiya", "shaandaar": "shandar",
    "pareshaan": "pareshan", "paisa wasool": "paisa vasool",
}
