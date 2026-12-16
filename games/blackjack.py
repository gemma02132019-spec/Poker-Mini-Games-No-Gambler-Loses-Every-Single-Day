import random

SUITS = ["♠", "♥", "♦", "♣"]
RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]


def create_deck():
    deck = [{"suit": s, "rank": r} for s in SUITS for r in RANKS]
    random.shuffle(deck)
    return deck


def calculate_score(cards):
    total = 0
    aces = 0
    for c in cards:
        r = c["rank"]
        if r == "A":
            total += 11
            aces += 1
        elif r in ("10", "J", "Q", "K"):
            total += 10
        else:
            total += int(r)
    while total > 21 and aces > 0:
        total -= 10
        aces -= 1
    return total


def is_blackjack(cards, is_split_hand=False):
    return (not is_split_hand) and len(cards) == 2 and calculate_score(cards) == 21


def is_bust(cards):
    return calculate_score(cards) > 21


def can_split(hand_obj, current_chips, has_split_already):
    cards = hand_obj["cards"]
    if has_split_already or len(cards) != 2:
        return False
    return cards[0]["rank"] == cards[1]["rank"] and current_chips >= hand_obj["bet"]


def can_double(hand_obj, current_chips):
    return len(hand_obj["cards"]) == 2 and current_chips >= hand_obj["bet"]


def can_surrender(hand_obj, has_split_already, is_split_hand):
    return (
        (not has_split_already)
        and (not is_split_hand)
        and len(hand_obj["cards"]) == 2
        and (not hand_obj.get("acted", False))
    )


def dealer_play(deck, dealer_cards):
    while calculate_score(dealer_cards) < 17:
        if not deck:
            deck.extend(create_deck())
        dealer_cards.append(deck.pop())
    return dealer_cards


def settle_single_hand(hand_obj, dealer_cards, is_split_hand=False):
    bet = hand_obj["bet"]
    p_cards = hand_obj["cards"]
    p_score = calculate_score(p_cards)
    d_score = calculate_score(dealer_cards)
    p_bj = is_blackjack(p_cards, is_split_hand=is_split_hand)
    d_bj = is_blackjack(dealer_cards, is_split_hand=False)

    if hand_obj.get("surrendered"):
        delta = -int(round(bet * 0.5))
        return "投降", delta, p_score, d_score

    if is_bust(p_cards):
        return "爆牌失敗", -bet, p_score, d_score

    if p_bj and not d_bj:
        delta = int(round(bet * 1.5))
        return "Blackjack 獲勝", delta, p_score, d_score

    if d_bj and not p_bj:
        return "莊家 Blackjack 失敗", -bet, p_score, d_score

    if is_bust(dealer_cards):
        return "獲勝", bet, p_score, d_score

    if p_score > d_score:
        return "獲勝", bet, p_score, d_score
    elif p_score < d_score:
        return "失敗", -bet, p_score, d_score
    else:
        return "平手", 0, p_score, d_score