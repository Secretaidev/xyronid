from userinfobot.keyboards import apply_button_styles, inline_button, inline_keyboard, main_menu, user_info_actions, users_page_menu


def test_inline_button_has_style():
    button = inline_button("Open", callback_data="open", style="success")

    assert button["style"] == "success"
    assert button["callback_data"] == "open"


def test_copy_button_uses_copy_text_not_callback():
    button = inline_button("Copy", copy_text=8265364068, style="primary")

    assert button["copy_text"] == {"text": "8265364068"}
    assert "callback_data" not in button


def test_keyboard_payload_is_raw_bot_api_shape():
    markup = inline_keyboard([[inline_button("Close", callback_data="close", style="danger")]])

    assert markup == {"inline_keyboard": [[{"text": "Close", "style": "danger", "callback_data": "close"}]]}


def test_main_menu_has_official_user_picker():
    markup = main_menu()

    picker = markup["keyboard"][1][0]
    assert picker["text"] == "Pick User"
    assert picker["style"] == "success"
    assert picker["request_users"]["request_username"] is True


def test_apply_button_styles_maps_roles():
    markup = inline_keyboard(
        [
            [inline_button("Copy ID", copy_text=123, style="primary")],
            [inline_button("Back", callback_data="back", style="danger")],
            [inline_button("Open", callback_data="open", style="primary")],
        ]
    )

    themed = apply_button_styles(markup, {"copy": "success", "back": "primary", "primary": "danger"})

    assert themed["inline_keyboard"][0][0]["style"] == "success"
    assert themed["inline_keyboard"][1][0]["style"] == "primary"
    assert themed["inline_keyboard"][2][0]["style"] == "danger"


def test_chat_id_does_not_get_user_profile_link():
    markup = user_info_actions(-1001234567890, "channelname")

    first_row = markup["inline_keyboard"][0]
    assert first_row == [{"text": "Copy ID", "style": "primary", "copy_text": {"text": "-1001234567890"}}]


def test_users_page_menu_has_pagination_and_export():
    markup = users_page_menu(page=1, total=35, per_page=10)

    first_row = markup["inline_keyboard"][0]
    assert first_row[0]["callback_data"] == "owner:users:page:0"
    assert first_row[1]["callback_data"] == "owner:users:page:2"
    assert markup["inline_keyboard"][1][0]["callback_data"] == "owner:export"
