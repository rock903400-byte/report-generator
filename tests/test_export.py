import os
import pytest
import pandas as pd
from report_data import load_data_from_bytes, extract_union_data
from report_charts import generate_all_charts
from report_html import build_report
from report_export import export_pdf, export_excel

def test_export_excel_creates_file(tmp_path, sample_excel_bytes):
    df_m, df_l, df_csv = load_data_from_bytes(sample_excel_bytes)
    d = extract_union_data(df_m, df_l, df_csv, "3403")
    
    xlsx_path = os.path.join(tmp_path, "test_report.xlsx")
    export_excel(d, xlsx_path)
    
    assert os.path.exists(xlsx_path)
    assert os.path.getsize(xlsx_path) > 0

def test_export_excel_sheets_structure(tmp_path, sample_excel_bytes):
    df_m, df_l, df_csv = load_data_from_bytes(sample_excel_bytes)
    d = extract_union_data(df_m, df_l, df_csv, "3403")
    
    xlsx_path = os.path.join(tmp_path, "test_report_structure.xlsx")
    export_excel(d, xlsx_path)
    
    excel_file = pd.ExcelFile(xlsx_path)
    assert "社務指標" in excel_file.sheet_names
    assert "放款指標" in excel_file.sheet_names
    assert "KPI 摘要" in excel_file.sheet_names
    
    df1 = excel_file.parse("社務指標")
    assert list(df1.columns) == ["年月", "社員數", "股金", "貸放比", "儲蓄率"]
    assert len(df1) <= 12
    
    df2 = excel_file.parse("放款指標")
    assert list(df2.columns) == ["年月", "逾放比", "開支比", "提撥率"]
    assert len(df2) <= 12
    
    df3 = excel_file.parse("KPI 摘要")
    assert list(df3.columns) == ["指標項目", "數值", "說明"]
    assert len(df3) == 8

def test_export_excel_keeps_no_ovd_label(tmp_path, sample_excel_bytes):
    # 網站標「無逾期」的月份要照寫無逾期；網站空白的月份留白，都不可寫成 0
    df_m, df_l, df_csv = load_data_from_bytes(sample_excel_bytes)
    d = extract_union_data(df_m, df_l, df_csv, df_m["社號"].iloc[0])
    dl = d["df_l"].copy()
    last, prev = dl.index[-1], dl.index[-2]
    dl.loc[last, "提撥率"] = 0.0
    dl.loc[last, "提撥率_無逾期"] = True
    dl.loc[prev, "提撥率"] = 0.0
    dl.loc[prev, "提撥率_缺失"] = True
    d["df_l"] = dl
    d["eProv_note"] = "無逾期"

    xlsx_path = os.path.join(tmp_path, "test_no_ovd.xlsx")
    export_excel(d, xlsx_path)

    excel_file = pd.ExcelFile(xlsx_path)
    df2 = excel_file.parse("放款指標")
    assert df2["提撥率"].iloc[-1] == "無逾期"
    assert pd.isna(df2["提撥率"].iloc[-2])
    df3 = excel_file.parse("KPI 摘要")
    row = df3[df3["指標項目"] == "提撥率"].iloc[0]
    assert row["數值"] == "無逾期"
    assert row["說明"] == "協會網站原始標示"

def test_export_pdf_creates_file(tmp_path, sample_excel_bytes):
    df_m, df_l, df_csv = load_data_from_bytes(sample_excel_bytes)
    d = extract_union_data(df_m, df_l, df_csv, "3403")
    charts = generate_all_charts(d)
    html = build_report(d, charts)
    
    pdf_path = os.path.join(tmp_path, "test_report.pdf")
    export_pdf(html, pdf_path)
    
    assert os.path.exists(pdf_path)
    assert os.path.getsize(pdf_path) > 0

def test_export_pdf_with_empty_input(tmp_path):
    minimal_html = "<html><body><h1>Minimal Report</h1></body></html>"
    pdf_path = os.path.join(tmp_path, "test_minimal.pdf")
    export_pdf(minimal_html, pdf_path)

    assert os.path.exists(pdf_path)
    assert os.path.getsize(pdf_path) > 0


def test_export_excel_high_prov_shown_as_is(tmp_path, sample_excel_bytes):
    df_m, df_l, df_csv = load_data_from_bytes(sample_excel_bytes)
    df_l.loc[df_l["社號"] == "3403", "提撥率"] = 71.3
    d = extract_union_data(df_m, df_l, df_csv, "3403")
    assert d["eProv_note"] == ""

    xlsx_path = os.path.join(tmp_path, "test_high_prov.xlsx")
    export_excel(d, xlsx_path)

    kpi = pd.ExcelFile(xlsx_path).parse("KPI 摘要")
    prov_row = kpi[kpi["指標項目"] == "提撥率"].iloc[0]
    assert "7130.0%" in str(prov_row["數值"])
