import pytest

from vanta_demo.fastpath.intents import load_aliases
from vanta_demo.fastpath.router import route

A = load_aliases()

CASES = [
    # D1
    ("Open my courses folder.", "open_folder", {"alias": "courses"}),
    ("Hey Jarvis, open my courses folder", "open_folder", {"alias": "courses"}),
    ("courses wala folder kholo", "open_folder", {"alias": "courses"}),
    ("Open the downloads folder", "open_folder", {"alias": "downloads"}),
    # D2
    ("Set speaker volume to 3%.", "set_volume", {"device": "speaker", "percent": 3}),
    ("Set the speakers volume to three percent", "set_volume", {"device": "speaker", "percent": 3}),
    ("speaker ka volume 3 percent kar do", "set_volume", {"device": "speaker", "percent": 3}),
    ("Set headset volume to 40 percent", "set_volume", {"device": "headset", "percent": 40}),
    ("Set the volume of the speaker to 25", "set_volume", {"device": "speaker", "percent": 25}),
    # D3
    ("Open VS Code with the scrapers project.", "open_vscode", {"project": "scrapers"}),
    ("Open VS Code with the scrapers project I was recently working on", "open_vscode", {"project": "scrapers"}),
    ("Open the scrapers project in VS Code", "open_vscode", {"project": "scrapers"}),
    # focus
    ("Switch to VS Code.", "focus_window", {"app": "vs code"}),
    ("Go to Comet", "focus_window", {"app": "comet"}),
    # D6
    ("Type this into Claude Code: add retry logic to the scraper.", "dictate",
     {"target": "claude code", "text": "add retry logic to the scraper."}),
    ("Type this into Claude Code, add retry logic to the scraper", "dictate",
     {"target": "claude code", "text": "add retry logic to the scraper"}),
    ("Type this into claude code add retry logic to the scraper", "dictate",
     {"target": "claude code", "text": "add retry logic to the scraper"}),
    # agent path (D4, D5 and anything open-ended)
    ("Play lofi music on YouTube in Comet", "agent", None),
    ("Set the YouTube volume to 50%", "agent", None),
    ("Summarise this page", "agent", None),
]


@pytest.mark.parametrize("text,intent,slots", CASES)
def test_route(text, intent, slots):
    r = route(text, A)
    assert r.intent == intent, (text, r)
    if slots:
        for k, v in slots.items():
            assert r.slots.get(k) == v, (text, k, r.slots)
