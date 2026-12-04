import pytest

from voc.nlp.emoji_lex import is_emoji_only
from voc.nlp.intent import classify_intent
from voc.nlp.language import detect_language
from voc.nlp.sentiment import lexicon_sentiment
from voc.nlp.spam import is_spam
from voc.security.privacy import mask_pii


@pytest.mark.parametrize("text,lang", [
    ("👌👌😍😍😙😙💖💖", "emoji"),
    ("Waha pyara pyarA bachcha kaha ghumne ja rahe ho", "hi-Latn"),
    ("The food was great and the staff were polite", "en"),
    ("खाना बहुत स्वादिष्ट था", "hi"),
])
def test_language(text, lang):
    assert detect_language(text)[0] == lang


@pytest.mark.parametrize("text,label", [
    ("👌👌😍😍😙😙💖💖", "positive"),          # emoji-only still gets a sentiment (F016)
    ("❤️❤️😍", "positive"),
    ("Paneer was so mazedaar", "positive"),
    ("khana accha nahi tha", "negative"),      # Hindi negation after the word
    ("not good at all", "negative"),
    ("staff ne dhyan nahi diya, bura experience", "negative"),
    ("Waiter was rude 😡", "negative"),
    ("बहुत स्वादिष्ट खाना", "positive"),
    ("Buaji Rishikesh aaye hue hain", "neutral"),
])
def test_sentiment(text, label):
    assert lexicon_sentiment(text).label == label


def test_intent():
    assert classify_intent("Kya aap Sunday ko open ho?", "neutral", 0) == "question"
    assert classify_intent("Please add more vegan options", "neutral", 0) == "suggestion"
    assert classify_intent("Food came cold, never again", "negative", -0.8) == "pain_point"
    assert classify_intent("Waha pyara bachcha kaha ghumne ja rahe ho", "positive", 0.6) == "question"


def test_spam_and_emoji():
    assert is_spam("Giveaway!! follow me for free followers")
    assert is_spam("@a @b")
    assert not is_spam("@someone Buaji Rishikesh aaye hue hain")
    assert is_emoji_only("❤️❤️😍") and not is_emoji_only("nice ❤️")


def test_pii_mask():
    out = mask_pii("call me on +91 98765 43210 or a.b@x.com @handle")
    assert "98765" not in out and "a.b@x.com" not in out and "@handle" not in out
