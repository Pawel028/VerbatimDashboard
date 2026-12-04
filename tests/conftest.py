import os

import pytest


@pytest.fixture()
def engine(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/test.db")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    from voc.storage.db import get_engine, init_db
    get_engine.cache_clear()
    eng = init_db(get_engine(os.environ["DATABASE_URL"]))
    yield eng
    get_engine.cache_clear()


SAMPLE_CSV = """﻿platform,post_id,comment_id,parent_id,created_at,text,rating,reply_text
instagram,17870693984829357,17870204807832746,,2023-03-31T18:18:02+0000,👌👌😍😍😙😙💖💖,,
instagram,18353814541005655,17870103629866803,,2023-03-27T14:57:43+0000,❤️❤️😍,,
instagram,18353814541005655,18322051708073060,,2023-03-27T11:33:46+0000,Waha pyara pyarA bachcha kaha ghumne ja rahe ho,,
instagram,18353814541005655,17986806769810987,18322051708073060,2023-03-27T14:07:42+0000,'@someone Buaji Rishikesh aaye hue hain,,
"""


@pytest.fixture()
def sample_csvs(tmp_path):
    # Same shape as the starter output; two identical files to test de-duplication.
    for name in ("comments_1.csv", "comments_2.csv"):
        (tmp_path / name).write_text(SAMPLE_CSV, encoding="utf-8")
    return str(tmp_path / "comments_*.csv")
