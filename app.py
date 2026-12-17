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
    """破產動畫結束後點選「重新來過」：清零負債、恢復 1,000 籌碼並重新開始。"""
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
@app.errorhandler(500)
def show_500_detail(e):
    import traceback
    return f"<pre>{traceback.format_exc()}</pre>", 500
