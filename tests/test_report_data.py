import pytest
import pandas as pd

# ── _clean_excel ────────────────────────────────────────────────


def _build_raw_dfs():
    df_m = pd.DataFrame(
        {
            "年月": ["11504", "11412", "11312"],
            "社號": ["3403", "3403", "3403"],
            "社名": ["海星", "海星", "海星"],
            "社員數": ["230", "225", "220"],
            "股金": ["7e7", "6.5e7", "6e7"],
            "貸放比": ["0.55", "0.52", "0.50"],
            "儲蓄率": ["0.89", "0.88", "0.87"],
        }
    )
    df_l = pd.DataFrame(
        {
            "年月": ["11504", "11412", "11312"],
            "社號": ["3403", "3403", "3403"],
            "社名": ["海星", "海星", "海星"],
            "開支比": ["0.98", "0.96", "0.97"],
            "逾放比": ["0.035", "0.04", "0.05"],
            "逾期貸款": ["250e4", "255e4", "270e4"],
            "提撥率": ["0.015", "0.016", "0.017"],
        }
    )
    return df_m, df_l


def test_clean_excel_converts_dates():
    from report_data import _clean_excel

    df_m, df_l = _build_raw_dfs()
    cm, cl = _clean_excel(df_m, df_l)
    assert pd.api.types.is_datetime64_any_dtype(cm["年月"])
    assert pd.api.types.is_datetime64_any_dtype(cl["年月"])


def test_clean_excel_numeric_columns():
    from report_data import _clean_excel

    df_m, df_l = _build_raw_dfs()
    cm, cl = _clean_excel(df_m, df_l)
    for col in ["社員數", "股金", "貸放比"]:
        assert pd.api.types.is_numeric_dtype(cm[col])
    assert pd.api.types.is_numeric_dtype(cl["逾放比"])
    assert pd.api.types.is_numeric_dtype(cl["逾期貸款"])


def test_clean_excel_drops_invalid_dates():
    from report_data import _clean_excel

    df_m_bad = pd.DataFrame(
        {
            "年月": ["invalid", "11412"],
            "社號": ["3403", "3403"],
            "社名": ["海星", "海星"],
            "社員數": [100, 200],
            "股金": [1e7, 2e7],
            "貸放比": [0.3, 0.4],
            "儲蓄率": [0.7, 0.8],
        }
    )
    df_l_good = _build_raw_dfs()[1]
    cm, _ = _clean_excel(df_m_bad, df_l_good)
    assert len(cm) == 1
    assert cm["年月"].iloc[0] == pd.to_datetime("2025-12-01")


# ── load_data_from_bytes ───────────────────────────────────────


def test_load_data_from_bytes(sample_excel_bytes):
    from report_data import load_data_from_bytes

    df_m, df_l, df_csv = load_data_from_bytes(sample_excel_bytes)
    assert len(df_m) > 0
    assert len(df_l) > 0
    assert "社員數" in df_m.columns
    assert "開支比" in df_l.columns


def test_load_data_from_bytes_missing_sheet():
    from report_data import load_data_from_bytes
    import io
    import pandas as pd

    bad_buf = io.BytesIO()
    pd.DataFrame({"a": [1]}).to_excel(bad_buf, sheet_name="WrongSheet", index=False)
    bad_buf.seek(0)

    with pytest.raises(Exception):
        load_data_from_bytes(bad_buf.read())


def test_load_data_from_bytes_with_csv(sample_excel_bytes):
    import io
    from report_data import load_data_from_bytes

    csv_content = "年月,社號,社名,會計科目,會科名稱,當月金額\n11504,3403,海星,1311,放款,35180000\n11412,3403,海星,1311,放款,36030000\n"
    csv_bytes = io.BytesIO(csv_content.encode("utf-8-sig"))

    df_m, df_l, df_csv = load_data_from_bytes(sample_excel_bytes, csv_bytes.getvalue())
    assert not df_csv.empty
    assert "當月金額" in df_csv.columns


# ── extract_union_data ─────────────────────────────────────────


def test_extract_union_data(sample_excel_bytes):
    from report_data import load_data_from_bytes, extract_union_data

    df_m, df_l, df_csv = load_data_from_bytes(sample_excel_bytes)
    d = extract_union_data(df_m, df_l, df_csv, "3403")
    assert d["s_name"] == "海星"
    assert d["s_no"] == "3403"
    assert d["M0"] > 0
    assert d["S0"] > 0
    assert "status" in d
    assert "notes" in d
    assert "risk_count" in d
    assert "graceful_degradation" in d
    gd = d["graceful_degradation"]
    assert "lack_years" in gd
    assert "lack_csv" in gd
    assert "lack_recent" in gd
    assert "eProv_missing" in gd
    assert "eProv_no_ovd" in gd


def test_extract_union_data_not_found(sample_excel_bytes):
    from report_data import load_data_from_bytes, extract_union_data

    df_m, df_l, df_csv = load_data_from_bytes(sample_excel_bytes)
    with pytest.raises(ValueError, match="社號 9999 在社務資料中無數據"):
        extract_union_data(df_m, df_l, df_csv, "9999")


# ── compute_ovd_stats ──────────────────────────────────────────


def test_compute_ovd_stats(sample_excel_bytes):
    from report_data import load_data_from_bytes, extract_union_data, compute_ovd_stats

    df_m, df_l, df_csv = load_data_from_bytes(sample_excel_bytes)
    d = extract_union_data(df_m, df_l, df_csv, "3403")
    stats = compute_ovd_stats(d)
    assert "curr" in stats
    assert "avg12" in stats
    assert "trend" in stats
    assert "months_total" in stats
    assert stats["months_total"] > 0


def test_compute_ovd_stats_empty():
    from report_data import compute_ovd_stats

    d = {
        "df_l": pd.DataFrame(),
    }
    stats = compute_ovd_stats(d)
    assert stats["curr"] == 0
    assert stats["trend"] == "無資料"
    assert stats["prov_note"] == ""


# ── eProv_note ─────────────────────────────────────────────────


def test_extract_union_data_eProv_note_normal():
    from report_data import _clean_excel, extract_union_data

    df_m = pd.DataFrame(
        {
            "年月": ["11504"],
            "社號": ["3403"],
            "社名": ["海星"],
            "社員數": ["230"],
            "股金": ["7e7"],
            "貸放比": ["0.55"],
            "儲蓄率": ["0.89"],
        }
    )
    df_l = pd.DataFrame(
        {
            "年月": ["11504"],
            "社號": ["3403"],
            "社名": ["海星"],
            "開支比": ["0.98"],
            "逾放比": ["0.035"],
            "逾期貸款": ["250e4"],
            "提撥率": ["0.015"],
        }
    )
    cm, cl = _clean_excel(df_m, df_l)
    d = extract_union_data(cm, cl, pd.DataFrame(), "3403")
    assert d["eProv_note"] == ""


def test_extract_union_data_eProv_note_no_ovd():
    from report_data import _clean_excel, extract_union_data

    df_m = pd.DataFrame(
        {
            "年月": ["11504"],
            "社號": ["3403"],
            "社名": ["海星"],
            "社員數": ["230"],
            "股金": ["7e7"],
            "貸放比": ["0.55"],
            "儲蓄率": ["0.89"],
        }
    )
    df_l = pd.DataFrame(
        {
            "年月": ["11504"],
            "社號": ["3403"],
            "社名": ["海星"],
            "開支比": ["0.98"],
            "逾放比": ["0"],
            "逾期貸款": ["0"],
            "提撥率": ["0"],
        }
    )
    cm, cl = _clean_excel(df_m, df_l)
    d = extract_union_data(cm, cl, pd.DataFrame(), "3403")
    assert d["eProv_note"] == "無逾期"


def test_extract_union_data_eProv_note_missing():
    from report_data import _clean_excel, extract_union_data

    df_m = pd.DataFrame(
        {
            "年月": ["11504"],
            "社號": ["3403"],
            "社名": ["海星"],
            "社員數": ["230"],
            "股金": ["7e7"],
            "貸放比": ["0.55"],
            "儲蓄率": ["0.89"],
        }
    )
    df_l = pd.DataFrame(
        {
            "年月": ["11504"],
            "社號": ["3403"],
            "社名": ["海星"],
            "開支比": ["0.98"],
            "逾放比": ["0.035"],
            "逾期貸款": ["250e4"],
            "提撥率": [None],
        }
    )
    cm, cl = _clean_excel(df_m, df_l)
    d = extract_union_data(cm, cl, pd.DataFrame(), "3403")
    assert d["eProv_note"] == "資料缺失"


def test_clean_excel_no_ovd_flag_separate_from_missing():
    from report_data import _clean_excel

    df_m, df_l = _build_raw_dfs()
    df_l["提撥率"] = ["無逾期", None, "0.017"]  # 11504 / 11412 / 11312
    _, cl = _clean_excel(df_m, df_l)
    # 排序後依序為 11312、11412、11504
    assert cl["提撥率_無逾期"].tolist() == [False, False, True]
    assert cl["提撥率_缺失"].tolist() == [False, True, False]
    assert cl["提撥率"].tolist() == [0.017, 0.0, 0.0]


def test_extract_union_data_eProv_note_no_ovd_label_with_ovd():
    """網站標「無逾期」但逾放比 > 0 → 照網站顯示無逾期，不是資料缺失"""
    from report_data import _clean_excel, extract_union_data

    df_m = pd.DataFrame(
        {
            "年月": ["11504"],
            "社號": ["9001"],
            "社名": ["測試社"],
            "社員數": ["230"],
            "股金": ["7e7"],
            "貸放比": ["0.55"],
            "儲蓄率": ["0.89"],
        }
    )
    df_l = pd.DataFrame(
        {
            "年月": ["11504"],
            "社號": ["9001"],
            "社名": ["測試社"],
            "開支比": ["0.98"],
            "逾放比": ["0.035"],
            "逾期貸款": ["250e4"],
            "提撥率": ["無逾期"],
        }
    )
    cm, cl = _clean_excel(df_m, df_l)
    d = extract_union_data(cm, cl, pd.DataFrame(), "9001")
    assert d["eProv_note"] == "無逾期"


def test_compute_ovd_stats_prov_note():
    from report_data import compute_ovd_stats

    df_l = pd.DataFrame(
        {
            "年月": pd.to_datetime(["2026-04-01", "2025-12-01"]),
            "逾放比": [0.0, 0.0],
            "提撥率": [0.0, 0.0],
            "提撥率_缺失": [False, False],
        }
    )
    d = {"df_l": df_l}
    stats = compute_ovd_stats(d)
    assert stats["prov_note"] == "無逾期"


# ── 高提撥率照實呈現（選項 C：不標示異常，由看報告的人判斷）──


def test_extract_union_data_high_prov_passthrough():
    from report_data import _clean_excel, extract_union_data

    df_m = pd.DataFrame(
        {
            "年月": ["11504"],
            "社號": ["3403"],
            "社名": ["海星"],
            "社員數": ["230"],
            "股金": ["7e7"],
            "貸放比": ["0.55"],
            "儲蓄率": ["0.89"],
        }
    )
    df_l = pd.DataFrame(
        {
            "年月": ["11504"],
            "社號": ["3403"],
            "社名": ["海星"],
            "開支比": ["0.98"],
            "逾放比": ["0.035"],
            "逾期貸款": ["250e4"],
            "提撥率": ["71.3"],
        }
    )
    cm, cl = _clean_excel(df_m, df_l)
    d = extract_union_data(cm, cl, pd.DataFrame(), "3403")
    assert d["eProv"] == 71.3
    assert d["eProv_note"] == ""


def test_compute_ovd_stats_high_prov_passthrough():
    from report_data import compute_ovd_stats

    df_l = pd.DataFrame(
        {
            "年月": pd.to_datetime(["2026-04-01", "2025-12-01"]),
            "逾放比": [0.0042, 0.0040],
            "提撥率": [71.3, 70.0],
            "提撥率_缺失": [False, False],
        }
    )
    stats = compute_ovd_stats({"df_l": df_l})
    assert stats["prov_note"] == ""
    assert stats["prov_curr"] == 70.0


def test_extract_union_data_status_follows_latest_month():
    # 年底快照貸放比 0.20（舊基準會判資金閒置），最新月已回升 0.50：
    # 狀態必須跟最新走（穩健模範），而非去年底。
    from report_data import _clean_excel, extract_union_data

    months = ["11412"] + [f"1150{i}" for i in range(1, 9)]
    n = len(months)
    df_m = pd.DataFrame(
        {
            "年月": months,
            "社號": ["9901"] * n,
            "社名": ["驗證社"] * n,
            "社員數": [str(200 + 10 * i) for i in range(n)],
            "股金": [f"5.{i}e7" for i in range(n)],
            "貸放比": ["0.20", "0.24", "0.28", "0.32", "0.36", "0.40", "0.44", "0.47", "0.50"],
            "儲蓄率": ["0.85"] * n,
        }
    )
    df_l = pd.DataFrame(
        {
            "年月": months,
            "社號": ["9901"] * n,
            "社名": ["驗證社"] * n,
            "開支比": ["0.9"] * n,
            "逾放比": ["0.005"] * n,
            "逾期貸款": ["1e5"] * n,
            "提撥率": ["1.5"] * n,
        }
    )
    cm, cl = _clean_excel(df_m, df_l)
    d = extract_union_data(cm, cl, pd.DataFrame(), "9901")
    assert d["status"] == "✅ 穩健模範"
    assert d["reason_text"] == "各項指標均達標"


# ── compute_lending_rates：分母用毛放款 1311，不含 1319 備抵 ──


def _lending_csv():
    rows = []
    for m in range(1, 13):
        dt = pd.Timestamp(f"2025-{m:02d}-01")
        rows += [
            [dt, "3403", "4101", "利息收入", 100000.0],
            [dt, "3403", "1311", "信用放款", 30000000.0],
            [dt, "3403", "1319", "備抵呆帳", -5000000.0],
        ]
    rows += [
        [pd.Timestamp("2026-01-01"), "3403", "4101", "利息收入", 100000.0],
        [pd.Timestamp("2026-01-01"), "3403", "1311", "信用放款", 30000000.0],
    ]
    return pd.DataFrame(rows, columns=["年月", "社號", "會計科目", "會科名稱", "當月金額"])


def test_lending_rate_uses_gross_not_net():
    from report_data import compute_lending_rates

    rates = compute_lending_rates(_lending_csv())
    # 120萬 / 3000萬毛放款 = 4.0%；若誤含備抵會變成 4.8%
    assert rates == {2025: pytest.approx(4.0)}


def test_lending_rate_drops_partial_year():
    from report_data import compute_lending_rates

    rates = compute_lending_rates(_lending_csv())
    assert 2026 not in rates


def test_lending_rate_empty():
    from report_data import compute_lending_rates

    assert compute_lending_rates(pd.DataFrame()) == {}


def test_lending_rate_zero_balance_guarded():
    from report_data import compute_lending_rates

    df = _lending_csv()
    df.loc[df["會計科目"] == "1311", "當月金額"] = 0.0
    assert compute_lending_rates(df) == {}
