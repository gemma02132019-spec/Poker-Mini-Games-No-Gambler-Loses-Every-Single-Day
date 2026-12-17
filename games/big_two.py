from collections import Counter
from itertools import combinations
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
    """支援 single(單張)、pair(對子)、straight(順子5)、full_house(葫蘆5)、four_kind(鐵支5)。"""
    if not cards:
        return None
    s = sort_cards(cards)
    n = len(s)
    if n == 1:
        return ("single", card_power(s[0]))
    if n == 2 and s[0]["rank"] == s[1]["rank"]:
        return ("pair", card_power(s[1]))
    if n == 5:
        counts = Counter(c["rank"] for c in s)
        freq = sorted(counts.values())
        if freq == [1, 4]:
            quad_rank = [r for r, cnt in counts.items() if cnt == 4][0]
            return ("four_kind", RANK_ORDER[quad_rank] * 10)
        if freq == [2, 3]:
            tri_rank = [r for r, cnt in counts.items() if cnt == 3][0]
            return ("full_house", RANK_ORDER[tri_rank] * 10)
        ranks_val = sorted(RANK_ORDER[c["rank"]] for c in s)
        if len(set(ranks_val)) == 5 and ranks_val[-1] - ranks_val[0] == 4 and 15 not in ranks_val:
            return ("straight", card_power(s[-1]))
    return None


def get_play_type_label(p_type):
    labels = {
        "single": "單張",
        "pair": "對子",
        "straight": "順子",
        "full_house": "葫蘆",
        "four_kind": "鐵支",
    }
    return labels.get(p_type, "牌型")


def can_beat(play_cards, current_table_play):
    info = classify_play(play_cards)
    if not info:
        return False, "不合法牌型（支援：單張、對子、順子5張、葫蘆、鐵支）。"
    if not current_table_play:
        return True, "合法出牌"
    t_type, t_power = current_table_play
    p_type, p_power = info
    if p_type == "four_kind" and t_type != "four_kind":
        return True, "鐵支壓制！"
    if p_type != t_type:
        return False, f"牌型不符（目前牌桌為 {get_play_type_label(t_type)}）。"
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
        "player_actions": [
            {"name": "玩家", "cards": [], "status": "等待出牌"},
            {"name": "電腦1", "cards": [], "status": "等待出牌"},
            {"name": "電腦2", "cards": [], "status": "等待出牌"},
            {"name": "電腦3", "cards": [], "status": "等待出牌"},
        ],
        "passes_in_row": 0,
        "finished": False,
        "winner": None,
        "log": f"新局開始！持有 ♣3 的「{'玩家' if starter == 0 else f'電腦{starter}'}」先出。",
    }


def find_five_card_combos(hand, target_type):
    """找出手牌中所有符合 target_type ('straight', 'full_house', 'four_kind') 的五張組合，依牌力由小到大排序。"""
    if len(hand) < 5:
        return []
    candidates = []
    for combo in combinations(hand, 5):
        info = classify_play(list(combo))
        if info and info[0] == target_type:
            candidates.append((info[1], sort_cards(list(combo))))
    candidates.sort(key=lambda item: item[0])
    return candidates


def ai_choose_play(hand, table_play):
    if not hand:
        return None

    if not table_play:
        # 自由出牌時，若手上有鐵支、葫蘆或順子，有一定機率直接打出
        for p_type in ("four_kind", "full_house", "straight"):
            combos = find_five_card_combos(hand, p_type)
            if combos and random.random() < 0.45:
                return combos[0][1]
        return [hand[0]]

    t_type, t_power = table_play

    if t_type == "single":
        for c in hand:
            if card_power(c) > t_power:
                return [c]
        return None

    if t_type == "pair":
        for i in range(len(hand) - 1):
            if hand[i]["rank"] == hand[i + 1]["rank"]:
                pair = [hand[i], hand[i + 1]]
                if card_power(pair[1]) > t_power:
                    return pair
        return None

    if t_type in ("straight", "full_house"):
        for _, combo in find_five_card_combos(hand, t_type):
            info = classify_play(combo)
            if info and info[1] > t_power:
                return combo
        # 若壓不過同牌型，檢查是否有鐵支可壓制
        quads = find_five_card_combos(hand, "four_kind")
        if quads:
            return quads[0][1]
        return None

    if t_type == "four_kind":
        for _, combo in find_five_card_combos(hand, "four_kind"):
            info = classify_play(combo)
            if info and info[1] > t_power:
                return combo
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
            state["player_actions"][ai_idx]["cards"] = chosen
            state["player_actions"][ai_idx]["status"] = "出牌"
            state["passes_in_row"] = 0
            state["log"] = f"電腦{ai_idx} 出牌：{' '.join(c['rank']+c['suit'] for c in chosen)}"

            if len(state["hands"][ai_idx]) == 0:
                state["finished"] = True
                state["winner"] = ai_idx
                state["log"] += f" —— 電腦{ai_idx} 率先出完手牌獲勝！"
                return
        else:
            state["passes_in_row"] += 1
            state["player_actions"][ai_idx]["cards"] = []
            state["player_actions"][ai_idx]["status"] = "PASS"
            state["log"] = f"電腦{ai_idx} 選擇 PASS。"
            if state["passes_in_row"] >= 3:
                state["table_play"] = None

        state["turn"] = (state["turn"] + 1) % 4

    if not state["finished"] and state["turn"] == 0 and state["passes_in_row"] >= 3:
        state["table_play"] = None
        state["passes_in_row"] = 0