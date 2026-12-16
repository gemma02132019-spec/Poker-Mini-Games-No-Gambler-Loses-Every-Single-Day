import random

RANK_ORDER = {
    "3": 3, "4": 4, "5": 5, "6": 6, "7": 7, "8": 8, "9": 9,
    "10": 10, "J": 11, "Q": 12, "K": 13, "A": 14, "2": 15,
}
SUIT_ORDER = {"♣": 0, "♦": 1, "♥": 2, "♠": 3}


def card_power(card):
    return RANK_ORDER[card["rank"]] * 4 + SUIT_ORDER[card["suit"]]


def sort_cards(cards):
    return sorted(cards, key=card_power)


def classify_play(cards):
    if not cards:
        return None
    s = sort_cards(cards)
    if len(s) == 1:
        return ("single", card_power(s[0]))
    if len(s) == 2 and s[0]["rank"] == s[1]["rank"]:
        return ("pair", card_power(s[1]))
    return None


def can_beat(play_cards, current_table_play):
    info = classify_play(play_cards)
    if not info:
        return False, "目前僅支援出「單張」或「對子」。"
    if not current_table_play:
        return True, "合法出牌"
    t_type, t_power = current_table_play
    p_type, p_power = info
    if p_type != t_type:
        return False, f"牌型不符（牌桌目前為 {t_type}）。"
    if p_power <= t_power:
        return False, "牌力必須大於目前牌桌上的牌！"
    return True, "合法壓牌"


def new_big_two_round(bet):
    deck = [{"suit": s, "rank": r} for r in RANK_ORDER for s in SUIT_ORDER]
    random.shuffle(deck)
    hands = [sort_cards(deck[i * 13 : (i + 1) * 13]) for i in range(4)]

    club_3_power = card_power({"suit": "♣", "rank": "3"})
    starter = 0
    for idx, h in enumerate(hands):
        if any(card_power(c) == club_3_power for c in h):
            starter = idx
            break

    return {
        "bet": bet,
        "hands": hands,
        "turn": starter,
        "table_play": None,
        "last_cards": [],
        "last_actor": None,
        "passes_in_row": 0,
        "finished": False,
        "winner": None,
        "log": f"新局開始！持有 ♣3 的「{'玩家' if starter == 0 else f'電腦{starter}'}」先出。",
    }


def ai_choose_play(hand, table_play):
    if not hand:
        return None
    if not table_play:
        return [hand[0]]

    t_type, t_power = table_play
    if t_type == "single":
        for c in hand:
            if card_power(c) > t_power:
                return [c]
        return None
    elif t_type == "pair":
        for i in range(len(hand) - 1):
            if hand[i]["rank"] == hand[i + 1]["rank"]:
                pair = [hand[i], hand[i + 1]]
                if card_power(pair[1]) > t_power:
                    return pair
        return None
    return None


def step_big_two_until_player(state):
    while not state["finished"] and state["turn"] != 0:
        ai_idx = state["turn"]
        hand = state["hands"][ai_idx]

        if state["passes_in_row"] >= 3:
            state["table_play"] = None
            state["passes_in_row"] = 0

        chosen = ai_choose_play(hand, state["table_play"])
        if chosen:
            chosen_ids = {(c["suit"], c["rank"]) for c in chosen}
            state["hands"][ai_idx] = [
                c for c in hand if (c["suit"], c["rank"]) not in chosen_ids
            ]
            state["table_play"] = classify_play(chosen)
            state["last_cards"] = chosen
            state["last_actor"] = f"電腦{ai_idx}"
            state["passes_in_row"] = 0
            state["log"] = f"電腦{ai_idx} 出牌：{' '.join(c['rank']+c['suit'] for c in chosen)}"

            if len(state["hands"][ai_idx]) == 0:
                state["finished"] = True
                state["winner"] = ai_idx
                state["log"] += f" —— 電腦{ai_idx} 率先出完手牌獲勝！"
                return
        else:
            state["passes_in_row"] += 1
            state["log"] = f"電腦{ai_idx} 選擇 PASS。"
            if state["passes_in_row"] >= 3:
                state["table_play"] = None

        state["turn"] = (state["turn"] + 1) % 4

    if not state["finished"] and state["turn"] == 0 and state["passes_in_row"] >= 3:
        state["table_play"] = None
        state["passes_in_row"] = 0