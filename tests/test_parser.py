from userinfobot.parser import TargetKind, parse_text_target


def test_parse_numeric_user_id():
    query = parse_text_target("check 8265364068 now")

    assert query.kind is TargetKind.USER_ID
    assert query.value == 8265364068


def test_parse_username():
    query = parse_text_target("@its_Xyron")

    assert query.kind is TargetKind.USERNAME
    assert query.value == "its_Xyron"


def test_parse_tme_link():
    query = parse_text_target("https://t.me/its_Xyron")

    assert query.kind is TargetKind.USERNAME
    assert query.value == "its_Xyron"


def test_unknown_text_does_not_become_self():
    query = parse_text_target("hello bro")

    assert query.kind is TargetKind.UNKNOWN
    assert query.value is None
