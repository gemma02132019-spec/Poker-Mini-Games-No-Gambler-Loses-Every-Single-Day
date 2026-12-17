from datetime import datetime, timedelta, timezone

TAIWAN_TZ = timezone(timedelta(hours=8))

INITIAL_CHIPS = 1000
LOAN_AMOUNT = 500
INTEREST_RATE = 0.20
DEBT_LIMIT = 2000


def default_player_data():
    return {
        "player_name": "",
        "chips": INITIAL_CHIPS,
        "peak_chips": INITIAL_CHIPS,
        "debt": 0,
        "interest_rate": INTEREST_RATE,
        "stats": {
            "wins": 0,
            "losses": 0,
            "pushes": 0,
            "hands_played": 0,
        },
        "game_stats": {
            "21點": {"played": 0, "wins": 0, "net_chips": 0},
            "大老二": {"played": 0, "wins": 0, "net_chips": 0},
            "抽鬼牌": {"played": 0, "wins": 0, "net_chips": 0},
            "心臟病": {"played": 0, "wins": 0, "net_chips": 0},
        },
        "history": [],
    }


def ensure_player_data(raw):
    defaults = default_player_data()
    if not isinstance(raw, dict):
        return defaults
    for k, v in defaults.items():
        if k not in raw:
            raw[k] = v
    for k, v in defaults["stats"].items():
        if k not in raw["stats"]:
            raw["stats"][k] = v
    for g_name, g_def in defaults["game_stats"].items():
        if g_name not in raw["game_stats"]:
            raw["game_stats"][g_name] = dict(g_def)
    return raw


def set_player_name(data, name):
    cleaned = name.strip()
    if cleaned:
        data["player_name"] = cleaned[:20]
    return data


def reset_game_data(data, force_bankrupt_restart=False):
    """一般有負債時不可消除債務；破產（debt >= DEBT_LIMIT）重來時允許重置清零。"""
    debt = data.get("debt", 0)
    if debt > 0 and not (force_bankrupt_restart and debt >= DEBT_LIMIT):
        return False, data

    keep_name = data.get("player_name", "")
    new_data = default_player_data()
    new_data["player_name"] = keep_name
    return True, new_data


def apply_compound_interest(data):
    debt = data.get("debt", 0)
    interest_added = 0
    if debt > 0:
        new_debt = int(round(debt * (1 + data.get("interest_rate", INTEREST_RATE))))
        interest_added = new_debt - debt
        data["debt"] = new_debt
        if data["history"]:
            data["history"][0]["debt"] = new_debt
    return interest_added


def take_loan(data):
    if data.get("chips", 0) > 0:
        return False, "目前仍有籌碼，籌碼小於或等於 0 時才能向高利貸借款。"
    if data.get("debt", 0) >= DEBT_LIMIT:
        return False, "已達負債上限（2,000），無法再次借款。"

    data["chips"] += LOAN_AMOUNT
    data["debt"] = data.get("debt", 0) + LOAN_AMOUNT
    if data["chips"] > data.get("peak_chips", INITIAL_CHIPS):
        data["peak_chips"] = data["chips"]
    return True, f"已向高利貸借入 {LOAN_AMOUNT} 籌碼，目前負債 {data['debt']}。"


def repay_debt(data, amount):
    debt = data.get("debt", 0)
    chips = data.get("chips", 0)
    if debt <= 0:
        return False, "目前沒有任何負債。"
    if chips <= 0:
        return False, "目前沒有可用籌碼可還款。"
    if amount <= 0:
        return False, "還款金額必須大於 0。"

    actual_repay = min(amount, debt, chips)
    data["chips"] -= actual_repay
    data["debt"] -= actual_repay
    return True, f"已償還 {actual_repay} 籌碼，剩餘負債 {data['debt']}。"


def record_hand_result(
    data,
    player_score,
    dealer_score,
    bet,
    result_label,
    chip_delta,
    game_name="21點",
):
    chip_delta = int(round(chip_delta))
    data["chips"] = max(0, data["chips"] + chip_delta)
    if data["chips"] > data["peak_chips"]:
        data["peak_chips"] = data["chips"]

    stats = data["stats"]
    stats["hands_played"] += 1
    is_win = result_label in ("獲勝", "Blackjack 獲勝")
    if is_win:
        stats["wins"] += 1
    elif result_label == "平手":
        stats["pushes"] += 1
    else:
        stats["losses"] += 1

    if game_name in data["game_stats"]:
        g = data["game_stats"][game_name]
        g["played"] += 1
        if is_win:
            g["wins"] += 1
        g["net_chips"] += chip_delta

    entry = {
        "time": "time": datetime.now(TAIWAN_TZ).strftime("%Y-%m-%d %H:%M:%S"),
        "game": game_name,
        "player_score": player_score,
        "dealer_score": dealer_score,
        "bet": bet,
        "result": result_label,
        "chip_delta": chip_delta,
        "remaining_chips": data["chips"],
        "debt": data["debt"],
    }
    data["history"].insert(0, entry)
    data["history"] = data["history"][:120]
    return data


def get_win_rate(stats):
    hands = stats.get("hands_played", 0)
    if hands == 0:
        return 0.0
    return round((stats.get("wins", 0) / hands) * 100, 1)


def get_chart_series(data):
    chronological = list(reversed(data.get("history", [])))
    labels = ["初始"]
    chips_series = [INITIAL_CHIPS]
    debt_series = [0]

    for idx, row in enumerate(chronological, start=1):
        labels.append(f"第{idx}局")
        chips_series.append(row.get("remaining_chips", 0))
        debt_series.append(row.get("debt", 0))

    return {
        "labels": labels,
        "chips": chips_series,
        "debt": debt_series,
    }