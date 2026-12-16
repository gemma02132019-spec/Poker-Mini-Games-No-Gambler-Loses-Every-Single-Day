import random

SUITS = ["♠", "♥", "♦", "♣"]
RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]


def remove_pairs(cards):
    by_rank = {}
    others = []
    for c in cards:
        if c["rank"] == "JOKER":
            others.append(c)
        else:
            by_rank.setdefault(c["rank"], []).append(c)

    kept = list(others)
    removed_count = 0
    for _, group in by_rank.items():
        pairs = len(group) // 2
        removed_count += pairs * 2
        if len(group) % 2 == 1:
            kept.append(group[-1])
    random.shuffle(kept)
    return kept, removed_count


def new_old_maid_round(bet):
    deck = [{"suit": s, "rank": r} for s in SUITS for r in RANKS] + [
        {"suit": "★", "rank": "JOKER"}
    ]
    random.shuffle(deck)

    p_hand, p_rm = remove_pairs(deck[::2])
    c_hand, c_rm = remove_pairs(deck[1::2])

    state = {
        "bet": bet,
        "player_hand": p_hand,
        "ai_hand": c_hand,
        "finished": False,
        "player_won": False,
        "log": f"發牌完成！玩家消除 {p_rm} 張對子，電腦消除 {c_rm} 張對子。請點選電腦手牌抽一張。",
    }
    check_old_maid_finish(state)
    return state


def check_old_maid_finish(state):
    p_has_joker = any(c["rank"] == "JOKER" for c in state["player_hand"])
    c_has_joker = any(c["rank"] == "JOKER" for c in state["ai_hand"])

    if len(state["player_hand"]) == 0 and c_has_joker:
        state["finished"] = True
        state["player_won"] = True
        state["log"] = "玩家手牌出清，電腦持有鬼牌——玩家獲勝！"
    elif len(state["ai_hand"]) == 0 and p_has_joker:
        state["finished"] = True
        state["player_won"] = False
        state["log"] = "電腦手牌出清，玩家持有鬼牌——玩家失敗！"
    elif len(state["player_hand"]) == 1 and p_has_joker and len(state["ai_hand"]) == 0:
        state["finished"] = True
        state["player_won"] = False
        state["log"] = "最後只剩鬼牌在玩家手上——玩家失敗！"
    elif len(state["ai_hand"]) == 1 and c_has_joker and len(state["player_hand"]) == 0:
        state["finished"] = True
        state["player_won"] = True
        state["log"] = "最後只剩鬼牌在電腦手上——玩家獲勝！"


def player_draw_from_ai(state, index):
    if state["finished"] or not state["ai_hand"]:
        return
    idx = max(0, min(index, len(state["ai_hand"]) - 1))
    picked = state["ai_hand"].pop(idx)
    state["player_hand"].append(picked)
    state["player_hand"], p_rm = remove_pairs(state["player_hand"])
    msg = f"你抽到了 {picked['rank']}{picked['suit']}（消對子 {p_rm} 張）。"

    check_old_maid_finish(state)
    if state["finished"]:
        state["log"] = msg + " " + state["log"]
        return

    if state["player_hand"]:
        ai_pick_idx = random.randrange(len(state["player_hand"]))
        ai_picked = state["player_hand"].pop(ai_pick_idx)
        state["ai_hand"].append(ai_picked)
        state["ai_hand"], c_rm = remove_pairs(state["ai_hand"])
        msg += f" 電腦抽走一張牌（消對子 {c_rm} 張）。"

    check_old_maid_finish(state)
    state["log"] = msg + " " + state["log"]