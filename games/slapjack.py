import random

SUITS = ["♠", "♥", "♦", "♣"]
RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]
RANK_TO_NUM = {
    "A": 1, "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7,
    "8": 8, "9": 9, "10": 10, "J": 11, "Q": 12, "K": 13,
}


def new_slapjack_round(bet):
    deck = [{"suit": s, "rank": r} for s in SUITS for r in RANKS]
    random.shuffle(deck)
    return {
        "bet": bet,
        "deck": deck,
        "pile": [],
        "call_num": 0,
        "player_score": 0,
        "ai_score": 0,
        "finished": False,
        "log": "心臟病開始！公家牌堆輪流翻牌喊 1 到 13，當牌面數字與喊數相同時比誰拍得快！",
    }


def flip_slapjack_card(state):
    if state["finished"]:
        return
    if not state["deck"]:
        state["finished"] = True
        state["log"] = (
            f"公家牌堆翻完！玩家拍中 {state['player_score']} 次 vs 電腦 {state['ai_score']} 次。"
        )
        return

    card = state["deck"].pop()
    state["pile"].append(card)
    state["call_num"] = (state["call_num"] % 13) + 1
    card_num = RANK_TO_NUM[card["rank"]]

    if card_num == state["call_num"]:
        state["log"] = (
            f"翻出 {card['rank']}{card['suit']}（{card_num}），喊「{state['call_num']}」——符合！快拍牌！"
        )
    else:
        state["log"] = (
            f"翻出 {card['rank']}{card['suit']}（{card_num}），喊「{state['call_num']}」。"
        )


def slap_slapjack_card(state):
    if state["finished"]:
        return
    if not state["pile"]:
        state["log"] = "牌桌上還沒有牌可以拍！"
        return

    top_card = state["pile"][-1]
    card_num = RANK_TO_NUM[top_card["rank"]]
    if card_num == state["call_num"]:
        state["player_score"] += 1
        state["pile"] = []
        state["log"] = f"你搶拍成功！（{top_card['rank']}{top_card['suit']} = {card_num}）目前拍中 {state['player_score']} 次。"
    else:
        state["ai_score"] += 1
        state["log"] = f"拍錯了！目前牌是 {top_card['rank']}（{card_num}），喊的是「{state['call_num']}」，電腦加 1 分。"


def settle_slapjack(state):
    bet = state["bet"]
    if state["player_score"] > state["ai_score"]:
        return "獲勝", bet, state["player_score"], state["ai_score"]
    elif state["player_score"] < state["ai_score"]:
        return "失敗", -bet, state["player_score"], state["ai_score"]
    else:
        return "平手", 0, state["player_score"], state["ai_score"]