"""Build the CSC-488 Big Data Analytics LMS submission package.

Generates:
  1. docs/figures/00_system_architecture.png  (graphical architecture diagram)
  2. submission/CSC-488_BDA_Project_Report_Zain_Huraira_Ali.docx  (formatted report)
  3. submission/CSC-488_BDA_Project_Zain_Huraira_Ali.zip          (LMS archive: report + code)
"""

from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

import matplotlib.patches as patches
import matplotlib.pyplot as plt
import pandas as pd
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

FIGURES_DIR = PROJECT_ROOT / "docs" / "figures"
GOLD_DIR = PROJECT_ROOT / "data" / "gold"
SUBMISSION_DIR = PROJECT_ROOT / "submission"

REPORT_DOCX = SUBMISSION_DIR / "CSC-488_BDA_Project_Report_Zain_Huraira_Ali.docx"
SUBMISSION_ZIP = SUBMISSION_DIR / "CSC-488_BDA_Project_Zain_Huraira_Ali.zip"

NAVY = RGBColor(0x1B, 0x36, 0x5D)
OCHRE = RGBColor(0xB4, 0x53, 0x09)
INK = RGBColor(0x1F, 0x24, 0x2B)
MUTED = RGBColor(0x5A, 0x62, 0x6E)


# =============================================================================
# 1. GRAPHICAL SYSTEM ARCHITECTURE DIAGRAM
# =============================================================================
def build_architecture_diagram() -> Path:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    out = FIGURES_DIR / "00_system_architecture.png"

    fig, ax = plt.subplots(figsize=(13.5, 6.2))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 56)
    ax.axis("off")
    fig.patch.set_facecolor("white")

    ax.text(
        50, 53.2,
        "System Architecture: Medallion Lakehouse & Distributed Spark Analytics Pipeline",
        ha="center", va="center", fontsize=14, fontweight="bold", color="#1B365D",
    )
    ax.text(
        50, 50.4,
        "NYC Yellow Taxi Big Data Analytics (Jan–Jun 2024 · 20.33M Raw Records → 19.60M Valid Trips)",
        ha="center", va="center", fontsize=10, color="#5A626E",
    )

    def draw_box(x, y, w, h, title, body, fc, ec, title_c="#1B365D"):
        box = patches.FancyBboxPatch(
            (x, y), w, h, boxstyle="round,pad=0.6,rounding_size=1.2",
            facecolor=fc, edgecolor=ec, linewidth=1.6,
        )
        ax.add_patch(box)
        ax.text(x + w / 2, y + h - 2.3, title, ha="center", va="top", fontsize=9.8, fontweight="bold", color=title_c)
        ax.text(x + w / 2, y + h - 5.2, body, ha="center", va="top", fontsize=8.3, color="#2C323A", linespacing=1.35)

    def arrow(x1, y1, x2, y2, label=""):
        ax.annotate(
            "", xy=(x2, y2), xytext=(x1, y1),
            arrowprops=dict(arrowstyle="-|>,head_length=0.6,head_width=0.35", color="#475569", lw=1.6),
        )
        if label:
            ax.text((x1 + x2) / 2, (y1 + y2) / 2 + 1.1, label, ha="center", va="bottom", fontsize=7.8, color="#475569", fontweight="bold")

    # Layer 1: Data Sources & Bronze
    draw_box(
        2, 26, 20, 20,
        "1. BRONZE (Raw Data)",
        "NYC TLC Public Parquet\n(Jan–Jun 2024 · 20.33M rows)\n\ntaxi_zone_lookup.csv\n(265 NYC Zones)\n\nnyc_taxi_zones.geojson\n(263 zone polygons)",
        "#FEF3C7", "#D97706", "#92400E",
    )

    # Layer 2: Distributed Apache Spark Cluster (Docker)
    cluster_bg = patches.FancyBboxPatch(
        (26, 22), 25, 25, boxstyle="round,pad=0.6,rounding_size=1.4",
        facecolor="#EFF6FF", edgecolor="#1D4ED8", linewidth=1.8, linestyle="--",
    )
    ax.add_patch(cluster_bg)
    ax.text(38.5, 45.6, "2. APACHE SPARK CLUSTER (Docker)", ha="center", va="top", fontsize=9.8, fontweight="bold", color="#1E40AF")

    draw_box(27.8, 36.2, 21.4, 7.2, "Spark Master (spark://7077)", "Driver 1.5 GiB · Web UI :8080\npreprocess.py & aggregate_gold.py", "#FFFFFF", "#3B82F6", "#1E40AF")
    draw_box(27.8, 24.0, 9.9, 10.2, "Worker 1", "2 Cores · 3 GiB\nValidity Filter\nImputation", "#FFFFFF", "#60A5FA", "#1E40AF")
    draw_box(39.3, 24.0, 9.9, 10.2, "Worker 2", "2 Cores · 3 GiB\nComposite Dedup\nZone Broadcast Join", "#FFFFFF", "#60A5FA", "#1E40AF")

    # Layer 3: Silver & Gold Storage
    draw_box(
        55, 34, 19, 12.5,
        "3. SILVER (Cleaned)",
        "19.60M Valid Trips\nPartitioned Parquet\n(by pickup_month)\n96.39% retained",
        "#F1F5F9", "#475569", "#1E293B",
    )
    draw_box(
        55, 18.5, 19, 13.0,
        "4. GOLD (Serving)",
        "7 Pre-Aggregated Tables\n500k Stratified Sample\nAudit & Stats JSONs\nBenchmarks Parquet",
        "#ECFDF5", "#15803D", "#166534",
    )

    # Layer 4: Analytics & Interactive Frontend
    draw_box(
        78, 33, 20, 13.5,
        "5. ANALYTICS & STATS",
        "Python · NumPy · Pandas\nSciPy Hypothesis Tests\n(Mann-Whitney & Kruskal)\n7 High-DPI Report Charts",
        "#FFF7ED", "#C2410C", "#9A3412",
    )
    draw_box(
        78, 16.5, 20, 14.0,
        "6. INTERACTIVE UI",
        "Streamlit Dashboard\nPyDeck 3D WebGL Map\nApache ECharts Graphs\n4 Driver Story Chapters",
        "#F5F3FF", "#6D28D9", "#5B21B6",
    )

    # Bottom Bar: Performance Benchmarking Loop
    draw_box(
        14, 3.5, 72, 10.5,
        "PERFORMANCE EVALUATION HARNESS (1M · 5M · 10M · 20M Rows × 3 Workloads × 3 Runs)",
        "Conventional Single-Process Python/Pandas (psutil peak RSS)   vs.   Distributed PySpark (Docker 1 Master + 2 Workers)\n"
        "Workloads: (1) ETL & Cleaning   |   (2) Dimension Join + Aggregation   |   (3) Window & Ranking (3.78× Spark Speedup at 20M)",
        "#F8FAFC", "#334155", "#0F172A",
    )

    # Arrows
    arrow(22.6, 36, 25.4, 36, "Ingest")
    arrow(51.6, 40, 54.4, 40, "Write")
    arrow(64.5, 33.4, 64.5, 32.1)
    arrow(51.6, 25, 54.4, 25, "Aggregate")
    arrow(74.6, 28, 77.4, 38)
    arrow(74.6, 23.5, 77.4, 23.5, "Serve")
    arrow(38.5, 21.4, 38.5, 14.6)
    ax.text(44.2, 17.8, "Spark Bench", ha="center", va="center", fontsize=7.8, color="#475569", fontweight="bold")
    arrow(64.5, 14.6, 64.5, 17.9)
    ax.text(70.5, 16.2, "Save Results", ha="center", va="center", fontsize=7.8, color="#475569", fontweight="bold")

    fig.tight_layout()
    fig.savefig(out, dpi=220, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"[ok] Saved architecture diagram: {out}")
    return out


# =============================================================================
# 2. WORD (.DOCX) REPORT HELPERS
# =============================================================================
def set_cell_bg(cell, hex_color: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def set_cell_margins(cell, top=80, bottom=80, left=120, right=120) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for m, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        node = OxmlElement(f"w:{m}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def add_page_number(run) -> None:
    fldChar1 = parse_xml(r'<w:fldChar %s w:fldCharType="begin"/>' % nsdecls("w"))
    instrText = parse_xml(r'<w:instrText %s xml:space="preserve"> PAGE </w:instrText>' % nsdecls("w"))
    fldChar2 = parse_xml(r'<w:fldChar %s w:fldCharType="separate"/>' % nsdecls("w"))
    fldChar3 = parse_xml(r'<w:fldChar %s w:fldCharType="end"/>' % nsdecls("w"))
    run._r.append(fldChar1)
    run._r.append(instrText)
    run._r.append(fldChar2)
    run._r.append(fldChar3)


def add_heading_styled(doc: Document, text: str, level: int = 1):
    p = doc.add_heading(text, level=level)
    for run in p.runs:
        run.font.name = "Calibri"
        run.font.color.rgb = NAVY if level <= 2 else OCHRE
    p.paragraph_format.space_before = Pt(14 if level == 1 else 10)
    p.paragraph_format.space_after = Pt(5)
    return p


def add_body(doc: Document, text: str, bold_prefix: str | None = None, space_after: int = 6):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.15
    if bold_prefix:
        r0 = p.add_run(bold_prefix)
        r0.bold = True
        r0.font.name = "Calibri"
        r0.font.size = Pt(10.5)
        r0.font.color.rgb = INK
    r = p.add_run(text)
    r.font.name = "Calibri"
    r.font.size = Pt(10.5)
    r.font.color.rgb = INK
    return p


def add_bullet(doc: Document, bold_prefix: str, text: str):
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.15
    r0 = p.add_run(bold_prefix)
    r0.bold = True
    r0.font.name = "Calibri"
    r0.font.size = Pt(10.5)
    r0.font.color.rgb = INK
    r = p.add_run(text)
    r.font.name = "Calibri"
    r.font.size = Pt(10.5)
    r.font.color.rgb = INK
    return p


def add_styled_table(doc: Document, headers: list[str], rows: list[list[str]]) -> None:
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.style = "Table Grid"

    # Header row
    hdr_cells = tbl.rows[0].cells
    for i, h in enumerate(headers):
        hdr_cells[i].text = ""
        p = hdr_cells[i].paragraphs[0]
        r = p.add_run(h)
        r.bold = True
        r.font.name = "Calibri"
        r.font.size = Pt(9.5)
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        set_cell_bg(hdr_cells[i], "1B365D")
        set_cell_margins(hdr_cells[i], top=90, bottom=90, left=110, right=110)

    # Data rows
    for r_idx, row in enumerate(rows):
        cells = tbl.rows[r_idx + 1].cells
        bg = "F5F7FA" if r_idx % 2 == 1 else "FFFFFF"
        for c_idx, val in enumerate(row):
            cells[c_idx].text = ""
            p = cells[c_idx].paragraphs[0]
            r = p.add_run(str(val))
            r.font.name = "Calibri"
            r.font.size = Pt(9.2)
            r.font.color.rgb = INK
            set_cell_bg(cells[c_idx], bg)
            set_cell_margins(cells[c_idx], top=65, bottom=65, left=110, right=110)

    p_sp = doc.add_paragraph()
    p_sp.paragraph_format.space_after = Pt(4)


def add_code_listing(doc: Document, title: str, code: str, explanation: str) -> None:
    p_t = doc.add_paragraph()
    p_t.paragraph_format.space_before = Pt(6)
    p_t.paragraph_format.space_after = Pt(2)
    rt = p_t.add_run(title)
    rt.bold = True
    rt.font.name = "Calibri"
    rt.font.size = Pt(10)
    rt.font.color.rgb = NAVY

    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.rows[0].cells[0]
    set_cell_bg(cell, "F3F4F6")
    set_cell_margins(cell, top=100, bottom=100, left=140, right=140)
    p = cell.paragraphs[0]
    p.paragraph_format.line_spacing = 1.05
    r = p.add_run(code.strip())
    r.font.name = "Consolas"
    r.font.size = Pt(8.5)
    r.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B)

    add_body(doc, explanation, bold_prefix="Explanation: ", space_after=8)


def add_figure(doc: Document, img_path: Path, caption: str, width_in: float = 6.2) -> None:
    if not img_path.exists():
        return
    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.space_before = Pt(6)
    p_img.paragraph_format.space_after = Pt(2)
    p_img.add_run().add_picture(str(img_path), width=Inches(width_in))

    p_cap = doc.add_paragraph()
    p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_cap.paragraph_format.space_after = Pt(10)
    rc = p_cap.add_run(caption)
    rc.italic = True
    rc.font.name = "Calibri"
    rc.font.size = Pt(9.2)
    rc.font.color.rgb = MUTED


# =============================================================================
# 3. BUILD FORMATTED CSC-488 REPORT (.DOCX)
# =============================================================================
def build_report_docx() -> Path:
    SUBMISSION_DIR.mkdir(parents=True, exist_ok=True)
    doc = Document()

    # Page margins
    for sec in doc.sections:
        sec.top_margin = Inches(0.85)
        sec.bottom_margin = Inches(0.85)
        sec.left_margin = Inches(0.9)
        sec.right_margin = Inches(0.9)
        sec.different_first_page_header_footer = True

        # Running header & footer (pages 2+)
        hdr = sec.header.paragraphs[0]
        hdr.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        rh = hdr.add_run("CSC-488 Big Data Analytics | NYC Yellow Taxi Driver Economics & Spark Benchmark")
        rh.font.name = "Calibri"
        rh.font.size = Pt(8.5)
        rh.font.color.rgb = MUTED

        ftr = sec.footer.paragraphs[0]
        ftr.alignment = WD_ALIGN_PARAGRAPH.CENTER
        rf1 = ftr.add_run("Page ")
        rf1.font.name = "Calibri"
        rf1.font.size = Pt(8.5)
        rf1.font.color.rgb = MUTED
        rf2 = ftr.add_run()
        rf2.font.name = "Calibri"
        rf2.font.size = Pt(8.5)
        rf2.font.color.rgb = MUTED
        add_page_number(rf2)

    # -------------------------------------------------------------------------
    # COVER / TITLE PAGE
    # -------------------------------------------------------------------------
    p_course = doc.add_paragraph()
    p_course.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_course.paragraph_format.space_before = Pt(28)
    r = p_course.add_run("SEMESTER PROJECT REPORT\n")
    r.bold = True
    r.font.name = "Calibri"
    r.font.size = Pt(13)
    r.font.color.rgb = OCHRE
    r2 = p_course.add_run("CSC-488 · Big Data Analytics")
    r2.bold = True
    r2.font.name = "Calibri"
    r2.font.size = Pt(16)
    r2.font.color.rgb = NAVY

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_before = Pt(34)
    p_title.paragraph_format.space_after = Pt(10)
    rt = p_title.add_run("When and Where Should an NYC Taxi Driver Work?")
    rt.bold = True
    rt.font.name = "Calibri"
    rt.font.size = Pt(24)
    rt.font.color.rgb = NAVY

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.space_after = Pt(36)
    rs = p_sub.add_run(
        "A Distributed Big Data Analytics Study of 20.33 Million NYC Yellow Taxi Trips (Jan–Jun 2024)\n"
        "Comparing Single-Process Python/Pandas Against a Multi-Worker Apache Spark Cluster"
    )
    rs.font.name = "Calibri"
    rs.font.size = Pt(11.5)
    rs.font.color.rgb = MUTED

    # Group Members Table
    add_styled_table(
        doc,
        ["Student Name", "Enrollment Number", "Primary Role"],
        [
            ["Zain Kashif", "01-135232-107", "System Architecture, Docker Spark Cluster & Benchmarking"],
            ["Huraira Minhas", "01-135232-030", "Data Acquisition, Preprocessing Pipeline & Data Quality Audit"],
            ["Ali Raza", "01-135232-063", "Statistical Analysis, Visualizations & Interactive Dashboard"],
        ],
    )

    p_meta = doc.add_paragraph()
    p_meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_meta.paragraph_format.space_before = Pt(28)
    p_meta.paragraph_format.line_spacing = 1.4
    meta_lines = [
        ("Submitted To: ", "Ms. Iqra Javed (Faculty — Big Data Analytics)\n"),
        ("Course Code: ", "CSC-488\n"),
        ("Semester: ", "Fall 2026\n"),
        ("Submission Date: ", "16th December 2026\n"),
        ("GitHub Repository: ", "https://github.com/D3MONOXXIZZ/BDA-Project"),
    ]
    for lbl, val in meta_lines:
        rl = p_meta.add_run(lbl)
        rl.bold = True
        rl.font.name = "Calibri"
        rl.font.size = Pt(11)
        rl.font.color.rgb = NAVY
        rv = p_meta.add_run(val)
        rv.font.name = "Calibri"
        rv.font.size = Pt(11)
        rv.font.color.rgb = INK

    doc.add_page_break()

    # -------------------------------------------------------------------------
    # ABSTRACT
    # -------------------------------------------------------------------------
    add_heading_styled(doc, "Abstract", level=1)
    add_body(
        doc,
        "Every shift, New York City Yellow Taxi drivers face a high-stakes operational dilemma: whether to chase busy "
        "Manhattan rush-hour crowds, wait for airport runs at JFK and LaGuardia, or cruise outer boroughs for street hails. "
        "Answering this question reliably requires processing tens of millions of noisy, real-world trip records—a scale where "
        "conventional single-process analytics tools encounter severe memory and execution bottlenecks. In this project, we "
        "design and evaluate an end-to-end Big Data Analytics system over 20,332,093 raw NYC Yellow Taxi trip records "
        "(January–June 2024) enriched with 265 official NYC Taxi Zones. Using a Medallion Lakehouse architecture (Bronze, "
        "Silver, Gold) deployed on a containerized multi-worker Apache Spark 3.5.3 cluster (1 Master, 2 Workers), we enforce "
        "domain-grounded preprocessing rules that filter 734,447 corrupt records (3.61%), audit and impute 1,975,985 vendor-null "
        "records (9.72%), and retain 19,597,646 Valid Trips representing $549.94M in Gross Charge. Exploratory and inferential "
        "statistical analysis (Python, NumPy, Pandas, SciPy) reveals that busy Manhattan afternoon rush hour (1:00–6:00 PM) is "
        "an earnings trap: average speeds collapse by 54.6% from 18.78 mph (4 AM) to 8.53 mph (3 PM), lowering driver pay per "
        "active minute ($1.69/min Peak vs. $1.73/min Off-Peak) despite a statistically significant +1.39% rush-hour tip bonus "
        "(Mann-Whitney p < 1e-300). By contrast, airport runs generate $121.63/active hour (+22.8% over street hails at "
        "$99.07/hr), and Queens captures 22.67% of citywide revenue from just 8.72% of trips. Finally, controlled scaling "
        "benchmarks from 1M to 20M rows demonstrate that Apache Spark crosses over Pandas between 1M and 5M rows, achieving a "
        "3.78x speedup on window-ranking analytics at 20M rows (3.33s vs. 12.60s) while avoiding Pandas' 11.12 GB RAM ceiling. "
        "All findings are delivered through an interactive 4-chapter Streamlit dashboard featuring 3D WebGL PyDeck maps and "
        "Apache ECharts visualizations.",
    )

    # -------------------------------------------------------------------------
    # 1. INTRODUCTION
    # -------------------------------------------------------------------------
    add_heading_styled(doc, "1. Introduction", level=1)

    add_heading_styled(doc, "1.1 Problem Statement", level=2)
    add_body(
        doc,
        "Urban taxi drivers and fleet dispatchers rely heavily on intuition when choosing where and when to work. "
        "Conventional wisdom says that driving in Midtown Manhattan during busy weekday rush hours maximizes income because "
        "passengers are plentiful and meters tick continuously. However, heavy congestion cuts vehicle speeds to a crawl, "
        "reducing trip turnover, while outer-borough neighborhoods (Brooklyn, the Bronx, and Staten Island) suffer from "
        "chronic Yellow Cab scarcity. Simultaneously, raw municipal taxi meter logs contain millions of missing fields, "
        "negative fares, zero-mile glitches, and unrecorded cash tips that distort naive spreadsheet analyses.",
    )
    add_body(
        doc,
        "This project addresses a clear, relatable real-world problem: When and where should an NYC Yellow Taxi driver work "
        "to maximize active earnings—and what distributed Big Data infrastructure is needed to measure this reliably across "
        "20+ million trip records?",
    )

    add_heading_styled(doc, "1.2 Project Objectives", level=2)
    add_bullet(doc, "Data Preprocessing & Auditing: ", "Build a transparent, reproducible pipeline that cleans 20.33M raw records, logs exact drop counts per validity rule, imputes missing vendor columns, and removes composite-key duplicates.")
    add_bullet(doc, "Distributed Processing: ", "Deploy a genuine multi-worker Apache Spark cluster via Docker Compose (1 Master + 2 Workers) implementing a Medallion Lakehouse (Bronze -> Silver -> Gold).")
    add_bullet(doc, "Statistical Analytics: ", "Use Python, NumPy, Pandas, and SciPy to quantify driver hourly earnings, fare distributions, correlations, and formal hypothesis tests (Mann-Whitney U, Welch's t-test, Kruskal-Wallis H, One-Way ANOVA).")
    add_bullet(doc, "Performance Evaluation: ", "Benchmark conventional single-process Pandas against distributed PySpark across 1M, 5M, 10M, and 20M rows on 3 workloads (3 runs each) for wall-clock latency and peak RAM.")
    add_bullet(doc, "Interactive Storytelling Frontend: ", "Deliver an interactive Streamlit web application powered by 3D WebGL PyDeck and Apache ECharts organized around four plain-English driver questions.")

    add_heading_styled(doc, "1.3 Dataset Overview", level=2)
    add_body(
        doc,
        "We use the official New York City Taxi & Limousine Commission (TLC) Yellow Taxi Trip Records for H1 2024 "
        "(January–June 2024), consisting of 6 monthly Parquet files totaling 341.9 MB compressed and 20,332,093 raw rows "
        "across 19 features (timestamps, pickup/dropoff Taxi Zone IDs, distance, passenger count, payment type, itemized "
        "metered fare, tips, tolls, surcharges, and gross charge). Records are enriched with taxi_zone_lookup.csv (265 official "
        "zones mapped to boroughs) and nyc_taxi_zones.geojson (263 zone polygons for 3D geospatial mapping).",
    )

    # -------------------------------------------------------------------------
    # 2. METHODOLOGY
    # -------------------------------------------------------------------------
    add_heading_styled(doc, "2. Methodology", level=1)

    add_heading_styled(doc, "2.1 System Architecture", level=2)
    add_body(
        doc,
        "To achieve both distributed scalability and sub-second interactive dashboard performance, we designed a Medallion "
        "Lakehouse architecture running Apache Spark 3.5.3 inside Docker Compose (1 Spark Master + 2 Spark Workers with 2 CPU "
        "cores and 3 GiB RAM each). Containerizing Spark avoids Windows winutils.exe workarounds and Python 3.14 compatibility "
        "conflicts while delivering genuine multi-worker parallelism. Spark transforms Bronze raw Parquet into a clean, "
        "month-partitioned Silver layer and then computes 7 compact Gold analytical tables plus a 500k-row stratified sample "
        "for SciPy statistical testing and Streamlit rendering.",
    )
    add_figure(
        doc,
        FIGURES_DIR / "00_system_architecture.png",
        "Figure 1: End-to-end Medallion Lakehouse, Docker Apache Spark Cluster, Benchmarking Harness, and Streamlit Frontend.",
        width_in=6.4,
    )

    add_heading_styled(doc, "2.2 Canonical Domain Definitions", level=2)
    add_body(
        doc,
        "To prevent metric contradictions between Spark jobs, Pandas analysis, and the dashboard, all domain vocabulary is "
        "standardized in GLOSSARY.md. In particular, cash tips are never logged by NYC taximeters (tip_amount = $0.00 on cash "
        "rides), so Credit Card Tip Rate is strictly defined as tip_amount / fare_amount over credit-card trips (payment_type = 1). "
        "Peak Window is defined as weekday commuter hours (Mon–Fri, 07:00–09:59 and 16:00–19:59).",
    )

    add_heading_styled(doc, "2.3 Distributed Data Preprocessing (Bronze -> Silver)", level=2)
    add_body(
        doc,
        "Rather than applying blind IQR clipping (which falsely removes legitimate long-distance airport trips), we apply "
        "physics- and domain-grounded validity rules in src/spark_jobs/preprocess.py, audit pre-imputation missingness in a "
        "single pass, impute missing vendor fields (passenger_count -> median 1; RatecodeID -> mode 1; store_and_fwd_flag -> 'N'; "
        "surcharges -> 0.0), deduplicate on a 7-column composite trip key, and broadcast-join pickup/dropoff borough and zone names.",
    )

    add_code_listing(
        doc,
        "Listing 1: Domain-Grounded Validity Filtering & Broadcast Zone Enrichment (src/spark_jobs/preprocess.py)",
        """df = raw_df.withColumn(
    "duration_min",
    (F.unix_timestamp("tpep_dropoff_datetime") - F.unix_timestamp("tpep_pickup_datetime")) / 60.0,
).withColumn(
    "avg_speed_mph",
    F.when(F.col("duration_min") > 0, F.col("trip_distance") / (F.col("duration_min") / 60.0)),
)
# Apply physical & financial validity bounds, impute vendor nulls, deduplicate on 7-col key,
# and enrich with Taxi Zones via broadcast join (avoids expensive shuffle across workers)
enriched_df = (
    dedup_df.join(F.broadcast(pu_zones), on="PULocationID", how="left")
            .join(F.broadcast(do_zones), on="DOLocationID", how="left")
            .withColumn("credit_card_tip_rate",
                F.when(F.col("payment_type") == 1, F.col("tip_amount") / F.col("fare_amount")))
)
enriched_df.write.mode("overwrite").partitionBy("pickup_month").parquet(silver_path)""",
        "This PySpark transformation derives trip duration and average speed, enforces physical bounds (positive fares up to "
        "$500, distance 0.01–100 mi, duration 1–180 min, speed <= 80 mph), and uses F.broadcast() on the 265-row zone lookup "
        "table so all 19.6M trip rows are enriched in memory without a costly network shuffle.",
    )

    add_heading_styled(doc, "2.4 Benchmark & Statistical Evaluation Methodology", level=2)
    add_body(
        doc,
        "For fair performance evaluation, both conventional Pandas (src/conventional/benchmark_pandas.py) and distributed "
        "PySpark (src/spark_jobs/benchmark_spark.py) read identical harmonized Parquet input slices of 1M, 5M, 10M, and 20M "
        "rows across three workloads—(1) ETL & Cleaning, (2) Dimension Join + Heavy Aggregation, and (3) Window & Ranking "
        "Analytics—executed 3 times each to record median, min, and max wall-clock time alongside peak memory usage.",
    )
    add_code_listing(
        doc,
        "Listing 2: Window & Ranking Benchmark Workload in PySpark (src/spark_jobs/benchmark_spark.py)",
        """w_roll = Window.partitionBy("pickup_borough").orderBy("pickup_date", "pickup_hour").rowsBetween(-2, 0)
rolled = hourly.withColumn("rolling_3h_trips", F.avg("trips").over(w_roll))

w_rank = Window.partitionBy("pickup_borough").orderBy(F.desc("gross_charge"))
top5 = zone_rev.withColumn("rnk", F.dense_rank().over(w_rank)).filter(F.col("rnk") <= 5)""",
        "This workload mirrors real-time fleet monitoring: computing a 3-hour rolling demand average per borough alongside "
        "dense-ranking the top 5 highest-grossing Taxi Zones per borough. Spark executes both window partitions in parallel "
        "across worker executors, whereas Pandas must sort and group sequentially on a single CPU thread.",
    )

    # -------------------------------------------------------------------------
    # 3. EVALUATION
    # -------------------------------------------------------------------------
    add_heading_styled(doc, "3. Evaluation", level=1)

    add_heading_styled(doc, "3.1 Data Quality & Preprocessing Audit", level=2)
    add_body(
        doc,
        "Across 20,332,093 raw records, 734,447 records (3.61%) failed physical or financial validity checks, leaving "
        "19,597,646 Valid Trips (96.39% retention). Pre-imputation analysis also uncovered a clean vendor reporting pattern: "
        "exactly 1,975,985 rows (9.72%) were simultaneously null across passenger_count, RatecodeID, store_and_fwd_flag, "
        "congestion_surcharge, and Airport_fee, while core fare and timestamp fields had 0.00% nulls. Additionally, 13.48% "
        "of trips were paid in cash with $0.00 recorded tips, confirming the necessity of our credit-card-only tip rate metric.",
    )
    add_styled_table(
        doc,
        ["Preprocessing Stage", "Records Dropped", "Records Remaining", "% of Raw"],
        [
            ["Raw records ingested (Jan–Jun 2024)", "0", "20,332,093", "100.00%"],
            ["Out-of-window timestamps", "6,216", "20,325,877", "99.97%"],
            ["Invalid fare or gross charge", "323,824", "20,002,053", "98.38%"],
            ["Invalid trip distance (<=0 or >100 mi)", "333,530", "19,668,523", "96.74%"],
            ["Invalid trip duration (<1 or >180 min)", "70,249", "19,598,274", "96.39%"],
            ["Impossible average speed (>80 mph)", "627", "19,597,647", "96.39%"],
            ["Composite-key duplicates removed", "1", "19,597,646", "96.39%"],
            ["Valid Trips retained (Silver Layer)", "734,447 total", "19,597,646", "96.39%"],
        ],
    )
    add_figure(doc, FIGURES_DIR / "01_data_quality_audit.png", "Figure 2: Preprocessing funnel from 20.33M raw records to 19.60M Valid Trips and breakdown of rejected anomalies.", width_in=6.2)

    add_heading_styled(doc, "3.2 Answering the Driver's Dilemma: Exploratory & Statistical Findings", level=2)
    add_body(
        doc,
        "Full-dataset Gold aggregates ($549.94M total Gross Charge, $19.28 avg Metered Fare, 25.27% Credit Card Tip Rate) "
        "combined with our 499,856-row stratified sample directly answer where and when a taxi driver earns the most:",
    )
    add_styled_table(
        doc,
        ["Driver Segment (Stratified Sample, n = 499,856)", "Avg Total Bill", "Avg Speed", "Avg Duration", "Active Pay / Hour"],
        [
            ["Airport Pickups (JFK / LaGuardia)", "$76.38", "23.08 mph", "37.7 min", "$121.63 / hr"],
            ["Street Hails (Non-Airport)", "$24.12", "10.06 mph", "14.6 min", "$99.07 / hr"],
            ["Peak Rush Hour (Mon–Fri 7–9 & 16–19)", "$28.45", "9.93 mph", "16.8 min", "$101.36 / hr ($1.69/min)"],
            ["Off-Peak Hours", "$27.89", "11.50 mph", "16.1 min", "$103.67 / hr ($1.73/min)"],
        ],
    )
    add_figure(doc, FIGURES_DIR / "07_traffic_vs_demand.png", "Figure 3: The Rush-Hour Trap — Manhattan average cab speed drops 54.6% (18.8 mph to 8.5 mph) right as afternoon demand surges.", width_in=6.2)
    add_figure(doc, FIGURES_DIR / "02_temporal_demand_heatmap.png", "Figure 4: Temporal demand heatmap across Day of Week and Hour of Day (Jan–Jun 2024).", width_in=6.2)
    add_figure(doc, FIGURES_DIR / "03_borough_zone_revenue.png", "Figure 5: Gross Charge by Pickup Borough and Top 10 Pickup Taxi Zones (JFK $70.9M and LaGuardia $42.4M lead all zones).", width_in=6.2)
    add_figure(doc, FIGURES_DIR / "04_fare_tip_distributions.png", "Figure 6: Metered Fare, Trip Distance, and Credit Card Tip Rate distributions comparing Peak and Off-Peak windows.", width_in=6.3)
    add_figure(doc, FIGURES_DIR / "05_correlation_matrix.png", "Figure 7: Pearson correlation matrix across trip features (fare_amount vs. total_amount r = 0.98; distance vs. fare r = 0.94).", width_in=5.2)

    add_heading_styled(doc, "3.3 Inferential Hypothesis Tests (SciPy · alpha = 0.05)", level=2)
    add_styled_table(
        doc,
        ["Hypothesis Test", "Test Statistic", "p-value", "Effect Size", "Decision & Driver Meaning"],
        [
            [
                "Credit Card Tip Rate: Peak vs. Off-Peak (n = 380,933)",
                "Mann-Whitney U = 1.67e10; Welch t = 43.36",
                "< 1e-300",
                "Cohen's d = 0.160",
                "Reject H0: Peak median is +1.39% higher (27.02% vs 25.63%), but traffic still erodes hourly pay.",
            ],
            [
                "Metered Fare per Mile across NYC Boroughs",
                "Kruskal-Wallis H = 93,112.1; ANOVA F = 12,666.4",
                "< 1e-300",
                "Epsilon^2 = 0.187 (Large)",
                "Reject H0: Manhattan costs $7.58/mi median vs. $4.14/mi in Queens (1.83x congestion penalty).",
            ],
        ],
    )

    add_heading_styled(doc, "3.4 Performance Evaluation: Conventional Pandas vs. Distributed Spark", level=2)
    add_body(
        doc,
        "Table 4 and Figure 8 summarize median wall-clock execution times (3 runs each) and peak memory footprints across "
        "1M, 5M, 10M, and 20M rows. Three critical systems findings emerge: (1) on Window & Ranking, Spark crosses over Pandas "
        "between 1M and 5M rows (1.73x) and scales to a 3.78x speedup at 20M rows (3.33s vs. 12.60s); (2) on ETL & Cleaning, "
        "Pandas climbs linearly to 11.12 GB peak RSS (73% of host RAM—close to out-of-memory failure), whereas Spark executes "
        "within bounded 2 x 3 GiB worker containers; and (3) on write-heavy ETL, Docker Desktop's WSL2 9P host-NTFS bind mount "
        "introduces serialization overhead for Spark that disappears on native HDFS/S3 storage.",
    )
    add_styled_table(
        doc,
        ["Rows", "Workload", "Pandas Median (s)", "Spark Median (s)", "Spark Speedup", "Pandas Peak RSS (MB)", "Spark Driver+Store (MB)"],
        [
            ["1M", "ETL & Cleaning", "2.64", "10.47", "0.25x", "788", "123"],
            ["1M", "Join & Aggregation", "1.67", "3.82", "0.44x", "382", "112"],
            ["1M", "Window & Ranking", "0.72", "1.52", "0.47x", "328", "142"],
            ["5M", "ETL & Cleaning", "14.49", "19.35", "0.75x", "3,046", "134"],
            ["5M", "Join & Aggregation", "4.72", "5.24", "0.90x", "1,225", "154"],
            ["5M", "Window & Ranking", "3.15", "1.82", "1.73x", "995", "141"],
            ["10M", "ETL & Cleaning", "30.52", "55.11", "0.55x", "5,686", "153"],
            ["10M", "Join & Aggregation", "8.31", "7.82", "1.06x", "2,139", "171"],
            ["10M", "Window & Ranking", "6.11", "2.07", "2.95x", "1,833", "141"],
            ["20M", "ETL & Cleaning", "67.18", "163.64", "0.41x", "11,122", "131"],
            ["20M", "Join & Aggregation", "16.60", "17.18", "0.97x", "4,446", "161"],
            ["20M", "Window & Ranking", "12.60", "3.33", "3.78x", "3,106", "231"],
        ],
    )
    add_figure(doc, FIGURES_DIR / "06_performance_evaluation.png", "Figure 8: Conventional Pandas vs. Distributed PySpark scaling curves across 1M to 20M rows and 3 workloads.", width_in=6.3)

    add_heading_styled(doc, "3.5 Interactive Storytelling Dashboard", level=2)
    add_body(
        doc,
        "The frontend (app/dashboard.py) is built with Streamlit, 3D WebGL PyDeck (Deck.gl), and Apache ECharts in a Light "
        "Editorial Print theme. Global sidebar filters dynamically slice Months (Jan–Jun 2024), Pickup Boroughs, and Time of "
        "Day (All / Peak / Off-Peak) across four narrative chapters: (1) Where Are the Fares?, (2) When Traffic Eats Pay, "
        "(3) Can We Trust Raw Data?, and (4) Crunching 20M Trips Fast. Automated verification via Streamlit AppTest confirmed "
        "0 exceptions across all 4 chapters.",
    )

    # -------------------------------------------------------------------------
    # 4. TEAM CONTRIBUTIONS
    # -------------------------------------------------------------------------
    add_heading_styled(doc, "4. Team Member Contributions", level=1)
    add_body(
        doc,
        "This project was executed collaboratively by all three group members, with clear ownership across distributed "
        "infrastructure, data engineering, statistical modeling, visualization, and documentation:",
    )
    add_styled_table(
        doc,
        ["Group Member", "Enrollment", "Key Deliverables & Technical Responsibilities"],
        [
            [
                "Zain Kashif",
                "01-135232-107",
                "Designed Medallion architecture & ADRs; configured Docker Compose Apache Spark cluster (1 Master + 2 Workers); "
                "implemented Spark & Pandas scaling benchmark harnesses (1M–20M rows); managed Git/GitHub repository & integration.",
            ],
            [
                "Huraira Minhas",
                "01-135232-030",
                "Built resumable TLC data acquisition script & SHA-256 dataset manifest; implemented PySpark & Pandas Bronze->Silver "
                "preprocessing, domain validity rules, missingness audit, composite-key deduplication, and Silver->Gold aggregations.",
            ],
            [
                "Ali Raza",
                "01-135232-063",
                "Implemented NumPy/Pandas/SciPy descriptive & inferential statistics (Mann-Whitney U, Kruskal-Wallis), EDA Jupyter "
                "notebook, static report figures, Light Editorial Streamlit dashboard (3D PyDeck + Apache ECharts), and final report.",
            ],
        ],
    )

    # -------------------------------------------------------------------------
    # 5. CONCLUSIONS & RECOMMENDATIONS
    # -------------------------------------------------------------------------
    add_heading_styled(doc, "5. Conclusions & Recommendations", level=1)
    add_body(
        doc,
        "Our big-data study of 20.33 million NYC Yellow Taxi records demonstrates how combining distributed Apache Spark "
        "processing with rigorous statistical validation turns raw municipal logs into a clear, actionable Shift Playbook:",
    )
    add_bullet(doc, "For Taxi Drivers: ", "Prioritize Midtown volume paired with JFK/LaGuardia airport corridors ($121.63/active hour, +22.8% over street hails) rather than cruising outer boroughs (<1.5% of street hails) or sitting in 1–6 PM Midtown gridlock (8.5 mph, $1.69/min).")
    add_bullet(doc, "For Fleet Dispatchers & Analysts: ", "Always enforce physical validity filters and isolate credit-card trips when measuring tip performance; ignoring 13.5% unrecorded cash tips and 734K corrupt rows materially biases KPIs.")
    add_bullet(doc, "For Data Engineering Teams: ", "Transition batch mobility pipelines from single-node Pandas to Apache Spark once datasets exceed ~5M rows to achieve multi-fold speedups on window operations and eliminate out-of-memory risk.")
    add_bullet(doc, "Future Work: ", "Integrate real-time NYC weather and subway disruption feeds via Spark Structured Streaming, and extend the dashboard with a Spark MLlib trip-duration and tip-rate predictor.")

    # -------------------------------------------------------------------------
    # 6. REFERENCES
    # -------------------------------------------------------------------------
    add_heading_styled(doc, "6. References", level=1)
    refs = [
        "[1] New York City Taxi & Limousine Commission (NYC TLC). (2024). TLC Trip Record Data — Yellow Taxi Jan–Jun 2024 & Taxi Zone Lookup. https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page",
        "[2] NYC Open Data. (2024). NYC Taxi Zones Geospatial Polygons (GeoJSON). https://data.cityofnewyork.us/resource/8meu-9t5y.geojson",
        "[3] Zaharia, M., et al. (2016). Apache Spark: A Unified Engine for Big Data Processing. Communications of the ACM, 59(11), 56–65. https://spark.apache.org/docs/3.5.3/",
        "[4] McKinney, W. (2010). Data Structures for Statistical Computing in Python (Pandas). Proceedings of the 9th Python in Science Conference, 56–61.",
        "[5] Virtanen, P., et al. (2020). SciPy 1.0: Fundamental Algorithms for Scientific Computing in Python. Nature Methods, 17, 261–272.",
        "[6] Apache ECharts & Uber Deck.gl / PyDeck Documentation. https://echarts.apache.org/ and https://deckgl.readthedocs.io/",
        "[7] Streamlit Inc. (2024). Streamlit Interactive Data Applications Framework. https://docs.streamlit.io/",
    ]
    for ref in refs:
        add_body(doc, ref, space_after=4)

    # -------------------------------------------------------------------------
    # APPENDIX A: USABILITY EVALUATION QUESTIONNAIRE
    # -------------------------------------------------------------------------
    doc.add_page_break()
    add_heading_styled(doc, "Appendix A: System Usability Evaluation Questionnaire", level=1)
    add_body(
        doc,
        "As recommended in the course evaluation guidelines, the following 5-point Likert-scale questionnaire (1 = Strongly "
        "Disagree to 5 = Strongly Agree) is included to evaluate stakeholder usability of the interactive NYC Taxi Analytics dashboard:",
    )
    add_styled_table(
        doc,
        ["#", "Evaluation Statement", "Scale"],
        [
            ["Q1", "The problem statement ('When and where should an NYC taxi driver work?') is immediately clear on the landing screen.", "1 – 5"],
            ["Q2", "The 3D PyDeck NYC Taxi Zone map helps identify high-demand zones faster than reading a table.", "1 – 5"],
            ["Q3", "The Rush-Hour Speed vs. Demand chart clearly explains why busy afternoon traffic reduces driver pay per minute.", "1 – 5"],
            ["Q4", "The global sidebar filters (Months, Pickup Boroughs, Time of Day) update charts quickly and intuitively.", "1 – 5"],
            ["Q5", "The Data Quality & Preprocessing chapter builds confidence that the reported earnings figures are accurate.", "1 – 5"],
            ["Q6", "The Pandas vs. Apache Spark scaling charts clearly demonstrate when distributed processing outperforms single-node execution.", "1 – 5"],
            ["Q7", "Overall, I would recommend this dashboard to fleet managers or urban mobility analysts.", "1 – 5"],
        ],
    )

    doc.save(str(REPORT_DOCX))
    print(f"[ok] Saved Word report: {REPORT_DOCX} ({REPORT_DOCX.stat().st_size / 1e6:.2f} MB)")
    return REPORT_DOCX


# =============================================================================
# 4. PACKAGE LMS SUBMISSION ZIP ARCHIVE
# =============================================================================
def build_lms_zip(report_path: Path) -> Path:
    SUBMISSION_DIR.mkdir(parents=True, exist_ok=True)
    if SUBMISSION_ZIP.exists():
        SUBMISSION_ZIP.unlink()

    include_files = [
        "README.md",
        "GLOSSARY.md",
        "requirements.txt",
        "docker-compose.yml",
        ".gitignore",
        ".streamlit/config.toml",
    ]
    include_dirs = [
        "app",
        "src",
        "scripts",
        "notebooks",
        "docs/adr",
        "docs/figures",
        "data/sample",
        "data/gold",
    ]

    count = 0
    with zipfile.ZipFile(SUBMISSION_ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        # Put the formatted Word report right at the root of the ZIP for instant LMS grading
        zf.write(report_path, arcname=report_path.name)
        count += 1

        # Include Markdown report too inside code/docs/
        md_report = PROJECT_ROOT / "docs" / "report.md"
        if md_report.exists():
            zf.write(md_report, arcname="code/docs/report.md")
            count += 1

        for rel in include_files:
            p = PROJECT_ROOT / rel
            if p.exists():
                zf.write(p, arcname=f"code/{rel}")
                count += 1

        for rel_dir in include_dirs:
            d = PROJECT_ROOT / rel_dir
            if not d.exists():
                continue
            for f in d.rglob("*"):
                if f.is_dir():
                    continue
                if "__pycache__" in f.parts or f.suffix in (".pyc", ".crc"):
                    continue
                # Skip the 50k Excel CSV preview from ZIP if huge? Actually let's check: keep sample parquet & manifest, skip large CSV if >5MB
                if f.name == "cleaned_preview_50k.csv" and f.stat().st_size > 5_000_000:
                    continue
                arc = "code/" + f.relative_to(PROJECT_ROOT).as_posix()
                zf.write(f, arcname=arc)
                count += 1

    print(f"[ok] Saved LMS ZIP archive: {SUBMISSION_ZIP} ({count} files, {SUBMISSION_ZIP.stat().st_size / 1e6:.2f} MB)")
    return SUBMISSION_ZIP


def main() -> None:
    build_architecture_diagram()
    report_path = build_report_docx()
    build_lms_zip(report_path)
    print("\nAll CSC-488 submission deliverables generated successfully.")


if __name__ == "__main__":
    main()
