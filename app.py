import os
from flask import Flask, redirect, render_template, request, session, url_for

from games.big_two import can_beat, classify_play, new_big_two_round, step_big_two_until_player
from games.blackjack import (
    calculate_score,
    can_double,
    can_split,
    can_surrender,
    create_deck,
    dealer_play,
    is_blackjack,
    is_bust,
    settle_single_hand,
)
from games.old_maid import new_old_maid_round, player_draw_from_ai
from games.slapjack import (
    flip_slapjack_card,
    new_slapjack_round,
    settle_slapjack,
    slap_slapjack_card,
)
from storage import (
    DEBT_LIMIT,
    LOAN_AMOUNT,
    apply_compound_interest,
    ensure_player_data,
    get_chart_series,
    get_win_rate,
    record_hand_result,
    repay_debt,
    reset_game_data,
    set_player_name,
    take_loan,
)

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "poker-platform-secret-key-2026")


def default_bj_state():
    return {
        "phase": "betting",
        "pending_bet": 0,
        "deck": [],
        "dealer_cards": [],
        "hands": [],
        "active_hand_idx": 0,
        "has_split": False,
        "last_summaries": [],
        "message": "請選擇籌碼並下注。",
    }


def load_session_bundle():
    player = ensure_player_data(session.get("player"))
    bj = session.get("bj")
    if not isinstance(bj, dict) or "phase" not in bj:
        bj = default_bj_state()
    platform = session.get("platform")
    if not isinstance(platform, dict):
        platform = {}
    platform.setdefault("notice", "")
    platform.setdefault("trigger_debt_limit_animation", False)
    platform.setdefault("big_two", None)
    platform.setdefault("old_maid", None)
    platform.setdefault("slapjack", None)
    return player, bj, platform


def save_session_bundle(player, bj, platform):
    session["player"] = player
    session["bj"] = bj
    session["platform"] = platform
    session.modified = True


def draw_bj_card(deck):
    if not deck:
        deck.extend(create_deck())
    return deck.pop()


def is_debt_locked(player):
    return player.get("debt", 0) >= DEBT_LIMIT


def finalize_round_common(
    player, platform, game_name, player_score, dealer_score, bet, result_label, delta
):
    record_hand_result(
        player,
        player_score=player_score,
        dealer_score=dealer_score,
        bet=bet,
        result_label=result_label,
        chip_delta=delta,
        game_name=game_name,
    )
    interest_added = apply_compound_interest(player)
    msg = f"[{game_name}] {result_label}（籌碼 {'+' if delta > 0 else ''}{delta}）"
    if interest_added > 0:
        msg += f"｜高利貸複利 +{interest_added}（負債 {player['debt']}）"
    if player["debt"] >= DEBT_LIMIT:
        platform["trigger_debt_limit_animation"] = True
        msg += "｜已達負債上限（2,000），停止所有操作！"
    elif player["chips"] <= 0:
        msg += "｜籌碼已用完，可向高利貸借 500！"
    platform["notice"] = msg


def common_template_context(player, platform):
    debt_locked = is_debt_locked(player)
    show_animation = debt_locked or platform.get("trigger_debt_limit_animation", False)
    platform["trigger_debt_limit_animation"] = False
    return {
        "player_name": player["player_name"],
        "chips": player["chips"],
        "peak_chips": player["peak_chips"],
        "debt": player["debt"],
        "interest_rate_pct": int(round(player["interest_rate"] * 100)),
        "debt_limit": DEBT_LIMIT,
        "loan_amount": LOAN_AMOUNT,
        "debt_locked": debt_locked,
        "show_animation": show_animation,
        "notice": platform.get("notice", ""),
    }


@app.route("/")
def lobby():
    player, bj, platform = load_session_bundle()
    ctx = common_template_context(player, platform)
    save_session_bundle(player, bj, platform)
    return render_template("lobby.html", **ctx)


@app.route("/player/name", methods=["POST"])
def update_player_name():
    player, bj, platform = load_session_bundle()
    if is_debt_locked(player):
        save_session_bundle(player, bj, platform)
        return redirect(url_for("lobby"))
    name = request.form.get("player_name", "")
    if name.strip():
        set_player_name(player, name)
        platform["notice"] = f"已設定玩家名稱：{player['player_name']}"
    else:
        platform["notice"] = "請輸入有效的玩家名稱。"
    save_session_bundle(player, bj, platform)
    return redirect(request.form.get("next_url") or url_for("lobby"))


@app.route("/select")
def select_game():
    player, bj, platform = load_session_bundle()
    if not player.get("player_name"):
        platform["notice"] = "請先在封面輸入並儲存玩家名稱，再進入選擇遊戲！"
        save_session_bundle(player, bj, platform)
        return redirect(url_for("lobby"))
    ctx = common_template_context(player, platform)
    save_session_bundle(player, bj, platform)
    return render_template("select_game.html", **ctx)


@app.route("/online")
def online_battle():
    player, bj, platform = load_session_bundle()
    platform["notice"] = "線上對戰功能規劃中（目前先提供單人與電腦對戰）。"
    ctx = common_template_context(player, platform)
    save_session_bundle(player, bj, platform)
    return render_template("lobby.html", **ctx)


@app.route("/exit", methods=["POST"])
def exit_game():
    player, bj, platform = load_session_bundle()
    platform["notice"] = "已保留你的遊戲進度與紀錄，歡迎隨時再回來！"
    save_session_bundle(player, bj, platform)
    return redirect(url_for("lobby"))


@app.route("/records")
def records():
    player, bj, platform = load_session_bundle()
    ctx = common_template_context(player, platform)
    stats = player["stats"]
    save_session_bundle(player, bj, platform)
    return render_template(
        "records.html",
        **ctx,
        stats=stats,
        win_rate=get_win_rate(stats),
        game_stats=player["game_stats"],
        chart_series=get_chart_series(player),
        history=player["history"][:50],
    )


@app.route("/loan/borrow", methods=["POST"])
def loan_borrow():
    player, bj, platform = load_session_bundle()
    if not is_debt_locked(player):
        ok, msg = take_loan(player)
        platform["notice"] = msg
        if ok and player["debt"] >= DEBT_LIMIT:
            platform["trigger_debt_limit_animation"] = True
    save_session_bundle(player, bj, platform)
    return redirect(request.form.get("next_url") or url_for("lobby"))


@app.route("/loan/repay", methods=["POST"])
def loan_repay():
    player, bj, platform = load_session_bundle()
    if not is_debt_locked(player):
        try:
            amt = int(request.form.get("repay_amount", "0"))
        except ValueError:
            amt = 0
        _, msg = repay_debt(player, amt)
        platform["notice"] = msg
    save_session_bundle(player, bj, platform)
    return redirect(request.form.get("next_url") or url_for("lobby"))


@app.route("/reset", methods=["POST"])
def reset():
    player, bj, platform = load_session_bundle()
    if is_debt_locked(player) or player.get("debt", 0) > 0:
        platform["notice"] = "目前尚有負債，無法透過重置消除債務！"
        save_session_bundle(player, bj, platform)
        return redirect(request.form.get("next_url") or url_for("lobby"))

    ok, new_player = reset_game_data(player, force_bankrupt_restart=False)
    if ok:
        bj = default_bj_state()
        platform["big_two"] = None
        platform["old_maid"] = None
        platform["slapjack"] = None
        platform["notice"] = "已重置籌碼與統計（保留玩家名稱）。"
        save_session_bundle(new_player, bj, platform)
    return redirect(request.form.get("next_url") or url_for("lobby"))


@app.route("/bankrupt/restart", methods=["POST"])
def bankrupt_restart():
    player, bj, platform = load_session_bundle()
    ok, new_player = reset_game_data(player, force_bankrupt_restart=True)
    if ok:
        bj = default_bj_state()
        platform["big_two"] = None
        platform["old_maid"] = None
        platform["slapjack"] = None
        platform["trigger_debt_limit_animation"] = False
        platform["notice"] = "已重新來過！籌碼恢復為 1,000，負債已歸零。"
        save_session_bundle(new_player, bj, platform)
    return redirect(url_for("select_game"))


# ==================== 一、21點 ====================
def bj_finish_round(player, bj, platform):
    hands = bj["hands"]
    idx = bj["active_hand_idx"]
    nxt = idx + 1
    while nxt < len(hands):
        h = hands[nxt]
        if not (h["stood"] or h["surrendered"] or is_bust(h["cards"])):
            bj["active_hand_idx"] = nxt
            bj["message"] = f"現在操作第 {nxt + 1} 組手牌。"
            return
        nxt += 1

    if any((not h["surrendered"]) and (not is_bust(h["cards"])) for h in hands):
        dealer_play(bj["deck"], bj["dealer_cards"])

    summaries = []
    for i, h in enumerate(hands):
        label, delta, p_score, d_score = settle_single_hand(
            h, bj["dealer_cards"], is_split_hand=bj["has_split"]
        )
        record_hand_result(
            player,
            player_score=p_score,
            dealer_score=d_score,
            bet=h["bet"],
            result_label=label,
            chip_delta=delta,
            game_name="21點",
        )
        prefix = f"第 {i + 1} 手：" if len(hands) > 1 else ""
        summaries.append(
            f"{prefix}{label}（{p_score} vs {d_score}，{'+' if delta > 0 else ''}{delta}）"
        )

    interest_added = apply_compound_interest(player)
    if interest_added > 0:
        summaries.append(f"高利貸複利 +{interest_added}（目前負債 {player['debt']}）")

    bj["phase"] = "finished"
    bj["pending_bet"] = 0
    bj["last_summaries"] = summaries
    if player["debt"] >= DEBT_LIMIT:
        platform["trigger_debt_limit_animation"] = True
        bj["message"] = "累積負債已達上限（2,000），停止所有操作！"
    elif player["chips"] <= 0:
        bj["message"] = "籌碼用完！可向高利貸借 500。"
    else:
        bj["message"] = "本局結算完成，可開始下一局。"


@app.route("/game/blackjack")
def game_blackjack():
    player, bj, platform = load_session_bundle()
    if not player.get("player_name"):
        save_session_bundle(player, bj, platform)
        return redirect(url_for("lobby"))
    ctx = common_template_context(player, platform)
    debt_locked = ctx["debt_locked"]

    hands_view = []
    for i, h in enumerate(bj["hands"]):
        p_cards = h["cards"]
        is_current = (
            (not debt_locked) and bj["phase"] == "player_turn" and i == bj["active_hand_idx"]
        )
        hands_view.append(
            {
                "index": i,
                "label": f"手牌 {i + 1}" if len(bj["hands"]) > 1 else "玩家手牌",
                "cards": p_cards,
                "score": calculate_score(p_cards),
                "bet": h["bet"],
                "stood": h["stood"],
                "surrendered": h["surrendered"],
                "busted": is_bust(p_cards),
                "is_current": is_current,
                "can_hit": is_current and (not h["doubled"]),
                "can_stand": is_current,
                "can_double": is_current and can_double(h, player["chips"]),
                "can_split": is_current and can_split(h, player["chips"], bj["has_split"]),
                "can_surrender": is_current and can_surrender(h, bj["has_split"], bj["has_split"]),
            }
        )

    hide_second = bj["phase"] == "player_turn" and len(bj["dealer_cards"]) >= 2
    visible_d = [bj["dealer_cards"][0]] if hide_second else bj["dealer_cards"]
    d_score = calculate_score(visible_d) if bj["dealer_cards"] else 0

    save_session_bundle(player, bj, platform)
    return render_template(
        "blackjack.html",
        **ctx,
        state=bj,
        hands_view=hands_view,
        dealer_cards=bj["dealer_cards"],
        hide_dealer_second=hide_second,
        dealer_score=d_score,
    )


@app.route("/bj/bet/add/<int:amount>", methods=["POST"])
def bj_bet_add(amount):
    player, bj, platform = load_session_bundle()
    if not is_debt_locked(player) and bj["phase"] in ("betting", "finished"):
        if bj["phase"] == "finished":
            bj.update({"phase": "betting", "hands": [], "dealer_cards": [], "last_summaries": []})
        nb = bj["pending_bet"] + amount
        if nb <= player["chips"]:
            bj["pending_bet"] = nb
            bj["message"] = f"目前下注：{nb} 籌碼。"
        else:
            bj["message"] = "不能超過持有籌碼！"
    save_session_bundle(player, bj, platform)
    return redirect(url_for("game_blackjack"))


@app.route("/bj/bet/all_in", methods=["POST"])
def bj_bet_all_in():
    player, bj, platform = load_session_bundle()
    if (
        not is_debt_locked(player)
        and player["chips"] > 0
        and bj["phase"] in ("betting", "finished")
    ):
        if bj["phase"] == "finished":
            bj.update({"phase": "betting", "hands": [], "dealer_cards": [], "last_summaries": []})
        bj["pending_bet"] = player["chips"]
        bj["message"] = f"全部下注：{player['chips']} 籌碼！"
    save_session_bundle(player, bj, platform)
    return redirect(url_for("game_blackjack"))


@app.route("/bj/bet/clear", methods=["POST"])
def bj_bet_clear():
    player, bj, platform = load_session_bundle()
    bj["pending_bet"] = 0
    bj["message"] = "已清除下注。"
    save_session_bundle(player, bj, platform)
    return redirect(url_for("game_blackjack"))


@app.route("/bj/bet/confirm", methods=["POST"])
def bj_bet_confirm():
    player, bj, platform = load_session_bundle()
    bet = bj["pending_bet"]
    if is_debt_locked(player) or bet <= 0 or bet > player["chips"]:
        bj["message"] = "請選擇有效下注金額。"
        save_session_bundle(player, bj, platform)
        return redirect(url_for("game_blackjack"))

    deck = create_deck()
    p_cards = [draw_bj_card(deck), draw_bj_card(deck)]
    d_cards = [draw_bj_card(deck), draw_bj_card(deck)]
    bj.update(
        {
            "phase": "player_turn",
            "pending_bet": 0,
            "deck": deck,
            "dealer_cards": d_cards,
            "hands": [
                {
                    "cards": p_cards,
                    "bet": bet,
                    "stood": False,
                    "doubled": False,
                    "surrendered": False,
                    "acted": False,
                }
            ],
            "active_hand_idx": 0,
            "has_split": False,
            "last_summaries": [],
            "message": "已發牌，請操作。",
        }
    )
    if is_blackjack(p_cards) or is_blackjack(d_cards):
        bj_finish_round(player, bj, platform)
    save_session_bundle(player, bj, platform)
    return redirect(url_for("game_blackjack"))


@app.route("/bj/action/hit", methods=["POST"])
def bj_hit():
    player, bj, platform = load_session_bundle()
    if not is_debt_locked(player) and bj["phase"] == "player_turn":
        h = bj["hands"][bj["active_hand_idx"]]
        h["cards"].append(draw_bj_card(bj["deck"]))
        h["acted"] = True
        if is_bust(h["cards"]) or calculate_score(h["cards"]) == 21:
            h["stood"] = True
            bj_finish_round(player, bj, platform)
    save_session_bundle(player, bj, platform)
    return redirect(url_for("game_blackjack"))


@app.route("/bj/action/stand", methods=["POST"])
def bj_stand():
    player, bj, platform = load_session_bundle()
    if not is_debt_locked(player) and bj["phase"] == "player_turn":
        h = bj["hands"][bj["active_hand_idx"]]
        h["stood"] = True
        h["acted"] = True
        bj_finish_round(player, bj, platform)
    save_session_bundle(player, bj, platform)
    return redirect(url_for("game_blackjack"))


@app.route("/bj/action/double", methods=["POST"])
def bj_double():
    player, bj, platform = load_session_bundle()
    if not is_debt_locked(player) and bj["phase"] == "player_turn":
        h = bj["hands"][bj["active_hand_idx"]]
        if can_double(h, player["chips"]):
            player["chips"] -= h["bet"]
            h["bet"] *= 2
            h["doubled"] = True
            h["acted"] = True
            h["cards"].append(draw_bj_card(bj["deck"]))
            h["stood"] = True
            bj_finish_round(player, bj, platform)
    save_session_bundle(player, bj, platform)
    return redirect(url_for("game_blackjack"))


@app.route("/bj/action/split", methods=["POST"])
def bj_split():
    player, bj, platform = load_session_bundle()
    if not is_debt_locked(player) and bj["phase"] == "player_turn":
        h = bj["hands"][bj["active_hand_idx"]]
        if can_split(h, player["chips"], bj["has_split"]):
            player["chips"] -= h["bet"]
            c1, c2 = h["cards"][0], h["cards"][1]
            bet = h["bet"]
            bj["hands"] = [
                {
                    "cards": [c1, draw_bj_card(bj["deck"])],
                    "bet": bet,
                    "stood": False,
                    "doubled": False,
                    "surrendered": False,
                    "acted": False,
                },
                {
                    "cards": [c2, draw_bj_card(bj["deck"])],
                    "bet": bet,
                    "stood": False,
                    "doubled": False,
                    "surrendered": False,
                    "acted": False,
                },
            ]
            bj["has_split"] = True
            bj["active_hand_idx"] = 0
            bj["message"] = "已分牌，請先操作手牌 1。"
    save_session_bundle(player, bj, platform)
    return redirect(url_for("game_blackjack"))


@app.route("/bj/action/surrender", methods=["POST"])
def bj_surrender():
    player, bj, platform = load_session_bundle()
    if not is_debt_locked(player) and bj["phase"] == "player_turn":
        h = bj["hands"][bj["active_hand_idx"]]
        if can_surrender(h, bj["has_split"], bj["has_split"]):
            h["surrendered"] = True
            h["stood"] = True
            h["acted"] = True
            bj_finish_round(player, bj, platform)
    save_session_bundle(player, bj, platform)
    return redirect(url_for("game_blackjack"))


# ==================== 二、大老二 ====================
@app.route("/game/big_two")
def game_big_two():
    player, bj, platform = load_session_bundle()
    if not player.get("player_name"):
        save_session_bundle(player, bj, platform)
        return redirect(url_for("lobby"))
    ctx = common_template_context(player, platform)
    save_session_bundle(player, bj, platform)
    return render_template("big_two.html", **ctx, bt=platform.get("big_two"))


@app.route("/bt/start", methods=["POST"])
def bt_start():
    player, bj, platform = load_session_bundle()
    try:
        bet = int(request.form.get("bet", "50"))
    except ValueError:
        bet = 50
    if is_debt_locked(player) or bet <= 0 or bet > player["chips"]:
        platform["notice"] = "請輸入大於 0 且不超過持有籌碼的注碼。"
        save_session_bundle(player, bj, platform)
        return redirect(url_for("game_big_two"))

    st = new_big_two_round(bet)
    step_big_two_until_player(st)
    platform["big_two"] = st
    if st["finished"]:
        won = st["winner"] == 0
        finalize_round_common(
            player,
            platform,
            "大老二",
            len(st["hands"][0]),
            0,
            bet,
            "獲勝" if won else "失敗",
            bet if won else -bet,
        )
    save_session_bundle(player, bj, platform)
    return redirect(url_for("game_big_two"))


@app.route("/bt/play", methods=["POST"])
def bt_play():
    player, bj, platform = load_session_bundle()
    st = platform.get("big_two")
    if is_debt_locked(player) or not st or st["finished"] or st["turn"] != 0:
        save_session_bundle(player, bj, platform)
        return redirect(url_for("game_big_two"))

    selected = request.form.getlist("cards")
    hand = st["hands"][0]
    chosen = []
    for key in selected:
        suit, rank = key.split("|", 1)
        for c in hand:
            if c["suit"] == suit and c["rank"] == rank:
                chosen.append(c)
                break

    if st["passes_in_row"] >= 3:
        st["table_play"] = None
        st["passes_in_row"] = 0

    ok, reason = can_beat(chosen, st["table_play"])
    if not ok:
        st["log"] = reason
        save_session_bundle(player, bj, platform)
        return redirect(url_for("game_big_two"))

    chosen_ids = {(c["suit"], c["rank"]) for c in chosen}
    st["hands"][0] = [c for c in hand if (c["suit"], c["rank"]) not in chosen_ids]
    st["table_play"] = classify_play(chosen) if len(chosen) else None
    st["last_cards"] = chosen
    st["last_actor"] = "玩家"
    st["player_actions"][0]["cards"] = chosen
    st["player_actions"][0]["status"] = "出牌"
    st["passes_in_row"] = 0

    if len(st["hands"][0]) == 0:
        st["finished"] = True
        st["winner"] = 0
        st["log"] = "恭喜你率先出完手牌，大老二獲勝！"
        finalize_round_common(player, platform, "大老二", 0, 0, st["bet"], "獲勝", st["bet"])
        save_session_bundle(player, bj, platform)
        return redirect(url_for("game_big_two"))

    st["turn"] = 1
    step_big_two_until_player(st)
    if st["finished"]:
        won = st["winner"] == 0
        finalize_round_common(
            player,
            platform,
            "大老二",
            len(st["hands"][0]),
            0,
            st["bet"],
            "獲勝" if won else "失敗",
            st["bet"] if won else -st["bet"],
        )
    save_session_bundle(player, bj, platform)
    return redirect(url_for("game_big_two"))


@app.route("/bt/pass", methods=["POST"])
def bt_pass():
    player, bj, platform = load_session_bundle()
    st = platform.get("big_two")
    if is_debt_locked(player) or not st or st["finished"] or st["turn"] != 0:
        save_session_bundle(player, bj, platform)
        return redirect(url_for("game_big_two"))
    if not st["table_play"]:
        st["log"] = "目前牌桌無牌可壓，請出牌！"
        save_session_bundle(player, bj, platform)
        return redirect(url_for("game_big_two"))

    st["passes_in_row"] += 1
    st["player_actions"][0]["cards"] = []
    st["player_actions"][0]["status"] = "PASS"
    st["log"] = "你選擇 PASS。"
    st["turn"] = 1
    step_big_two_until_player(st)
    if st["finished"]:
        won = st["winner"] == 0
        finalize_round_common(
            player,
            platform,
            "大老二",
            len(st["hands"][0]),
            0,
            st["bet"],
            "獲勝" if won else "失敗",
            st["bet"] if won else -st["bet"],
        )
    save_session_bundle(player, bj, platform)
    return redirect(url_for("game_big_two"))


# ==================== 三、抽鬼牌 ====================
@app.route("/game/old_maid")
def game_old_maid():
    player, bj, platform = load_session_bundle()
    if not player.get("player_name"):
        save_session_bundle(player, bj, platform)
        return redirect(url_for("lobby"))
    ctx = common_template_context(player, platform)
    save_session_bundle(player, bj, platform)
    return render_template("old_maid.html", **ctx, om=platform.get("old_maid"))


@app.route("/om/start", methods=["POST"])
def om_start():
    player, bj, platform = load_session_bundle()
    try:
        bet = int(request.form.get("bet", "50"))
    except ValueError:
        bet = 50
    if is_debt_locked(player) or bet <= 0 or bet > player["chips"]:
        platform["notice"] = "請輸入大於 0 且不超過持有籌碼的注碼。"
        save_session_bundle(player, bj, platform)
        return redirect(url_for("game_old_maid"))

    st = new_old_maid_round(bet)
    platform["old_maid"] = st
    if st["finished"]:
        finalize_round_common(
            player,
            platform,
            "抽鬼牌",
            len(st["player_hand"]),
            len(st["ai_hand"]),
            bet,
            "獲勝" if st["player_won"] else "失敗",
            bet if st["player_won"] else -bet,
        )
    save_session_bundle(player, bj, platform)
    return redirect(url_for("game_old_maid"))


@app.route("/om/draw/<int:idx>", methods=["POST"])
def om_draw(idx):
    player, bj, platform = load_session_bundle()
    st = platform.get("old_maid")
    if is_debt_locked(player) or not st or st["finished"]:
        save_session_bundle(player, bj, platform)
        return redirect(url_for("game_old_maid"))
    player_draw_from_ai(st, idx)
    if st["finished"]:
        finalize_round_common(
            player,
            platform,
            "抽鬼牌",
            len(st["player_hand"]),
            len(st["ai_hand"]),
            st["bet"],
            "獲勝" if st["player_won"] else "失敗",
            st["bet"] if st["player_won"] else -st["bet"],
        )
    save_session_bundle(player, bj, platform)
    return redirect(url_for("game_old_maid"))


# ==================== 四、心臟病 ====================
@app.route("/game/slapjack")
def game_slapjack():
    player, bj, platform = load_session_bundle()
    if not player.get("player_name"):
        save_session_bundle(player, bj, platform)
        return redirect(url_for("lobby"))
    ctx = common_template_context(player, platform)
    save_session_bundle(player, bj, platform)
    return render_template("slapjack.html", **ctx, sj=platform.get("slapjack"))


@app.route("/sj/start", methods=["POST"])
def sj_start():
    player, bj, platform = load_session_bundle()
    try:
        bet = int(request.form.get("bet", "50"))
    except ValueError:
        bet = 50
    if is_debt_locked(player) or bet <= 0 or bet > player["chips"]:
        platform["notice"] = "請輸入大於 0 且不超過持有籌碼的注碼。"
        save_session_bundle(player, bj, platform)
        return redirect(url_for("game_slapjack"))

    platform["slapjack"] = new_slapjack_round(bet)
    save_session_bundle(player, bj, platform)
    return redirect(url_for("game_slapjack"))


@app.route("/sj/flip", methods=["POST"])
def sj_flip():
    player, bj, platform = load_session_bundle()
    st = platform.get("slapjack")
    if is_debt_locked(player) or not st or st["finished"]:
        save_session_bundle(player, bj, platform)
        return redirect(url_for("game_slapjack"))
    flip_slapjack_card(st)
    if st["finished"]:
        label, delta, ps, ais = settle_slapjack(st)
        finalize_round_common(player, platform, "心臟病", ps, ais, st["bet"], label, delta)
    save_session_bundle(player, bj, platform)
    return redirect(url_for("game_slapjack"))


@app.route("/sj/slap", methods=["POST"])
def sj_slap():
    player, bj, platform = load_session_bundle()
    st = platform.get("slapjack")
    if is_debt_locked(player) or not st or st["finished"]:
        save_session_bundle(player, bj, platform)
        return redirect(url_for("game_slapjack"))
    slap_slapjack_card(st)
    save_session_bundle(player, bj, platform)
    return redirect(url_for("game_slapjack"))


@app.route("/sj/submit_result", methods=["POST"])
def sj_submit_result():
    player, bj, platform = load_session_bundle()
    st = platform.get("slapjack")
    if is_debt_locked(player) or not st or st["finished"]:
        save_session_bundle(player, bj, platform)
        return redirect(url_for("game_slapjack"))

    try:
        ps = int(request.form.get("player_score", "0"))
        ais = int(request.form.get("ai_score", "0"))
    except ValueError:
        ps, ais = 0, 0

    st["player_score"] = ps
    st["ai_score"] = ais
    st["finished"] = True
    label, delta, ps, ais = settle_slapjack(st)
    st["log"] = f"本局搶拍結算：{label}（你 {ps} 分 vs 電腦 {ais} 分）"
    finalize_round_common(player, platform, "心臟病", ps, ais, st["bet"], label, delta)
    save_session_bundle(player, bj, platform)
    return redirect(url_for("game_slapjack"))


@app.route("/sj/finish", methods=["POST"])
def sj_finish():
    player, bj, platform = load_session_bundle()
    st = platform.get("slapjack")
    if is_debt_locked(player) or not st or st["finished"]:
        save_session_bundle(player, bj, platform)
        return redirect(url_for("game_slapjack"))
    st["finished"] = True
    label, delta, ps, ais = settle_slapjack(st)
    st["log"] = f"本局結算：{label}（玩家 {ps} vs 電腦 {ais}）"
    finalize_round_common(player, platform, "心臟病", ps, ais, st["bet"], label, delta)
    save_session_bundle(player, bj, platform)
    return redirect(url_for("game_slapjack"))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
