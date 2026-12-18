"""Streamlit analytics dashboard (F2 filtering + F3 visualisations), with questions over the data (F4).

Usage inside the group's main app:

    from src.dashboard.page import render_dashboard
    filters = render_dashboard()        # returns the active Filters
    # pass `filters` to the report export (F9) so the report = current selection

Run on its own:  streamlit run src/dashboard/page.py   (or double-click run_app.bat)

Design rules (tutor feedback, 25/11/2026: "readable for someone who is not an
analyst"):
  * every number carries a plain-language sentence saying what it means;
  * every chart says what question it answers and how to read it, worded for
    the measure on screen (why each chart type was chosen: docs/chart_choices.md);
  * filters are grouped in three numbered steps with presets, one dropdown or
    short list each, so nobody has to know the data to start and the panel
    stays tidy at its normal width (feedback of 6 December 2026);
  * each chart has its own filter for how it shows change, and the bar chart
    a switch for the three household groups: "filters on the chart itself"
    (tutor feedback, 6 December 2026);
  * notes about the data are short, calm and point to the details;
  * the page is organised for employees (tutor feedback, 6 December 2026): the header and the
    current choices, then tabs at the top (Overview, Ask a question, Charts, Spending, Watch list,
    Data & sources), so every part is one click away instead of at the bottom of a long page;
  * each chart names its type in a small label beside its title (Line chart, Bar chart, Heat map);
    why each type was chosen is written in docs/chart_choices.md, not on screen.

Every chart and table receives the same `Filters` object from the sidebar,
which is how "every analytical display responds to the active filters" (F2)
is guaranteed; a chart's own filter changes only how that chart shows change.
"""
from __future__ import annotations

import html
import math
import re
import sys
from dataclasses import replace
from pathlib import Path

if __package__ in (None, ""):                     # allow `streamlit run src/dashboard/page.py`
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import altair as alt
import pandas as pd
import streamlit as st

from src.dashboard import ask
from src.dashboard import brief as B
from src.dashboard import chart_data as cd
from src.dashboard import report as R
from src.dashboard import settings_view as SV
from src.dashboard import explain as E
from src.dashboard import visuals as V
from src.pipeline import analytics as A
from src.pipeline import config
from src.pipeline.run import PreparedData, build, load_prepared, write_outputs

MEASURE_LABELS = {m: v["label"] for m, v in E.MEASURES.items()}
HOUSEHOLD_LABELS = {"National": "All households (national)", "Bahraini": "Bahraini households",
                    "Non-Bahraini": "Non-Bahraini households"}
PERIOD_PRESETS = {"Last 12 months": 12, "Last 3 years": 36, "Last 5 years": 60,
                  "Since April 2019": "base", "All years": "all", "Custom": "custom"}
LEVELS = {"Main groups (12)": [0, 1], "Detailed items": [2, 3], "Both": [0, 1, 2, 3]}
PICK_MODES = ("I'll choose",) + cd.AUTO_MODES
# Each chart's own filter: how it shows change (short labels, so the four buttons fit on one line)
CHART_MEASURES = {"yoy": "Yearly change", "mom": "Monthly change", "base": "Since April 2019",
                  "index": "Price level"}

# --------------------------------------------------------------------------
# Visual style (validated categorical palette; colour follows the category)
# --------------------------------------------------------------------------
FONT = "system-ui, -apple-system, 'Segoe UI', sans-serif"
INK, INK_2, MUTED = "#1b2433", "#3b4456", "#6b7486"      # slate inks, matching the page text
GRID, AXIS, SURFACE = "#e6e9ef", "#c5ccd6", "#ffffff"
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#8c564b", "#7b3fb8", "#0f8fa3"]  # 8 clearly different hues
HEADLINE_COLOUR = INK_2                  # the headline is the reference line: neutral ink
POPULATION_COLOURS = {"National": "#2a78d6", "Bahraini": "#eb6834", "Non-Bahraini": "#1baf7a"}
UP, DOWN, NEUTRAL = "#e34948", "#2a78d6", "#eef0f3"   # diverging pair, grey midpoint
MAX_CATEGORIES = 8                       # 8 palette colours (+ neutral headline): never cycled

CSS = """
<style>
  /* Official look: navy header, white panels on a light grey page, one calm blue accent, cool greys. */
  html, body, [class*="css"] { font-family: system-ui, -apple-system, "Segoe UI", sans-serif; }
  /* the top padding clears Streamlit's toolbar, so the header is never cut off at the top */
  .block-container, [data-testid="stMainBlockContainer"] { padding-top: 3.4rem; padding-bottom: 3rem;
      max-width: 1280px; }
  /* header: navy band */
  .pl-hero { position: relative; overflow: hidden; border-radius: 12px; padding: 1.05rem 1.5rem 0.95rem;
      margin-bottom: 0.8rem; color: #ffffff;
      background: radial-gradient(900px 260px at 90% -30%, rgba(120,165,230,0.22), transparent 60%),
                  linear-gradient(120deg, #13264a 0%, #183763 55%, #1f4f8f 100%);
      box-shadow: 0 6px 18px rgba(19,38,74,0.18); display: grid; grid-template-columns: 1.35fr 1fr;
      gap: 1.2rem; align-items: center; border-bottom: 3px solid #c9a227; }
  .pl-hero .pl-kicker { font-size: 0.74rem; font-weight: 700; letter-spacing: 0.12em; text-transform: uppercase;
      color: #a9c6ee; margin: 0 0 0.35rem; }
  .pl-hero .pl-title { font-size: 1.85rem; font-weight: 700; margin: 0; color: #ffffff;
      letter-spacing: -0.02em; line-height: 1.1; }
  .pl-hero .pl-lead { color: #d9e2ef; font-size: 0.95rem; margin: 0.35rem 0 0.7rem; line-height: 1.45;
      max-width: 40rem; }
  .pl-hero .pl-chip { background: rgba(255,255,255,0.08); border-color: rgba(255,255,255,0.20); color: #e1e8f2; }
  .pl-hero .pl-chip b { color: #ffffff; }
  .pl-hero .pl-hc { background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.12);
      border-radius: 10px; padding: 0.55rem 0.7rem 0.2rem; }
  .pl-hero .pl-hc-t { font-size: 0.78rem; color: #bccadd; margin: 0 0 0.1rem; }
  .pl-hero .pl-hc-t b { color: #ffffff; }
  .pl-hero-chart { width: 100%; height: auto; display: block; }
  .pl-hx { font-size: 10px; fill: #a3b3c9; }
  .pl-hsel { font-size: 10px; fill: #e1e8f2; font-weight: 600; }
  .pl-hval { font-size: 13px; fill: #ffffff; font-weight: 700; }
  .pl-hline { stroke-dasharray: 1; animation: plDraw 2.2s cubic-bezier(.45,0,.2,1) .2s both; }
  .pl-harea { animation: plFade 1s ease 1.9s both; }
  .pl-hpulse { transform-box: fill-box; transform-origin: center; animation: plPulse 3s ease-out 2.4s 3 both; }
  @media (max-width: 900px) { .pl-hero { grid-template-columns: 1fr; } }
  .pl-chips { display: flex; flex-wrap: wrap; gap: 0.4rem; margin: 0; }
  .pl-chip { background: #ffffff; border: 1px solid #d6dde7; border-radius: 999px; padding: 0.18rem 0.7rem;
      font-size: 0.8rem; color: #3b4456; white-space: nowrap; }
  .pl-chip b { color: #1b2433; font-weight: 600; }
  /* section titles: a thin blue rule, like a printed report */
  /* [data-testid="stMarkdownContainer"] raises these above Streamlit's own paragraph size */
  [data-testid="stMarkdownContainer"] p.pl-section, .pl-section { font-size: 1.12rem; font-weight: 650; color: #13264a; margin: 1.4rem 0 0.15rem;
      padding-left: 0.6rem; border-left: 4px solid #1f5fae; line-height: 1.3; }
  [data-testid="stMarkdownContainer"] p.pl-section-sub, .pl-section-sub { color: #5b6475; font-size: 0.88rem; margin: 0.2rem 0 0.7rem; }
  /* key number cards */
  .pl-card { background: #ffffff; border: 1px solid #e1e6ee; border-top: 4px solid var(--c, #1f5fae);
      border-radius: 10px; padding: 0.85rem 1rem 0.85rem; height: 100%; box-sizing: border-box; display: flex;
      flex-direction: column;
      box-shadow: 0 1px 2px rgba(16,24,40,0.05); transition: box-shadow .2s ease, transform .2s ease;
      animation: plUp .45s ease both; animation-delay: var(--d, 0s); }
  .pl-card:hover { transform: translateY(-2px); box-shadow: 0 6px 16px rgba(16,24,40,0.08); }
  /* the cards' charts: standard bar, column and line charts with their numbers on them (18 December 2026).
     Every chart is the same height and its text is in real pixels, so it never shrinks with the card. */
  .pl-kchart { position: relative; margin: 0.45rem 0 0.2rem; }
  .pl-kchart.axis { display: grid; grid-template-columns: 2.4rem minmax(0, 1fr); }
  .pl-kchart svg { display: block; overflow: visible; font-family: inherit; font-variant-numeric: tabular-nums; }
  .pl-kchart .yax { position: relative; }
  .pl-kchart .yax span { position: absolute; right: 0.4rem; transform: translateY(-50%); font-size: 11.5px;
      line-height: 1; color: #6b7486; font-weight: 600; font-variant-numeric: tabular-nums; white-space: nowrap; }
  .pl-kc .pl-kh { opacity: 0; transition: opacity .12s ease; cursor: default; }
  .pl-kc .pl-kh:hover { opacity: 1; }
  .pl-kc .pl-sb, .pl-kc .pl-zero { transition: filter .15s ease; }
  .pl-kc .pl-sb:hover { filter: brightness(1.12) saturate(1.1); }
  .pl-kc text { paint-order: stroke; stroke: #ffffff; stroke-width: 3px; stroke-linejoin: round; }
  .pl-kc .n { display: none; }
  .pl-card { container-type: inline-size; }
  @container (max-width: 210px) {              /* a narrow card: short labels, every second date and letter */
    .pl-kc .w, .pl-kc .alt { display: none; }
    .pl-kc .n { display: inline; }
    .pl-kchart.axis { grid-template-columns: 2.15rem minmax(0, 1fr); }
    .pl-kc text.pl-kchg { font-size: 12px; }
  }
  [data-testid="stMarkdownContainer"] p.pl-spark-cap, .pl-spark-cap { font-size: 0.72rem; line-height: 1.3; color: #5b6475; margin: 0 0 0.2rem; }
  .pl-card .top { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; }
  .pl-card .lbl { color: #3b4456; font-size: 0.84rem; font-weight: 650; margin: 0; min-width: 0;
      word-break: normal; overflow-wrap: normal; hyphens: manual; }   /* wrap between words, never inside one */
  .pl-ico { width: 2.1rem; height: 2.1rem; border-radius: 50%; display: flex; align-items: center;
      justify-content: center; background: var(--bg, #e8f0fa); flex: none; }
  .pl-ico svg { width: 1.15rem; height: 1.15rem; stroke: var(--c, #1f5fae); fill: none; stroke-width: 2;
      stroke-linecap: round; stroke-linejoin: round; }
  .pl-card .val { font-size: 2rem; font-weight: 650; color: #1b2433; margin: 0.15rem 0 0.25rem;
      letter-spacing: -0.02em; line-height: 1.15; }
  .pl-card .say { color: #3b4456; font-size: 0.86rem; margin: 0.35rem 0 0.5rem; line-height: 1.35;
      min-height: 4.05em; }                       /* three lines, so the four cards line up */
  .pl-card .top { min-height: 2.5rem; }
  .pl-card .pl-spark-cap { min-height: 2.6em; }
  /* the four key-number cards are the same height: their columns stretch and each card fills its column */
  div[data-testid="stHorizontalBlock"]:has(> div[data-testid="stColumn"] .pl-card) { align-items: stretch; }
  div[data-testid="stColumn"]:has(.pl-card) > div,
  div[data-testid="stColumn"]:has(.pl-card) [data-testid="stVerticalBlock"],
  div[data-testid="stColumn"]:has(.pl-card) [data-testid="stElementContainer"],
  div[data-testid="stColumn"]:has(.pl-card) [data-testid="stMarkdown"],
  div[data-testid="stColumn"]:has(.pl-card) [data-testid="stMarkdown"] > div,
  div[data-testid="stColumn"]:has(.pl-card) [data-testid="stMarkdownContainer"] { height: 100%; }
  /* Streamlit pulls each text block up by 16px (margin-bottom: -1rem); without that, a card's column is as tall
     as its card, so the tallest card sets the height of all four (checked on the live app, 18 December 2026) */
  div[data-testid="stColumn"]:has(.pl-card) [data-testid="stMarkdownContainer"] { margin-bottom: 0; }
  .pl-card .pl-tag { margin-top: auto; align-self: flex-start; }
  .pl-tag { display: inline-block; background: #eef1f5; color: #4a5468; border-radius: 6px;
      padding: 0.08rem 0.45rem; font-size: 0.72rem; font-weight: 600; letter-spacing: 0.01em; }
  .pl-dir { display: inline-block; border-radius: 999px; padding: 0.1rem 0.55rem; font-size: 0.78rem;
      font-weight: 650; margin-left: 0.15rem; vertical-align: middle; }
  .pl-dir.up { background: #fbeaea; color: #a3221b; }
  .pl-dir.down { background: #e8f0fa; color: #1a4f94; }
  .pl-dir.flat, .pl-dir.na { background: #eef1f5; color: #4a5468; }
  /* findings */
  .pl-findings { background: #ffffff; border: 1px solid #e1e6ee; border-radius: 10px; padding: 0.9rem 1.1rem;
      margin: 0.9rem 0 0.4rem; box-shadow: 0 1px 2px rgba(16,24,40,0.05); animation: plUp .45s ease .2s both; }
  .pl-findings p.h { font-weight: 700; margin: 0 0 0.5rem; color: #13264a; font-size: 1rem; }
  .pl-find { display: flex; gap: 0.65rem; align-items: flex-start; margin: 0.38rem 0; color: #24303f;
      font-size: 0.93rem; line-height: 1.4; }
  .pl-find .b { flex: none; width: 1.55rem; height: 1.55rem; border-radius: 6px; display: flex; align-items: center;
      justify-content: center; font-size: 0.78rem; font-weight: 800; margin-top: 0.05rem; }
  .pl-find .b.overall { background: #e8f0fa; color: #1a4f94; }
  .pl-find .b.up { background: #fbeaea; color: #a3221b; }
  .pl-find .b.down { background: #e8f0fa; color: #1a4f94; }
  .pl-find .b.driver { background: #fbf3dc; color: #7a5a00; }
  /* notes: a line icon, then the text */
  .pl-note { display: flex; gap: 0.55rem; align-items: flex-start; border-radius: 8px; padding: 0.55rem 0.85rem;
      margin: 0.35rem 0; font-size: 0.88rem; line-height: 1.45; border: 1px solid; border-left-width: 4px; }
  .pl-note .pl-ni { flex: none; width: 1.05rem; height: 1.05rem; margin-top: 0.12rem; fill: none;
      stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
  .pl-note.info { background: #f3f7fc; border-color: #d3e0f2; border-left-color: #1f5fae; color: #1f3a63; }
  .pl-note.caution { background: #fdf8ec; border-color: #eedfb5; border-left-color: #b7860b; color: #5f4706; }
  .pl-note.pl-block { display: block; }
  .pl-note.pl-block .pl-note-h { display: flex; gap: 0.5rem; align-items: center; font-weight: 700; margin: 0; }
  .pl-limits { margin: 0.4rem 0 0.1rem 1.6rem; padding: 0; }
  [data-testid="stMarkdownContainer"] .pl-limits li, .pl-limits li { font-size: 0.88rem; margin: 0.2rem 0; line-height: 1.45; }
  /* chart headers */
  .pl-chart-h { display: flex; align-items: baseline; gap: 0.6rem; flex-wrap: wrap; margin: 1.1rem 0 0.1rem; }
  .pl-chart-h .t { font-size: 1.08rem; font-weight: 650; color: #13264a; }
  .pl-chart-h .pl-when { color: #5b6475; font-size: 0.85rem; font-weight: 500; }
  .pl-calc { background: #f6f8fb; border: 1px solid #e1e6ee; border-left: 3px solid #1f5fae; border-radius: 8px;
      padding: 0.5rem 0.85rem; margin: 0.1rem 0 0.7rem 1.4rem; font-size: 0.93rem; color: #1b2433;
      line-height: 1.55; font-variant-numeric: tabular-nums; }
  .pl-calc div + div { margin-top: 0.2rem; }
  .pl-calc b { color: #13264a; font-weight: 700; }
  .pl-calc-src { display: block; font-size: 0.78rem; color: #6b7486; margin-top: 0.05rem; }
  /* Ask a question: how Gemini got the answer, in order: its thinking, its tool calls with their calculation */
  .pl-proc { margin: 0.2rem 0 0.1rem; }
  .pl-proc .s { position: relative; display: grid; grid-template-columns: 1.6rem 1fr; column-gap: 0.7rem;
      padding-bottom: 0.8rem; }
  .pl-proc .s:last-child { padding-bottom: 0.2rem; }
  .pl-proc .s:not(:last-child)::before { content: ""; position: absolute; left: calc(0.8rem - 1px); top: 1.75rem;
      bottom: 0.15rem; width: 2px; background: #dfe6f0; border-radius: 2px; }
  .pl-proc .n { width: 1.6rem; height: 1.6rem; border-radius: 50%; display: inline-flex; align-items: center;
      justify-content: center; color: #ffffff; font-size: 0.78rem; font-weight: 700;
      background: linear-gradient(135deg, #1f5fae, #13264a); box-shadow: 0 0 0 3px #e8f0fa; }
  .pl-proc .s.ok .n { background: linear-gradient(135deg, #12916d, #0b5a44); box-shadow: 0 0 0 3px #e2f4ed; }
  .pl-proc .s.warn .n { background: linear-gradient(135deg, #c98a10, #a86c00); box-shadow: 0 0 0 3px #fbf0dc; }
  .pl-proc .h { font-weight: 650; color: #13264a; font-size: 0.95rem; line-height: 1.6rem; }
  .pl-proc .w { color: #5b6475; font-size: 0.86rem; line-height: 1.45; }
  .pl-proc .s.ok .w { color: #0b5a44; }
  .pl-proc .s.warn .w { color: #8a5800; }
  .pl-proc .r { font-size: 0.92rem; margin-top: 0.25rem; }
  .pl-proc .pl-calc { margin: 0.4rem 0 0.1rem; }
  .pl-proc .s.think .n { background: linear-gradient(135deg, #8a4fd0, #4b2a8a); box-shadow: 0 0 0 3px #f0e8fb;
      font-size: 0.85rem; }
  .pl-think { background: #faf7fe; border: 1px solid #ece3f8; border-left: 3px solid #7b3fb8; border-radius: 8px;
      padding: 0.45rem 0.85rem; margin: 0.35rem 0 0.1rem; }
  [data-testid="stMarkdownContainer"] .pl-think p, .pl-think p { margin: 0.1rem 0 0.35rem; color: #3b4456;
      font-size: 0.9rem; line-height: 1.5; }
  [data-testid="stMarkdownContainer"] .pl-think p:last-child, .pl-think p:last-child { margin-bottom: 0.1rem; }
  .pl-think b { color: #4b2a8a; }
  .pl-proc .x { color: #5b6475; font-weight: 600; font-size: 0.86rem; margin-left: 0.2rem; }
  .pl-group { margin: 0.4rem 0 0.1rem; background: #f7f9fc; border: 1px solid #e3e8ef; border-left: 3px solid #1f5fae;
      border-radius: 8px; padding: 0.15rem 0.8rem; font-size: 0.88rem; }
  .pl-group .g { display: grid; grid-template-columns: minmax(8rem, 30%) 1fr; column-gap: 0.9rem;
      padding: 0.32rem 0; border-bottom: 1px solid #edf0f4; }
  .pl-group .g:last-child { border-bottom: 0; }
  .pl-group .c { color: #13264a; font-weight: 600; }
  .pl-group .v { color: #3b4456; }
  .pl-proc .fn { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 0.84rem;
      background: #eef1f5; color: #13264a; padding: 0.05rem 0.38rem; border-radius: 5px; font-weight: 600; }
  .pl-kind { display: inline-block; background: #eef1f5; color: #4a5468; border-radius: 6px;
      padding: 0.06rem 0.5rem; font-size: 0.72rem; font-weight: 600; letter-spacing: 0.02em; }
  [data-testid="stMarkdownContainer"] p.pl-chart-read, .pl-chart-read { color: #5b6475; font-size: 0.84rem; margin: 0.05rem 0 0.4rem; }
  /* panels: white boxes for charts and tables (keyed containers get the class st-key-<key>) */
  div[class*="st-key-pl_panel"] { background: #ffffff; border-radius: 10px; padding: 0.4rem 0.9rem 0.6rem;
      box-shadow: 0 1px 2px rgba(16,24,40,0.05); }
  /* filter panel (white, see .streamlit/config.toml) */
  section[data-testid="stSidebar"] { border-right: 1px solid #dde3ec; }
  section[data-testid="stSidebar"] .pl-brand { display: flex; align-items: center; gap: 0.55rem;
      margin: 0 0 0.7rem; padding-bottom: 0.7rem; border-bottom: 3px solid #13264a; }
  section[data-testid="stSidebar"] .pl-brand svg { width: 1.9rem; height: 1.9rem; }
  section[data-testid="stSidebar"] .pl-brand span { display: block; font-size: 1.05rem; font-weight: 700;
      color: #13264a; line-height: 1.2; }
  section[data-testid="stSidebar"] .pl-brand small { display: block; font-size: 0.74rem; color: #6b7486; }
  section[data-testid="stSidebar"] .pl-step { display: flex; align-items: center; gap: 0.5rem; font-size: 0.8rem;
      font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase; color: #13264a;
      margin: 1.1rem 0 0.2rem; padding-top: 0.85rem; border-top: 1px solid #e3e8ef; }
  section[data-testid="stSidebar"] .pl-step-n { display: inline-flex; align-items: center; justify-content: center;
      width: 1.35rem; height: 1.35rem; border-radius: 50%; background: #1f5fae; color: #ffffff;
      font-size: 0.72rem; letter-spacing: 0; flex: none; }
  section[data-testid="stSidebar"] .pl-side-sub { color: #5b6475; font-size: 0.82rem; margin: 0.1rem 0 0.2rem; }
  /* chosen categories: light chips with the whole name (not cut off), not heavy blue blocks */
  section[data-testid="stSidebar"] [data-testid="stMultiSelectTagsContainer"] [data-tag] {
      max-width: 100% !important; height: auto !important; min-height: 1.6rem; padding-top: 2px;
      padding-bottom: 2px; background: #eaf1fb !important; color: #13264a !important;
      border: 1px solid #c9daf2 !important; border-radius: 6px !important; }
  section[data-testid="stSidebar"] [data-testid="stMultiSelectTagsContainer"] [data-tag] > span[title] {
      white-space: normal !important; overflow: visible !important; text-overflow: clip !important;
      line-height: 1.25; }
  section[data-testid="stSidebar"] [data-testid="stMultiSelectTagsContainer"] [data-tag] button {
      color: #5b6b85 !important; }
  /* a chart's own filter: one line of buttons, the chosen one in solid blue */
  [data-testid="stButtonGroup"] [role="radiogroup"] { flex-wrap: nowrap; overflow-x: auto; }
  button[data-variant="segmented_control"] { white-space: nowrap; padding: 3px 12px; }
  button[data-variant="segmented_control"][aria-checked="true"] { background: #1f5fae !important;
      border-color: #1f5fae !important; color: #ffffff !important; }
  button[data-variant="segmented_control"][aria-checked="true"] p { color: #ffffff !important; font-weight: 650; }
  div[data-testid="stExpander"] details summary p { font-weight: 600; }
  /* tabs: Streamlit's own underlined tabs, with clearer labels (ARIA roles work on every version) */
  div[data-testid="stTabs"] [role="tablist"] { gap: 0.25rem; background: #ffffff; border: 1px solid #e1e6ee;
      border-radius: 10px; padding: 0.3rem 0.4rem 0; margin: 0.4rem 0 0.6rem;
      box-shadow: 0 1px 2px rgba(16,24,40,0.05); }
  div[data-testid="stTabs"] [role="tab"] { padding: 0.45rem 0.8rem; }
  div[data-testid="stTabs"] [role="tab"] p { font-size: 0.98rem; font-weight: 600; }
  div[data-testid="stTabs"] [role="tab"][aria-selected="true"] p { color: #13264a; }
  /* motion: gentle, once; none for people who ask for reduced motion */
  @keyframes plUp { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: none; } }
  @keyframes plFade { from { opacity: 0; } to { opacity: 1; } }
  @keyframes plDraw { from { stroke-dashoffset: 1; } to { stroke-dashoffset: 0; } }
  @keyframes plPulse { 0% { transform: scale(1); opacity: .5; } 70%, 100% { transform: scale(2.4); opacity: 0; } }

  /* ===== motion and polish: look only. Nothing here changes a number, a chart's data or an answer. ===== */
  html { scroll-behavior: smooth; }
  ::selection { background: #cfe0f7; }
  :focus-visible { outline: 2px solid #c9a227; outline-offset: 2px; }
  /* Streamlit's loading placeholders, in the app's colours */
  [data-testid="stSkeleton"] { background: linear-gradient(90deg, #eef2f7 25%, #f8fafc 50%, #eef2f7 75%) !important;
      background-size: 200% 100% !important; animation: plShimmer 1.4s linear infinite; border-radius: 10px; }
  /* header: the colours drift slowly, a light sweeps across once, and a live dot marks the latest month */
  .pl-hero { background-size: 100% 100%, 220% 220%; animation: plBg 18s ease-in-out infinite alternate; }
  .pl-hero > * { position: relative; z-index: 1; }
  .pl-hero::after { content: ""; position: absolute; inset: 0; pointer-events: none;
      background: linear-gradient(105deg, transparent 35%, rgba(255,255,255,0.14) 50%, transparent 65%);
      transform: translateX(-110%); animation: plSheen 2.2s ease .5s 1 both; }
  .pl-hero .pl-kicker { animation: plFade .6s ease both; }
  .pl-hero .pl-title { animation: plUp .6s ease .05s both; }
  .pl-hero .pl-lead { animation: plUp .6s ease .15s both; }
  .pl-hero .pl-chips { animation: plUp .6s ease .25s both; }
  .pl-hero .pl-hc { animation: plZoom .7s ease .2s both; }
  .pl-live { display: inline-block; width: .5rem; height: .5rem; border-radius: 50%; background: #4ade80;
      margin-right: .4rem; vertical-align: .05rem; animation: plLive 2.4s ease-out infinite; }
  /* key numbers: the value counts up to the exact figure (the figure itself stays in the page for screen
     readers and copying), the arrow pops in after it, and the card lifts with a light sweep on hover */
  @property --pl-i { syntax: "<integer>"; inherits: false; initial-value: 0; }
  @property --pl-f { syntax: "<integer>"; inherits: false; initial-value: 0; }
  .pl-sr { position: absolute !important; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden;
      clip: rect(0 0 0 0); white-space: nowrap; border: 0; }
  .pl-cv { font-variant-numeric: tabular-nums; }
  .pl-cv::before { content: attr(data-s); }
  .pl-cv::after { content: attr(data-p); }
  .pl-cv .cf::before { content: "."; }
  .pl-cv .ci { --pl-i: var(--ti); counter-reset: pli var(--pl-i);
      animation: plCountI 1.2s cubic-bezier(.16,.84,.3,1) var(--d, 0s) both; }
  .pl-cv .cf { --pl-f: var(--tf); counter-reset: plf var(--pl-f);
      animation: plCountF 1.2s cubic-bezier(.16,.84,.3,1) var(--d, 0s) both; }
  .pl-cv .ci::after { content: counter(pli); }
  .pl-cv .cf::after { content: counter(plf); }
  .pl-cv .cf.two::after { content: counter(plf, decimal-leading-zero); }
  .pl-card { position: relative; overflow: hidden; }
  .pl-card:hover { transform: translateY(-4px); box-shadow: 0 12px 26px rgba(19,38,74,0.12); border-color: #d3deec; }
  .pl-card::after { content: ""; position: absolute; inset: 0; pointer-events: none;
      background: linear-gradient(115deg, transparent 40%, rgba(255,255,255,0.6) 50%, transparent 60%);
      transform: translateX(-120%); }
  .pl-card:hover::after { transform: translateX(120%); transition: transform .9s ease; }
  .pl-ico { transition: transform .3s ease; }
  .pl-card:hover .pl-ico { transform: scale(1.1) rotate(-8deg); }
  .pl-card .pl-dir { animation: plPop .45s cubic-bezier(.3,1.5,.5,1) calc(var(--d, 0s) + .85s) both; }
  .pl-kstart { transform-box: fill-box; transform-origin: center;
      animation: plPop .35s cubic-bezier(.3,1.6,.5,1) calc(var(--d, 0s) + .2s) both; }
  .pl-sdot { transform-box: fill-box; transform-origin: center;
      animation: plPop .4s cubic-bezier(.3,1.6,.5,1) calc(var(--d, 0s) + 1.35s) both; }
  .pl-kpulse { transform-box: fill-box; transform-origin: center; opacity: 0;
      animation: plPulse 2.4s ease-out calc(var(--d, 0s) + 1.6s) 2; }
  .pl-kseg { stroke-dasharray: 1; animation: plDraw calc(1.1s / var(--n, 30) + 40ms) linear both;
      animation-delay: calc(var(--d, 0s) + .25s + var(--i, 0) * 1.1s / var(--n, 30)); }
  .pl-kseg-d, .pl-zero { animation: plFade .5s ease calc(var(--d, 0s) + .3s) both; }
  .pl-kv { animation: plFade .45s ease calc(var(--d, 0s) + .75s) both; }
  .pl-kchg { transform-box: fill-box; transform-origin: center;
      animation: plPop .45s cubic-bezier(.3,1.5,.5,1) calc(var(--d, 0s) + 1s) both; }
  .pl-sb { transform-box: fill-box; animation: plGrow .5s cubic-bezier(.2,.8,.3,1) both;
      animation-delay: calc(var(--d, 0s) + var(--i, 0) * 35ms); }
  .pl-sb.up { transform-origin: 50% 100%; }
  .pl-sb.down { transform-origin: 50% 0%; }
  /* findings, section titles, panels, charts and tables come in one after another */
  .pl-find { animation: plLeft .45s ease both; }
  .pl-findings .pl-find:nth-child(2) { animation-delay: .25s; }
  .pl-findings .pl-find:nth-child(3) { animation-delay: .33s; }
  .pl-findings .pl-find:nth-child(4) { animation-delay: .41s; }
  .pl-findings .pl-find:nth-child(5) { animation-delay: .49s; }
  .pl-findings .pl-find:nth-child(6) { animation-delay: .57s; }
  [data-testid="stMarkdownContainer"] p.pl-section, .pl-section { animation: plLeft .45s ease both; }
  div[class*="st-key-pl_panel"] { animation: plUp .45s ease both; transition: box-shadow .25s ease; }
  div[class*="st-key-pl_panel"]:hover { box-shadow: 0 8px 22px rgba(16,24,40,0.07); }
  [data-testid="stVegaLiteChart"], [data-testid="stArrowVegaLiteChart"] { animation: plZoom .55s ease .1s both; }
  [data-testid="stDataFrame"] { animation: plFade .5s ease .1s both; }
  .pl-calc { animation: plUp .4s ease both; }
  .pl-proc .s { animation: plUp .4s ease both; }
  .pl-proc .s:nth-child(2) { animation-delay: .1s; } .pl-proc .s:nth-child(3) { animation-delay: .2s; }
  .pl-proc .s:nth-child(4) { animation-delay: .3s; } .pl-proc .s:nth-child(n+5) { animation-delay: .4s; }
  .pl-note { animation: plUp .4s ease both; }
  /* tabs: an icon for each, a soft hover, the chosen tab tinted (Streamlit draws its underline), content fades in */
  div[data-testid="stTabs"] [role="tab"] { border-radius: 8px 8px 0 0; transition: background-color .2s ease; }
  div[data-testid="stTabs"] [role="tab"]:hover { background-color: #f3f7fc; }
  div[data-testid="stTabs"] [role="tab"][aria-selected="true"] { background: linear-gradient(180deg, #eef4fc, #ffffff); }
  div[data-testid="stTabs"] [role="tab"] p::before { content: ""; display: inline-block; width: 1.05em; height: 1.05em;
      margin-right: .45em; vertical-align: -0.17em; background-color: currentColor; opacity: .85;
      -webkit-mask: var(--pl-tab-ico) center / contain no-repeat; mask: var(--pl-tab-ico) center / contain no-repeat;
      transition: transform .25s ease; }
  div[data-testid="stTabs"] [role="tab"]:hover p::before { transform: scale(1.15); }
  div[data-testid="stTabs"] [role="tab"]:nth-of-type(1) { --pl-tab-ico: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Crect x='3' y='3' width='7' height='9' rx='1.5'/%3E%3Crect x='14' y='3' width='7' height='5' rx='1.5'/%3E%3Crect x='14' y='12' width='7' height='9' rx='1.5'/%3E%3Crect x='3' y='16' width='7' height='5' rx='1.5'/%3E%3C/svg%3E"); }
  div[data-testid="stTabs"] [role="tab"]:nth-of-type(2) { --pl-tab-ico: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M21 12a8 8 0 0 1-11.6 7.1L4 20l1.1-4.4A8 8 0 1 1 21 12z'/%3E%3Cpath d='M8.5 12h.01M12 12h.01M15.5 12h.01'/%3E%3C/svg%3E"); }
  div[data-testid="stTabs"] [role="tab"]:nth-of-type(3) { --pl-tab-ico: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M3 3v18h18'/%3E%3Cpath d='M7 15l4-4 3 3 6-7'/%3E%3C/svg%3E"); }
  div[data-testid="stTabs"] [role="tab"]:nth-of-type(4) { --pl-tab-ico: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M21 12A9 9 0 1 1 12 3v9z'/%3E%3Cpath d='M15 3.5A9 9 0 0 1 20.5 9H15z'/%3E%3C/svg%3E"); }
  div[data-testid="stTabs"] [role="tab"]:nth-of-type(5) { --pl-tab-ico: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z'/%3E%3Ccircle cx='12' cy='12' r='3'/%3E%3C/svg%3E"); }
  div[data-testid="stTabs"] [role="tab"]:nth-of-type(6) { --pl-tab-ico: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cellipse cx='12' cy='5' rx='8' ry='3'/%3E%3Cpath d='M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5'/%3E%3Cpath d='M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3'/%3E%3C/svg%3E"); }
  div[data-testid="stTabs"] [role="tabpanel"] { animation: plUp .4s ease both; }
  /* Ask a question: chat bubbles slide in; the waiting message shimmers with moving dots */
  [data-testid="stChatMessage"] { border-radius: 14px; padding: .8rem .95rem; margin-bottom: .45rem;
      animation: plUp .4s ease both; }
  [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) { background: #eef4fc;
      border: 1px solid #d6e3f5; }
  [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarAssistant"]) { background: #ffffff;
      border: 1px solid #e3e8ef; box-shadow: 0 1px 3px rgba(16,24,40,0.05); }
  [data-testid="stSpinner"] p { font-weight: 600; color: transparent;
      background: linear-gradient(90deg, #6b7486 0%, #1f5fae 35%, #c9a227 50%, #1f5fae 65%, #6b7486 100%);
      background-size: 200% 100%; -webkit-background-clip: text; background-clip: text;
      animation: plShimmer 1.8s linear infinite; }
  [data-testid="stSpinner"] p::after { content: "..."; display: inline-block; width: 0; overflow: hidden;
      vertical-align: bottom; animation: plDots 1.2s steps(4, end) infinite; }
  div[data-testid="stExpander"] details[open] > div { animation: plFade .35s ease both; }
  div[data-testid="stExpander"] summary:hover p { color: #1f5fae; }
  /* filter panel: numbered steps in solid circles, a gently floating logo, download buttons with an icon */
  section[data-testid="stSidebar"] .pl-step-n { background: linear-gradient(135deg, #1f5fae, #13264a);
      box-shadow: 0 0 0 3px #e8f0fa; animation: plPop .5s cubic-bezier(.3,1.6,.5,1) both; }
  section[data-testid="stSidebar"] .pl-brand svg { animation: plFloat 6s ease-in-out infinite; }
  [data-testid="stDownloadButton"] button, [data-testid="stButton"] button { transition: transform .15s ease,
      box-shadow .2s ease, filter .2s ease; }
  [data-testid="stDownloadButton"] button:hover, [data-testid="stButton"] button:hover { transform: translateY(-1px);
      box-shadow: 0 6px 14px rgba(31,95,174,0.18); }
  [data-testid="stDownloadButton"] button:active, [data-testid="stButton"] button:active { transform: scale(.98); }
  [data-testid="stDownloadButton"] button p::before { content: ""; display: inline-block; width: 1em; height: 1em;
      margin-right: .4em; vertical-align: -0.14em; background-color: currentColor;
      -webkit-mask: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M12 3v12'/%3E%3Cpath d='M7 10l5 5 5-5'/%3E%3Cpath d='M5 21h14'/%3E%3C/svg%3E") center / contain no-repeat; mask: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M12 3v12'/%3E%3Cpath d='M7 10l5 5 5-5'/%3E%3Cpath d='M5 21h14'/%3E%3C/svg%3E") center / contain no-repeat; }
  button[kind="primary"], button[data-testid="stBaseButton-primary"] {
      background: linear-gradient(135deg, #2a6cc0, #13264a) !important; border: none !important; }
  button[kind="primary"]:hover, button[data-testid="stBaseButton-primary"]:hover { filter: brightness(1.08); }
  @keyframes plLeft { from { opacity: 0; transform: translateX(-8px); } to { opacity: 1; transform: none; } }
  @keyframes plPop { from { opacity: 0; transform: scale(.6); } to { opacity: 1; transform: none; } }
  @keyframes plZoom { from { opacity: 0; transform: scale(.985); } to { opacity: 1; transform: none; } }
  @keyframes plGrow { from { transform: scaleY(0); } to { transform: scaleY(1); } }
  @keyframes plSheen { to { transform: translateX(110%); } }
  @keyframes plBg { from { background-position: 0 0, 0% 50%; } to { background-position: 0 0, 100% 50%; } }
  @keyframes plShimmer { from { background-position: 200% 0; } to { background-position: -200% 0; } }
  @keyframes plDots { to { width: 1.1em; } }
  @keyframes plFloat { 50% { transform: translateY(-2px) rotate(-3deg); } }
  @keyframes plLive { 0% { box-shadow: 0 0 0 0 rgba(74,222,128,0.6); } 70%, 100% { box-shadow: 0 0 0 .45rem rgba(74,222,128,0); } }
  @keyframes plCountI { from { --pl-i: 0; } to { --pl-i: var(--ti); } }
  @keyframes plCountF { from { --pl-f: 0; } to { --pl-f: var(--tf); } }
  /* people who ask their computer for less motion get the finished page at once (every count ends on the
     exact figure, because a finished animation stops at its last frame) */
  @media (prefers-reduced-motion: reduce) {
    *, *::before, *::after { animation-duration: 1ms !important; animation-delay: 0s !important;
        animation-iteration-count: 1 !important; transition-duration: 1ms !important; scroll-behavior: auto !important; }
  }
</style>
"""


ICONS = {   # 24 x 24 line icons
    "tag": "<path d='M3 12V4h8l10 10-7 7z'/><circle cx='7.5' cy='7.5' r='1.3'/>",
    "calendar": "<rect x='3' y='5' width='18' height='16' rx='2'/><path d='M3 10h18M8 3v4M16 3v4'/>",
    "trend": "<path d='M3 17l6-6 4 4 8-8'/><path d='M15 7h6v6'/>",
    "range": "<circle cx='12' cy='12' r='9'/><path d='M12 7v5l3 3'/>",
}
CARD_COLOURS = {"tag": ("#1f5fae", "#e8f0fa"), "calendar": ("#b4531c", "#fbeee6"),   # calm, official tones
                "trend": ("#0f7a5c", "#e3f3ed"), "range": ("#4f46a5", "#ecebf8")}
LOGO = ("<svg viewBox='0 0 64 64'><circle cx='28' cy='28' r='22' fill='#eef3fa' stroke='#13264a' stroke-width='5'/>"
        "<rect x='17' y='30' width='6' height='10' rx='2' fill='#1f5fae'/>"
        "<rect x='26' y='23' width='6' height='17' rx='2' fill='#1f5fae'/>"
        "<rect x='35' y='15' width='6' height='25' rx='2' fill='#c0392b'/>"
        "<line x1='45' y1='45' x2='59' y2='59' stroke='#13264a' stroke-width='6' stroke-linecap='round'/></svg>")
NOTE_ICONS = {   # line icons instead of emoji, in the note's own colour
    "info": "<svg class='pl-ni' viewBox='0 0 24 24'><circle cx='12' cy='12' r='9'/><path d='M12 11v6M12 7.6v.2'/></svg>",
    "caution": "<svg class='pl-ni' viewBox='0 0 24 24'><path d='M12 3.5 22 20.5H2z'/><path d='M12 10v5M12 17.8v.2'/></svg>",
}


def _html(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


def _esc(text) -> str:
    return html.escape(str(text))


def _md_bold(text: str) -> str:
    """Escape text for HTML and turn **bold** markers into <b> tags."""
    return re.sub(r"[*][*](.+?)[*][*]", r"<b>\1</b>", _esc(text))


def _show(fn, obj, **kw):
    """Full-width display that works on both older and newer Streamlit versions."""
    try:
        return fn(obj, width="stretch", **kw)
    except TypeError:
        return fn(obj, use_container_width=True, **kw)


def _chart(chart, height: int):
    """Apply the shared chart style and display it full width."""
    styled = (chart.properties(height=height)
              .configure(font=FONT, background=SURFACE)
              .configure_view(stroke=None)
              .configure_axis(labelColor=MUTED, titleColor=INK_2, gridColor=GRID, domainColor=AXIS,
                              tickColor=AXIS, labelFontSize=11, titleFontSize=12, titleFontWeight="normal")
              .configure_legend(labelColor=INK_2, titleColor=INK_2, labelFontSize=12, orient="bottom",
                                symbolStrokeWidth=2, labelLimit=400))
    _show(st.altair_chart, styled, theme=None)


def _label(code: str, names: dict[str, str]) -> str:
    """A category as people read it: its name, without the COICOP code (names are unique)."""
    return E.display_name(names.get(code, code))


def _series_scale(codes: list[str], names: dict[str, str]) -> alt.Scale:
    """Fixed colour per selected category: headline = neutral ink, others in palette order."""
    domain, colours, k = [], [], 0
    for code in codes:
        domain.append(_label(code, names))
        if code == config.HEADLINE_CODE:
            colours.append(HEADLINE_COLOUR)
        else:
            colours.append(SERIES[k % len(SERIES)])
            k += 1
    return alt.Scale(domain=domain, range=colours)


def _padded_domain(values, left: float = 0.3, right: float = 0.18) -> list[float]:
    """x-axis range that always includes 0 and leaves room for the value labels.

    Labels sit right of positive bars and left of negative bars; without the
    extra room a negative label runs into the category names.
    """
    v = pd.Series(values, dtype=float).dropna()
    lo, hi = min(0.0, v.min() if len(v) else 0.0), max(0.0, v.max() if len(v) else 0.0)
    span = (hi - lo) or 1.0
    return [float(lo - (left * span if lo < 0 else 0.0)), float(hi + right * span)]


def _even_ticks(domain: list[float], n: int = 7) -> list[float]:
    """About n round axis values (steps of 1, 2, 2.5 or 5 times a power of ten) inside the domain.

    A full-width chart otherwise gets a grid line every few pixels.
    """
    lo, hi = domain
    raw = (hi - lo) / max(n, 1) or 1.0
    power = 10 ** math.floor(math.log10(raw))
    step = next(m * power for m in (1, 2, 2.5, 5, 10) if m * power >= raw)
    first = math.ceil(lo / step - 1e-9)
    return [round(k * step, 6) for k in range(first, math.floor(hi / step + 1e-9) + 1)]


def _keep_one(key: str, default: str) -> None:
    """Clicking the active button again would leave nothing selected; keep a choice instead."""
    if st.session_state.get(key) is None:
        st.session_state[key] = default


def _choice(container, label: str, options: list[str], default: str, key: str, help: str | None = None,
            format_func=str, label_visibility: str = "visible") -> str:
    """A row of buttons (segmented control) where Streamlit has it, otherwise a radio."""
    seg = getattr(container, "segmented_control", None)
    if seg is not None:
        value = seg(label, options, default=default, key=key, help=help, on_change=_keep_one, args=(key, default),
                    format_func=format_func, label_visibility=label_visibility)
        return value or default
    return container.radio(label, options, index=options.index(default), key=key, help=help, horizontal=True,
                           format_func=format_func, label_visibility=label_visibility)


def measure_switch(key: str) -> str:
    """A chart's own filter (feedback of 6 December 2026: "filter on the chart itself"): how it shows change."""
    return _choice(st, "Show", list(CHART_MEASURES), "yoy", key, format_func=CHART_MEASURES.get,
                   label_visibility="collapsed")


@st.cache_data(show_spinner="Preparing the CPI data (the first start on a new server takes about a minute)...")
def _load() -> PreparedData:
    """Use the prepared data; on a fresh server (e.g. Streamlit Cloud) build it first.

    data/processed/ is not in the repository, so a new server prepares it here:
    Dataset 3 is fetched from iGA (it may not be republished in the repository),
    then the same pipeline as `python -m src.pipeline.run` runs once.

    Only a COMPLETE build (with Dataset 3) is saved to data/processed/. If the
    download fails once, the next start tries again instead of reusing a copy
    without the weights; the Spending tab also offers a "try again" button.
    """
    try:
        data = load_prepared()
        if data.weights is not None:
            return data
    except FileNotFoundError:
        pass
    from scripts.download_sources import ensure_dataset3
    ensure_dataset3(verbose=False)
    data = build()
    if data.weights is not None:
        write_outputs(data)
    return data


# --------------------------------------------------------------------------
# F2 - filters, in three numbered steps
# --------------------------------------------------------------------------
def _period_range(months: list, preset: str) -> tuple:
    end = months[-1]
    rule = PERIOD_PRESETS[preset]
    if rule == "all":
        return months[0], end
    if rule == "base":
        return pd.Timestamp(config.BASE_PERIOD + "-01"), end
    return months[max(0, len(months) - rule)], end


def _step(n: int, title: str) -> None:
    _html(f"<p class='pl-step'><span class='pl-step-n'>{n}</span>{_esc(title)}</p>")


def sidebar_filters(data: PreparedData) -> tuple[A.Filters, bool]:
    """The filters every display shares (F2): period, households and categories.

    One dropdown or one short list per choice, so the panel stays tidy at its normal width (feedback of
    6 December 2026). How a chart shows change, and the three-group comparison, are chosen on the chart.
    """
    cpi, lab, sb = data.cpi, data.labels, st.sidebar
    names = dict(zip(lab["code"], lab["name"], strict=True))
    _html(f"<div class='pl-brand'>{LOGO}<div><span>PriceLens BH</span><small>Bahrain prices monitor</small></div></div>"
          "<p class='pl-side-sub'>Every number, chart and table on the page follows these choices.</p>")

    # 1 - time period: a ready-made period, or any months with "Custom"
    _step(1, "Time period")
    months = sorted(pd.Timestamp(p) for p in cpi["period"].unique())
    preset = sb.selectbox("Period", list(PERIOD_PRESETS), index=list(PERIOD_PRESETS).index("Last 3 years"),
                          key="f_preset",
                          help="A ready-made period, or 'Custom' to choose any months from 2010 to August 2026.")
    if preset == "Custom":
        start, end = sb.select_slider("Months", options=months, value=(months[-36], months[-1]),
                                      format_func=lambda p: pd.Timestamp(p).strftime("%b %Y"), key="f_period")
    else:
        start, end = _period_range(months, preset)
    n_months = (end.year - start.year) * 12 + end.month - start.month + 1
    sb.caption(f"{pd.Timestamp(start):%b %Y} – {pd.Timestamp(end):%b %Y} · {n_months} months")

    # 2 - households
    _step(2, "Households")
    population = sb.radio("Whose prices?", config.POPULATIONS, key="f_pop", format_func=HOUSEHOLD_LABELS.get,
                          help="Bahraini and non-Bahraini figures (Dataset 2) start in May 2019 and cover the "
                               "overall index and the 12 main spending groups.")

    # 3 - categories
    _step(3, "Categories")
    available = lab[lab["populations"].str.split(", ").apply(lambda pops: population in pops)]
    if population == config.NATIONAL:
        level = sb.selectbox("Detail", list(LEVELS), key="f_level",
                             help="Main groups are the 12 spending divisions (food, housing, transport ...). "
                                  "Detailed items are the groups inside them (bread, rent, fuel ...).")
    else:
        level = "Main groups (12)"
        sb.caption("Bahraini / non-Bahraini figures exist for the overall index and the 12 main groups.")
    pool = available[available["level"].isin(LEVELS[level])]
    within = "All main groups"
    if level != "Main groups (12)":
        divisions = sorted(lab.loc[lab["level"] == 1, "code"])
        within = sb.selectbox("Within", ["All main groups"] + divisions, key="f_within",
                              format_func=lambda c: c if c == "All main groups" else _label(c, names),
                              help="Narrow the list to the items inside one main spending group.")
        if within != "All main groups":
            pool = pool[(pool["code"] == within) | pool["code"].str.startswith(within + ".")
                        | (pool["code"] == config.HEADLINE_CODE)]
    options = pool["code"].tolist()
    modes = [m for m in PICK_MODES if not (m == "Largest share of spending" and data.weights is None)]
    mode = sb.selectbox("How to choose", modes, key="f_mode",
                        help="Pick the categories yourself, or let the dashboard pick the ones that rose or fell "
                             "most, or that take the largest share of household spending, at the end of your period.")
    measure = st.session_state.get("f_measure", "yoy")     # the line chart's own filter: automatic picks rank by it
    if mode == "I'll choose":
        default = [c for c in ["0", "01", "04", "07"] if c in options] or options[:3]
        codes = sb.multiselect("Categories", options, default=default, key=f"f_codes_{population}_{level}_{within}",
                               max_selections=MAX_CATEGORIES, format_func=lambda c: _label(c, names),
                               help=f"Up to {MAX_CATEGORIES}, so each keeps its own colour.")
        if not codes:
            sb.caption("Nothing picked yet, so the page shows the overall index (All items).")
    else:
        n = sb.slider("How many", 3, MAX_CATEGORIES, 5, key="f_n")
        probe = A.Filters(pd.Timestamp(start), pd.Timestamp(end), options, population, measure)
        codes = cd.auto_pick(cpi, data.weights, probe, options, mode, n)
        if sb.checkbox("Include the overall index (All items) for reference", value=True, key="f_head"):
            codes = [config.HEADLINE_CODE] + codes
        picked = [c for c in codes if c != config.HEADLINE_CODE]
        if picked:
            sb.caption("Picked: " + ", ".join(_label(c, names) for c in codes))
        else:
            sb.caption(f"Nothing to rank at {pd.Timestamp(end):%B %Y}: "
                       + E.why_empty(cpi, probe, [c for c in options if c != config.HEADLINE_CODE] or options,
                                     "yoy" if measure == "index" else measure))

    if _show(sb.button, "↺ Reset all filters", key="f_reset"):
        for k in [k for k in st.session_state if str(k).startswith("f_")]:
            del st.session_state[k]
        st.rerun()

    st.session_state["pl_nothing_picked"] = not codes
    by_nat = bool(st.session_state.get("f_bynat", False))     # the switch on the bar chart
    f = A.Filters(pd.Timestamp(start), pd.Timestamp(end), codes or ["0"], population, measure)
    return f, by_nat


# --------------------------------------------------------------------------
# Header, selection, notes
# --------------------------------------------------------------------------
def header(data: PreparedData, f: A.Filters) -> None:
    cpi = data.cpi
    last = pd.Timestamp(cpi["period"].max())
    h = cpi[(cpi["code"] == config.HEADLINE_CODE) & (cpi["population"] == f.population)].sort_values("period")
    series = h.set_index("period")["index"]
    derived = h.set_index("period")["source"].eq("D3-derived")
    chart = V.hero_chart(series, derived, f.start, f.end)
    first = series.dropna().index.min()
    chart_box = (f"<div class='pl-hc'><p class='pl-hc-t'>Overall prices · <b>{_esc(HOUSEHOLD_LABELS[f.population])}"
                 f"</b> · {first:%Y} – {last:%Y}</p>{chart}</div>") if chart else ""
    _html(
        "<div class='pl-hero'><div><p class='pl-kicker'>Bahrain cost-of-living monitor</p>"
        "<div class='pl-title'>PriceLens BH</div>"
        "<p class='pl-lead'>How prices are changing in Bahrain, by spending category and household group, "
        "and which categories to watch, from the official Consumer Price Index.</p><div class='pl-chips'>"
        "<span class='pl-chip'>Official data: <b>iGA, Kingdom of Bahrain</b></span>"
        f"<span class='pl-chip'><span class='pl-live'></span>Latest month: <b>{last:%B %Y}</b></span>"
        "<span class='pl-chip'>April 2019 = <b>100</b></span></div></div>"
        f"{chart_box}</div>")


def selection_bar(data: PreparedData, f: A.Filters) -> None:
    codes, _ = cd.usable_codes(data.cpi, f)
    chips = [f"Households: <b>{_esc(HOUSEHOLD_LABELS[f.population])}</b>",
             f"Period: <b>{pd.Timestamp(f.start):%b %Y} – {pd.Timestamp(f.end):%b %Y}</b>",
             f"Categories: <b>{len(codes)}</b>"]
    _html("<div class='pl-chips'>" + "".join(f"<span class='pl-chip'>{c}</span>" for c in chips) + "</div>")
    with st.expander("What do these numbers mean?"):
        cols = st.columns(2)
        for i, (term, meaning) in enumerate(E.GLOSSARY):
            cols[i % 2].markdown(f"**{term}**  \n{meaning}")


def _note(kind: str, text: str) -> None:
    _html(f"<div class='pl-note {kind}'>{NOTE_ICONS[kind]}<div>{text}</div></div>")


def data_notes(data: PreparedData, f: A.Filters, by_nat: bool) -> None:
    """Short, calm notes about the data behind this view (details live in Data & sources)."""
    if st.session_state.get("pl_nothing_picked"):
        _note("info", "No categories picked yet, so the page shows the overall index (All items). "
                      "Pick up to 8 in the sidebar, step 3.")
    q = data.quality
    row = q[q["check"] == config.D3_FINGERPRINT_CHECK]
    if len(row) and row.iloc[0]["status"] == "warning":
        _note("caution", "Dataset 3 on this server is not the exact file the group used, so weights and the "
                         "2010–2016 figures may differ from our report. See <b>Data &amp; sources</b>.")
    cpi = data.cpi
    have = cpi[(cpi["population"] == f.population) & cpi["index"].notna()]
    reason = E.selection_reason(cpi, f)
    if reason:                       # nothing at the end of the period: say why once, here
        _note("info", _esc(reason))
    elif f.population != config.NATIONAL:
        first = have["period"].min()
        if f.start < first:
            _note("info", f"{_esc(HOUSEHOLD_LABELS[f.population])}: figures start in {first:%B %Y}, so the "
                          "charts start there.")
    else:
        divisions_from = have.loc[have["level"] > 0, "period"].min()
        if f.start < divisions_from:
            _note("info", f"Before {divisions_from:%B %Y} only the overall index (All items) exists; spending "
                          f"categories start in {divisions_from:%B %Y}.")
        derived = have[(have["source"] == "D3-derived") & (have["period"] >= f.start) & (have["period"] <= f.end)]
        if len(derived):
            _note("info", "2010 values are calculated from iGA's 12-month changes (shown as derived), "
                          "not published index levels.")
    flagged = cd.flagged_values(data.discrepancies, f, by_nat)
    if len(flagged):
        pops = " and ".join(sorted(flagged["population"].unique())).replace("Non-", "non-")
        _note("caution", f"{len(flagged)} {pops} value{'s' if len(flagged) > 1 else ''} for "
                         f"{cd.month_span(flagged['period'])} used here {'differ' if len(flagged) > 1 else 'differs'} from iGA's own published table by "
                         f"up to {flagged['difference'].abs().max():.1f} points, so figures built on them may be "
                         "inaccurate. Affected rows are marked ⚠ below. Details: <b>Data &amp; sources</b>.")
    _, dropped = cd.usable_codes(data.cpi, f)
    if dropped:
        _note("info", f"{', '.join(dropped)}: not published for {f.population.replace('Non-', 'non-')} "
                      "households (only the overall index and the 12 main groups are), so left out.")


# --------------------------------------------------------------------------
# F3 - key numbers, findings and the summary table
# --------------------------------------------------------------------------
def _count_up(text: str) -> str:
    """The value as it counts up from zero to the exact figure (CSS only, no script).

    The figure itself stays in the page, hidden from view, for screen readers and copying; the counting copy is
    hidden from screen readers. Anything that is not a plain number ("n/a") is shown as it is."""
    m = re.fullmatch(r"([+-]?)(\d+)(?:\.(\d{1,2}))?(%?)", text)
    if not m:
        return _esc(text)
    sign, whole, frac, pct = m.groups()
    # sign, point and % are drawn by the style sheet too, so copying the card gives exactly the figure
    tenths = f"<span class='cf{' two' if len(frac) == 2 else ''}'></span>" if frac else ""
    return (f"<span class='pl-sr'>{_esc(text)}</span><span class='pl-cv' aria-hidden='true' data-s='{sign}' "
            f"data-p='{pct}' style='--ti:{int(whole)};--tf:{int(frac) if frac else 0}'><span class='ci'></span>"
            f"{tenths}</span>")


def _tint(colour: str, amount: float) -> str:
    """The colour mixed with white: amount 0 is white, 1 is the colour (for a lighter bar of the same hue)."""
    r, g, b = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
    return "#" + "".join(f"{round(255 - (255 - c) * amount):02x}" for c in (r, g, b))


def _card(label: str, fig: A.Figure | None, measure: str, say: str, tag: str, value_text: str | None = None,
          value: float | None = None, icon: str = "tag", spark: str = "", spark_cap: str = "",
          delay: float = 0.0) -> str:
    v = fig.value if fig is not None else value
    shown = value_text if value_text is not None else E.fmt_value(v, measure)
    kind, arrow = E.direction(v, measure)
    words = ({"up": "above 100", "down": "below 100", "flat": "at 100", "na": ""} if measure == "index"
             else {"up": "up", "down": "down", "flat": "no change", "na": ""})
    word = words[kind]
    chip = f"<span class='pl-dir {kind}'>{arrow} {word}</span>" if kind != "na" else ""
    c, bg = CARD_COLOURS[icon]
    ico = f"<span class='pl-ico'><svg viewBox='0 0 24 24'>{ICONS[icon]}</svg></span>"
    sp = f"{spark}<p class='pl-spark-cap'>{_esc(spark_cap)}</p>" if spark else ""
    return (f"<div class='pl-card' style='--c:{c};--bg:{bg};--d:{delay:.2f}s'><div class='top'>"
            f"<p class='lbl'>{_esc(label)}</p>{ico}</div>"
            f"<p class='val'>{_count_up(shown)} {chip}</p>{sp}<p class='say'>{_esc(say)}</p>"
            f"<span class='pl-tag'>{_esc(tag)}</span></div>")


def key_numbers(data: PreparedData, f: A.Filters) -> None:
    names = dict(zip(data.labels["code"], data.labels["name"], strict=True))
    codes, _ = cd.usable_codes(data.cpi, f)
    codes = codes or [config.HEADLINE_CODE]
    left, right = st.columns([3, 2])
    left.markdown("<p class='pl-section'>Key numbers</p>", unsafe_allow_html=True)
    focus = right.selectbox("Key numbers for", codes, key="f_focus_" + "_".join(codes),
                            format_func=lambda c: "Key numbers for: " + _label(c, names),
                            label_visibility="collapsed")
    s = A.summary_figures(data.cpi, f, focus)
    end = pd.Timestamp(f.end)
    start = s["range_start"]                             # the first month with data, e.g. "2019-05"
    first = pd.Timestamp(start) if start else pd.Timestamp(f.start)
    period = f"{first:%b %Y} – {end:%b %Y}"
    # On screen only: config.HEADLINE_NAME stays as it is, because the model's tools use it.
    what = "Overall prices" if focus == config.HEADLINE_CODE else E.display_name(s["name"])
    who = HOUSEHOLD_LABELS[f.population].replace(" (national)", "")
    _html(f"<p class='pl-section-sub'>{_esc(what)} · {_esc(who)} · {_esc(period)}</p>")

    def span(ser: pd.Series) -> str:
        have = ser.dropna()
        return f"{have.index[0]:%b %Y} – {have.index[-1]:%b %Y}" if len(have) else period

    def level(v) -> str:
        return E.fmt_value(v, "index")

    # Standard charts with their numbers written on them (spec of 18 December 2026): card 1 bars of the price
    # level (base, a year ago, now), card 2 columns of the monthly change, card 3 a line of the yearly change,
    # card 4 bars of the price level at the start and end of the period, with the change between them.
    k = cd.card_series(data.cpi, f, focus)
    derived = k["derived"]

    def month(m) -> str:                                 # a month iGA did not publish (2010) is marked
        return f"{m:%b %Y}" + (" (derived)" if m in derived else "")

    def bar(v, m, role: str, fill: str, strong: bool = False) -> dict:
        lines = [f"{m:%b %Y}", "(derived)" if m in derived else role]
        short = [f"{m:%b}", f"{m:%Y}" + ("*" if m in derived else "")]      # a narrow card: "Aug" / "2025"
        return {"value": v, "text": level(v) if v is not None else "", "lines": lines, "short": short,
                "fill": fill, "strong": strong, "tip": f"{month(m)}: {level(v)}" if v is not None else ""}

    accent = {key: v[0] for key, v in CARD_COLOURS.items()}     # each chart in its card's own colour
    (ya_m, ya_v), (end_m, end_v) = k["year_ago"], k["end"]
    card1 = V.level_bars([
        {"value": 100.0, "text": "100", "lines": ["Base", "(Apr 2019)"], "short": ["Base", "Apr 19"],
         "fill": "#c9d1dc", "tip": "Base: April 2019 = 100, by definition"},
        bar(ya_v, ya_m, "year ago", _tint(accent["tag"], 0.45)),
        bar(end_v, end_m, "now", accent["tag"], strong=True)])
    mom, yoy = k["mom"], k["yoy"]
    card2 = V.change_columns(mom.tolist(), list(mom.index))
    last_yoy = yoy.dropna()
    card3 = V.trend_line(yoy.tolist(), list(yoy.index), accent["trend"], cd.card_month_ticks(yoy.index),
                         end_text=E.fmt_value(float(last_yoy.iloc[-1]), "yoy") if len(last_yoy) else "",
                         derived=derived)
    over = s["over_range_pct"]
    (f_m, f_v) = k["first"]
    card4 = V.level_bars([bar(f_v, f_m, "start", _tint(accent["range"], 0.45)),
                          bar(end_v, end_m, "end", accent["range"], strong=True)],
                         change={"text": E.fmt_value(over, "yoy"), "kind": E.direction(over, "yoy")[0]}
                         if over is not None else None) if f_m is not None else ""
    dotted = " · dotted = derived (2010)" if any(m in derived for m in last_yoy.index) else ""
    cards = [
        _card("Price level", s["index"], "index", E.sentence(s["index"], "index"), "Index · April 2019 = 100",
              icon="tag", spark=card1, spark_cap="The index at the base, a year ago and now", delay=0.0),
        _card("Monthly change", s["mom"], "mom", E.sentence(s["mom"], "mom"), "Month-on-month", icon="calendar",
              spark=card2, spark_cap=f"{span(mom)} · red = rose, blue = fell, grey = no change", delay=0.08),
        _card("Yearly change (inflation)", s["yoy"], "yoy", E.sentence(s["yoy"], "yoy"), "Year-on-year",
              icon="trend", spark=card3, spark_cap=f"{span(yoy)} · dashed line = 0%{dotted}", delay=0.16),
        _card("Change over your period", None, "base", E.period_sentence(over, start, f.end),
              f"From {pd.Timestamp(start):%b %Y}" if start else "Period change",
              value_text=E.fmt_value(over, "yoy"), value=over, icon="range", spark=card4,
              spark_cap="The index at the start and end of your period"
              + (f" · {f_m:%b %Y}: derived, not published by iGA" if f_m in derived else ""), delay=0.24),
    ]
    for col, card in zip(st.columns(4), cards, strict=True):
        with col:
            _html(card)


def findings(data: PreparedData, f: A.Filters) -> None:
    # Always the yearly change (annual inflation), whatever a chart's own filter shows; the report says the same.
    f = replace(f, measure="yoy")
    measure = f.measure
    items = E.key_findings_tagged(data.cpi, data.weights, f,
                                  cd.end_month_flagged_codes(data.discrepancies, f, measure))
    if not items:
        return
    badge = {"overall": "●", "up": "▲", "down": "▼", "driver": "◆"}
    rows = "".join(
        f"<div class='pl-find'><span class='b {kind}'>{badge[kind]}</span><span>"
        + _md_bold(text) + "</span></div>"
        for kind, text in items)
    _html(f"<div class='pl-findings'><p class='h'>In plain words</p>{rows}</div>")


def summary_table(data: PreparedData, f: A.Filters) -> None:
    show = R.summary_frame(data, f)          # the same figures as the CSV and the summary report (F9)
    if show.empty:
        return
    csv = show.to_csv(index=False).encode("utf-8-sig")              # the CSV keeps the codes
    show = show.assign(Category=show["Category"].str.replace(r"^[0-9.]+\s+", "", regex=True))
    _html("<div class='pl-chart-h'><span class='t'>Your categories in numbers</span>"
          f"<span class='pl-when'>{pd.Timestamp(f.end):%B %Y}</span></div>")
    pct = "%.1f%%"
    _show(st.dataframe, show, hide_index=True, column_config={
        "Category": st.column_config.TextColumn(width="large"),     # long group names are not cut off
        "Price level": st.column_config.NumberColumn(format="%.1f", help=E.MEASURES["index"]["help"]),
        "vs previous month (%)": st.column_config.NumberColumn(format=pct, help=E.MEASURES["mom"]["help"]),
        "vs a year earlier (%)": st.column_config.NumberColumn(format=pct, help=E.MEASURES["yoy"]["help"]),
        "vs April 2019 (%)": st.column_config.NumberColumn(format=pct, help=E.MEASURES["base"]["help"]),
        "Over your period (%)": st.column_config.NumberColumn(
            format=pct, help="Change from the first month of your period that has data to the last month."),
    })
    cov = cd.data_coverage(data.cpi, f)
    left, right = st.columns([3, 1])
    if cov["missing"]:
        left.caption(f"{cov['missing']} months with no published value are left empty, never estimated.")
    right.download_button("Download these figures (CSV)", csv,
                          file_name=f"pricelens_{pd.Timestamp(f.end):%Y-%m}.csv", mime="text/csv",
                          key="dl_summary")


# --------------------------------------------------------------------------
# F3 - charts (each says what it answers and how to read it)
# --------------------------------------------------------------------------
def _panel(key: str):
    """A white box around a chart or table (bordered container; styled through its key)."""
    try:
        return st.container(border=True, key=f"pl_panel_{key}")
    except TypeError:                     # Streamlit before keyed containers
        return st.container(border=True)


def _nothing(data: PreparedData, f: A.Filters) -> None:
    """Empty chart: say why, for this chart's own filter, and what to choose instead."""
    reason = E.selection_reason(data.cpi, f)
    st.caption(reason or f"No published values for this selection in {pd.Timestamp(f.end):%B %Y}.")


def chart_kind(key: str) -> str:
    """The chart's type in two words ("Heat map"), shown in a small label beside its title."""
    return E.CHARTS[key]["type"].split(" · ")[0]


def chart_header(key: str, suffix: str = "", measure: str | None = None) -> None:
    title, short = E.chart_text(key, measure)
    kind = chart_kind(key)
    label = f"<span class='pl-kind'>{_esc(kind)}</span>" if kind != "Table" else ""
    _html(f"<div class='pl-chart-h'><span class='t'>{_esc(title)}</span>{label}"
          f"<span class='pl-when'>{_esc(suffix)}</span></div>"
          f"<p class='pl-chart-read'>{_esc(short)}</p>")


def chart_trend(data: PreparedData, f: A.Filters) -> None:
    head = st.container()                 # the title goes above the filter, but its words follow the filter
    f = replace(f, measure=measure_switch("f_measure"))
    with head:
        chart_header("trend", f"{pd.Timestamp(f.start):%b %Y} – {pd.Timestamp(f.end):%b %Y}", f.measure)
    df = cd.trend(data.cpi, f)
    if df.empty or df["value"].isna().all():
        _nothing(data, f)
        return
    names = dict(zip(data.labels["code"], data.labels["name"], strict=True))
    codes, _ = cd.usable_codes(data.cpi, f)
    # The axis starts at the first month with a value (e.g. May 2019 for Bahraini households), not at
    # empty years at the start of the period; the note above the charts says when figures begin.
    first = max(pd.Timestamp(f.start), pd.Timestamp(df.dropna(subset=["value"])["period"].min()))
    df = df[df["period"] >= first]
    label_of = {f"{c} {names.get(c, '')}": _label(c, names) for c in codes}
    df["category"] = df["category"].map(lambda x: label_of.get(x, x))
    n_months = df["period"].nunique()
    # Labels only for months inside the data, so the axis never shows a month after August 2026
    # (the right-hand margin below is just room for the end labels).
    ticks = [alt.DateTime(year=p.year, month=p.month, date=1) for p in cd.month_ticks(first, f.end)]
    if n_months > 48:     # long range: one label per year, no dots
        axis = alt.Axis(format="%Y", values=ticks, labelAngle=0, grid=False)
    else:
        axis = alt.Axis(format="%b %Y", values=ticks, labelAngle=-40, grid=False)
    y_title = MEASURE_LABELS[f.measure]
    ref = 100 if f.measure == "index" else 0     # what the dashed line means is in the line above the chart
    last = df.dropna(subset=["value"]).sort_values("period").groupby("category", as_index=False).tail(1)
    end_labels = len(last) <= 4        # more lines than that: the legend below names them, no end labels
    end = pd.Timestamp(f.end)
    if end_labels:
        end += pd.DateOffset(months=max(2, n_months // 10))                   # room for the end labels
    x = alt.X("period:T", title=None, axis=axis,
              scale=alt.Scale(domain=[alt.DateTime(year=first.year, month=first.month, date=1),
                                      alt.DateTime(year=end.year, month=end.month, date=1)]))
    # Dots on every month only for a year or less; over longer periods they crowd the lines (the end labels and
    # the tooltip still give each value).
    point = alt.OverlayMarkDef(size=36, filled=True, stroke=SURFACE, strokeWidth=2) if n_months <= 13 else False
    # Legend in two columns under the chart, so long category names stay short enough to read in one glance.
    colour = alt.Color("category:N", title=None, scale=_series_scale(codes, names),
                       legend=alt.Legend(columns=2, labelLimit=240, symbolType="stroke"))
    line = alt.Chart(df).mark_line(strokeWidth=2, strokeCap="round", strokeJoin="round", point=point).encode(
        x=x, y=alt.Y("value:Q", title=y_title, scale=alt.Scale(zero=False)), color=colour,
        tooltip=[alt.Tooltip("category:N", title="Category"),
                 alt.Tooltip("period:T", format="%B %Y", title="Month"),
                 alt.Tooltip("value:Q", format=".1f", title=y_title)])
    rule_line = alt.Chart(pd.DataFrame({"y": [ref]})).mark_rule(
        color=AXIS, strokeWidth=1, strokeDash=[4, 4]).encode(y="y:Q")
    layers = rule_line + line
    if end_labels:
        last = last.assign(text=last["value"].map(lambda v: E.fmt_value(v, f.measure)),
                           label_y=cd.spread_labels(last["value"], df["value"].tolist() + [ref], 270))
        layers += alt.Chart(last).mark_text(align="left", dx=7, fontSize=11, fontWeight=600).encode(
            x=x, y=alt.Y("label_y:Q", title=y_title), text="text:N",
            color=alt.Color("category:N", scale=_series_scale(codes, names), legend=None))
    _chart(layers, height=320)


def chart_comparison(data: PreparedData, f: A.Filters, by_nat: bool) -> None:
    head = st.container()
    f = replace(f, measure=measure_switch("f_measure_cmp"))
    by_nat = st.toggle("Compare all three household groups", value=False, key="f_bynat",
                       help="National, Bahraini and non-Bahraini bars next to each other, for the overall index "
                            "and the 12 main groups.")
    with head:
        chart_header("comparison", f"{pd.Timestamp(f.end):%B %Y}", f.measure)
    df = cd.comparison(data.cpi, f, by_nat).dropna(subset=["value"])
    if df.empty:
        _nothing(data, f)
        return
    if by_nat and df.groupby("code")["group"].nunique().min() < 3:
        st.caption("Bahraini and non-Bahraini figures exist only for the overall index and the 12 main groups; "
                   "other categories show all households only.")
    df["label"] = df["name"].map(E.display_name)
    df["text"] = df["value"].map(lambda v: E.fmt_value(v, f.measure))
    df["group"] = df["group"].map(lambda g: HOUSEHOLD_LABELS.get(g, g))
    # Bars start at the reference line: 0 for changes, 100 for the price level (April 2019 = 100). From 0, every
    # price-level bar would be about 100 long and the differences would be hard to see. So the bars are drawn
    # as the distance from the reference, and the axis labels add the reference back (95, 100, 105 ...).
    ref = 100 if f.measure == "index" else 0
    df["dist"] = df["value"] - ref
    groups = [HOUSEHOLD_LABELS[g] for g in config.POPULATIONS if HOUSEHOLD_LABELS[g] in set(df["group"])]
    groups = groups or list(df["group"].unique())
    colours = {HOUSEHOLD_LABELS[k]: v for k, v in POPULATION_COLOURS.items()}
    colour = alt.Color("group:N", title=None,
                       scale=alt.Scale(domain=groups, range=[colours.get(g, SERIES[0]) for g in groups]),
                       legend=alt.Legend() if by_nat else None)
    # An explicit order: a sort by field is dropped when bars and labels are layered.
    order = df.groupby("label")["value"].max().sort_values(ascending=False).index.tolist()
    y = alt.Y("label:N", sort=order, title=None,       # long names in full ("Housing, Water, Electricity ...")
              axis=alt.Axis(labelLimit=300, ticks=False, domain=False, labelFontSize=11.5))
    domain = _padded_domain(df["dist"])
    axis = alt.Axis(gridColor=GRID, values=_even_ticks(domain))
    if ref:
        axis = alt.Axis(gridColor=GRID, values=_even_ticks(domain), labelExpr=f"format(datum.value + {ref}, '.1~f')")
    x = alt.X("dist:Q", title=MEASURE_LABELS[f.measure], axis=axis, scale=alt.Scale(domain=domain, nice=False))
    base = alt.Chart(df).encode(y=y, x=x)
    if by_nat:   # National first, then Bahraini, then Non-Bahraini, in every group
        base = base.encode(yOffset=alt.YOffset("group:N", sort=groups))
    bars = base.mark_bar(size=14 if by_nat else 18, cornerRadiusEnd=4).encode(
        color=colour, tooltip=[alt.Tooltip("label:N", title="Category"), alt.Tooltip("group:N", title="Households"),
                               alt.Tooltip("text:N", title=MEASURE_LABELS[f.measure])])
    pos = base.transform_filter("datum.dist >= 0").mark_text(align="left", dx=5, color=INK_2, fontSize=11).encode(
        text="text:N")
    neg = base.transform_filter("datum.dist < 0").mark_text(align="right", dx=-5, color=INK_2, fontSize=11).encode(
        text="text:N")
    zero = alt.Chart(pd.DataFrame({"dist": [0]})).mark_rule(color=AXIS, strokeWidth=1).encode(x=x)   # the reference
    n_rows = df["label"].nunique() * (3 if by_nat else 1)
    _chart(zero + bars + pos + neg, height=max(320, 34 * n_rows))


def chart_composition(data: PreparedData, f: A.Filters) -> None:
    """Spending tab: the weights, then the contributions, each in its own full-width panel (side by side, the
    long group names left the bars too little room and the largest value label was cut off)."""
    if data.weights is None:
        with _panel("spending"):
            _note("caution", "The spending weights (Dataset 3) could not be loaded. Online, this means the file "
                             "could not be fetched from iGA's website; on your computer, run "
                             "<code>python -m scripts.download_sources</code>.")
            if st.button("Try again to fetch Dataset 3 from iGA"):
                _load.clear()
                st.rerun()
        return
    try:
        comp = cd.basket(data.cpi, data.weights, f)
        has_contrib = comp["contribution_pts"].notna().any()
    except A.DataUnavailable:
        has_contrib = False
    if not has_contrib:     # the weights are one fixed basket, so they can still be shown from the latest month
        latest = pd.Timestamp(data.cpi["period"].max())
        comp = cd.basket(data.cpi, data.weights, A.Filters(latest, latest, f.codes, f.population, f.measure))
    comp["label"] = comp["name"].map(E.display_name)
    note = ("One fixed national basket (iGA Table 2.01): it does not change with the period"
            + (" and is also used for Bahraini and non-Bahraini households." if f.population != config.NATIONAL
               else "."))
    with _panel("weights"):
        chart_header("weights")
        st.caption(note)
        y = alt.Y("label:N", sort="-x", title=None, axis=alt.Axis(labelLimit=380, ticks=False, domain=False))
        base = alt.Chart(comp).encode(y=y, x=alt.X("weight:Q", title="Share of household spending (%)",
                                                   axis=alt.Axis(values=_even_ticks([0.0, float(comp["weight"].max())]))))
        bars = base.mark_bar(size=16, cornerRadiusEnd=4).encode(
            color=alt.condition("datum.selected", alt.value(SERIES[0]), alt.value(AXIS)),
            tooltip=[alt.Tooltip("label:N", title="Spending group"),
                     alt.Tooltip("weight:Q", format=".1f", title="Share of spending (%)")])
        text = base.mark_text(align="left", dx=5, color=INK_2, fontSize=11).encode(text="w_text:N")
        _chart(bars + text, height=430)

    with _panel("contributions"):
        chart_header("contributions", f"{pd.Timestamp(f.end):%B %Y}")
        if not has_contrib:
            start = cd.contributions_from(data.cpi)
            _note("info", f"This chart needs each spending group's yearly change, which starts in {start:%B %Y} "
                          f"(the groups start in {start - pd.DateOffset(months=12):%B %Y}). Choose a period that "
                          f"ends in {start:%B %Y} or later.")
            return
        st.caption(f"All households (iGA publishes spending weights only for the whole country). Overall yearly "
                   f"change: {comp.attrs['headline_yoy']:+.1f}%; the bars add up to "
                   f"{comp.attrs['sum_of_contributions']:+.2f} points (our approximation).")
        c = comp.dropna(subset=["contribution_pts"])
        order = c.sort_values("contribution_pts", ascending=False)["label"].tolist()
        y = alt.Y("label:N", sort=order, title=None, axis=alt.Axis(labelLimit=380, ticks=False, domain=False))
        domain = _padded_domain(c["contribution_pts"])
        base = alt.Chart(c).encode(y=y, x=alt.X("contribution_pts:Q", title="Percentage points of the yearly change",
                                                scale=alt.Scale(domain=domain, nice=False),
                                                axis=alt.Axis(values=_even_ticks(domain))))
        bars = base.mark_bar(size=16, cornerRadiusEnd=4).encode(
            color=alt.condition("datum.contribution_pts >= 0", alt.value(UP), alt.value(DOWN)),
            opacity=alt.condition("datum.selected", alt.value(1.0), alt.value(0.35)),
            tooltip=[alt.Tooltip("label:N", title="Spending group"),
                     alt.Tooltip("contribution_pts:Q", format="+.2f", title="Points")])
        pos = base.transform_filter("datum.contribution_pts >= 0").mark_text(
            align="left", dx=5, color=INK_2, fontSize=11).encode(text="c_text:N")
        neg = base.transform_filter("datum.contribution_pts < 0").mark_text(
            align="right", dx=-5, color=INK_2, fontSize=11).encode(text="c_text:N")
        _chart(bars + pos + neg, height=430)


def year_table(data: PreparedData, f: A.Filters) -> None:
    """Annual averages for whole calendar years: how this year compares with earlier ones."""
    t = cd.annual_table(data.cpi, f)
    chart_header("years", HOUSEHOLD_LABELS[f.population])
    if t.empty:
        st.caption("No complete calendar year in this period: an annual average needs all 12 months. "
                   "Choose a longer period.")
        return
    names = dict(zip(data.labels["code"], data.labels["name"], strict=True))
    show = t.assign(Category=[_label(c, names) for c in t["code"]]).drop(columns=["code", "name"])
    years = [str(y) for y in t.attrs["years"]]
    change = t.attrs["change_col"]
    show = show[["Category", *years, change]]
    show["Note"] = cd.annual_table_notes(t, data.discrepancies, f.population)
    if not show["Note"].any():
        show = show.drop(columns=["Note"])
    _show(st.dataframe, show, hide_index=True, column_config={
        "Category": st.column_config.TextColumn(width="large"),
        **{y: st.column_config.NumberColumn(format="%.1f", help=f"Average price level in {y} (April 2019 = 100)")
           for y in years},
        change: st.column_config.NumberColumn(format="%+.1f%%", help="Change in the annual average price level "
                                                                     "from the year before"),
    })
    notes = []
    in_period = range(pd.Timestamp(f.start).year, pd.Timestamp(f.end).year + 1)
    if len(years) < len([y for y in in_period if y not in t.attrs["left_out"]]):
        notes.append(f"Showing the latest {len(years)} complete years in your period.")
    if t.attrs["left_out"]:
        notes.append(f"Not shown: {', '.join(map(str, t.attrs['left_out']))}, because an annual average needs all "
                     "12 months.")
    if notes:
        st.caption(" ".join(notes))


def chart_heatmap(data: PreparedData, f: A.Filters) -> None:
    head = st.container()
    f = replace(f, measure=measure_switch("f_measure_heat"))
    with head:
        chart_header("heatmap", measure=f.measure)
    df = cd.heatmap(data.cpi, f)
    if df.empty:
        _nothing(data, f)
        return
    names = dict(zip(data.labels["code"], data.labels["name"], strict=True))
    df["category"] = df["category"].map(lambda x: _label(x.split(" ")[0], names))
    mid = 100 if f.measure == "index" else 0
    lo, hi = df["value"].min(), df["value"].max()
    span = max(abs(lo - mid), abs(hi - mid)) or 1
    n_months = df["period"].nunique()
    if n_months > 36:    # many months: label each January only
        x_axis = alt.Axis(labelExpr="month(datum.value) == 0 ? timeFormat(datum.value, '%Y') : ''",
                          labelAngle=0, ticks=False, domain=False)
    elif n_months > 13:  # up to 3 years: every third month (Jan, Apr, Jul, Oct), level, so it reads at a glance
        # "greedy" drops a label only where it would overlap the one before (on a narrow screen: every other one)
        x_axis = alt.Axis(labelExpr="month(datum.value) % 3 == 0 ? timeFormat(datum.value, '%b %y') : ''",
                          labelAngle=0, labelOverlap="greedy", ticks=False, domain=False)
    else:                # a year or less: every month that fits
        x_axis = alt.Axis(format="%b %y", labelAngle=0, labelOverlap="greedy", ticks=False, domain=False)
    heat = alt.Chart(df).mark_rect(stroke=SURFACE, strokeWidth=1.5, cornerRadius=2).encode(
        x=alt.X("yearmonth(period):O", title=None, axis=x_axis),
        y=alt.Y("category:N", title=None, axis=alt.Axis(labelLimit=320, ticks=False, domain=False,
                                                        labelFontSize=12, labelPadding=8)),
        color=alt.Color("value:Q", title=MEASURE_LABELS[f.measure],
                        # "lab" blends straight from grey to red or blue (the default turned the blue half purple)
                        scale=alt.Scale(domain=[mid - span, mid, mid + span], range=[DOWN, NEUTRAL, UP],
                                        interpolate="lab"),
                        legend=alt.Legend(orient="right", gradientLength=220, gradientThickness=14)),
        tooltip=[alt.Tooltip("category:N", title="Category"), alt.Tooltip("period:T", format="%B %Y", title="Month"),
                 alt.Tooltip("value:Q", format=".1f", title=MEASURE_LABELS[f.measure])])
    _chart(heat, height=max(220, 44 * df["category"].nunique()))     # large rows: the heat map is easy to read


def priority_section(data: PreparedData, f: A.Filters) -> None:
    _html("<p class='pl-section'>Which spending groups need watching?</p>"
          f"<p class='pl-section-sub'>{pd.Timestamp(f.end):%B %Y} · {_esc(HOUSEHOLD_LABELS[f.population])}. "
          "Each main spending group is checked against four criteria. The table shows the evidence; "
          "analysts decide.</p>")
    t = A.priority_table(data.cpi, data.weights, f.end, codes=f.codes, population=f.population)
    if t["yoy"].isna().all():
        groups = data.labels.loc[data.labels["level"] == 1, "code"].tolist()
        start = cd.first_value_month(data.cpi, f.population, groups, "yoy")
        _note("info", f"The watch list compares the spending groups' yearly changes, which for "
                      f"{_esc(E.POP_WORDS[f.population])} start in {start:%B %Y}. Choose a period that ends in "
                      f"{start:%B %Y} or later.")
        return
    r = t.attrs["rules"]
    show = pd.DataFrame({
        "Spending group": t["name"].map(E.display_name),
        "Criteria met": t["criteria_met"],
        "Why to watch": [E.priority_reasons(row, r) for _, row in t.iterrows()],
        "vs a year earlier (%)": t["yoy"],
        "vs April 2019 (%)": t["base"],
        "Share of spending (%)": t["weight"],
        "Bahraini minus non-Bahraini (points)": t["gap_bh_minus_nonbh"],
    })
    _show(st.dataframe, show, hide_index=True, column_config={
        "Criteria met": st.column_config.ProgressColumn("Criteria met", min_value=0, max_value=4, format="%d of 4",
                                                        help="How many of the four criteria the group meets."),
        "Why to watch": st.column_config.TextColumn(width="large"),
        "vs a year earlier (%)": st.column_config.NumberColumn(format="%.1f%%"),
        "vs April 2019 (%)": st.column_config.NumberColumn(format="%.1f%%"),
        "Share of spending (%)": st.column_config.NumberColumn(format="%.1f%%"),
        "Bahraini minus non-Bahraini (points)": st.column_config.NumberColumn(
            format="%.1f", help="Year-on-year change for Bahraini households minus non-Bahraini households."),
    })
    if t["gap_bh_minus_nonbh"].isna().all():
        gap_from = cd.first_value_month(data.cpi, "Bahraini", [config.HEADLINE_CODE], "yoy")
        st.caption(f"Criterion 4 (different for households) can be checked from {gap_from:%B %Y}, the first "
                   "yearly change for Bahraini and non-Bahraini households.")
    flags = cd.priority_flagged(data.discrepancies, f)
    if len(flags):
        _note("caution", f"The household-gap criterion uses 2022 values that differ from iGA's own table "
                         f"(groups {', '.join(sorted(flags['code'].unique()))}); treat those results with care.")
    with st.expander("The four criteria"):
        st.markdown(
            f"1. **Fastest rising:** among the {r['rising_fastest_top_n']} largest year-on-year increases.\n"
            f"2. **Furthest from April 2019:** among the {r['furthest_from_base_top_n']} largest changes since the "
            "base period, up or down.\n"
            f"3. **Large share of spending:** at least {r['large_weight_min']:g}% of household spending.\n"
            f"4. **Different for households:** Bahraini and non-Bahraini yearly changes at least "
            f"{r['nationality_gap_min']:g} points apart.\n\n"
            "Ranks are across all 12 groups; the table shows the groups in your selection "
            "(all 12 when only the overall index is selected).")


def sources_section(data: PreparedData) -> None:
    items = "".join(f"<li>{_md_bold(t)}</li>" for t in E.LIMITS)
    _html(f"<div class='pl-note info pl-block'><p class='pl-note-h'>{NOTE_ICONS['info']}Before you quote a figure</p>"
          f"<ul class='pl-limits'>{items}</ul></div>")
    _html("<p class='pl-section'>Where the data comes from</p>"
          "<p class='pl-section-sub'>All figures come from the Information &amp; eGovernment Authority (iGA). "
          "Changes, rankings and contributions are our own calculations, not official iGA figures.</p>")
    _show(st.dataframe, pd.DataFrame([
        {"Dataset": k, "Title": v["title"], "Used for": use, "Coverage": v["coverage"], "Retrieved": v["retrieved"],
         "Terms": v["licence"], "Link": v["url"], "Terms link": v.get("licence_url", "")}
        for (k, v), use in zip(config.SOURCES.items(), [
            "National index, all 69 categories", "Bahraini vs non-Bahraini index",
            "Spending weights (Table 2.01), overall index 2011-2016 (Table 1), 2010 derived"], strict=True)]),
        hide_index=True,
        column_config={"Link": st.column_config.LinkColumn(), "Terms link": st.column_config.LinkColumn()})
    _html("<p class='pl-section'>What the data covers</p>"
          "<p class='pl-section-sub'>Counted from the prepared data each time the app starts. Missing values "
          "are left as gaps: they are never filled in or estimated.</p>")
    _show(st.dataframe, cd.coverage(data.cpi, data.weights), hide_index=True)
    if data.discrepancies is not None and len(data.discrepancies):
        d = data.discrepancies
        with st.expander(f"Known issue in the source: {len(d)} values in 2022 (Dataset 2)", expanded=False):
            by_pop = d.groupby("population").agg(n_values=("code", "size"), n_series=("code", "nunique"))
            parts = [f"{r.n_values} values in {r.n_series} {pop} series" for pop, r in by_pop.iterrows()]
            st.markdown(
                f"For **{len(d)} values** ({'; '.join(parts)}), iGA's portal file (Dataset 2) differs from iGA's own "
                "published Table 3. Table 3 adds up to the published overall index; Dataset 2 does not, so the "
                "portal values are probably wrong. The dashboard keeps the published Dataset 2 values and "
                "marks every figure that uses these values.")
            show = d.copy()
            show["period"] = show["period"].dt.strftime("%b %Y")
            _show(st.dataframe, show.rename(columns={
                "code": "Code", "name": "Spending group", "period": "Month", "population": "Households",
                "dataset2": "Dataset 2", "iga_table3": "iGA Table 3", "difference": "Difference"}), hide_index=True,
                column_config={c: st.column_config.NumberColumn(format="%.1f")
                               for c in ["Dataset 2", "iGA Table 3", "Difference"]})
    with st.expander("Data preparation checks"):
        st.caption("Every check made in code when the data was prepared. Full write-up: docs/data_pipeline.md.")
        _show(st.dataframe, data.quality.astype({"result": str}), hide_index=True)   # mixed numbers and text


# --------------------------------------------------------------------------
# F9 - summary report
# --------------------------------------------------------------------------
def series_colours(codes: list[str]) -> dict[str, str]:
    """The colour each selected category has on the dashboard's charts (headline in neutral ink)."""
    out, k = {}, 0
    for code in codes:
        if code == config.HEADLINE_CODE:
            out[code] = HEADLINE_COLOUR
        else:
            out[code] = SERIES[k % len(SERIES)]
            k += 1
    return out


def report_step(data: PreparedData, f: A.Filters, by_nat: bool) -> None:
    """Sidebar step 4: download a summary report of what is on screen, with the last answer, and the one-page
    brief for managers (enhancement 3)."""
    turns = st.session_state.get(ask.TURNS_KEY) or []
    last = turns[-1] if turns else None
    version = st.session_state.get(SV.STATE_KEY, SV.DEFAULT_VERSION)
    codes, _ = cd.usable_codes(data.cpi, f)
    _step(4, "Report")
    st.caption("Key figures, charts and plain-words findings for your current filters"
               + (", with your last question, its answer and the document passages it cites."
                  if last else ". Ask a question first to add its answer and cited passages."))
    try:
        page = R.build(data, f, by_nat, answer=last, colours=series_colours(codes),
                       settings_rows=SV.rows(version, SV.documents_available()))
    except Exception as exc:              # a report problem must never break the dashboard
        st.caption(f"The report could not be built for this selection ({exc.__class__.__name__}).")
        return
    _show(st.download_button, "Download the summary report", data=page.encode("utf-8"),
          file_name=R.file_name(f), mime="text/html", key="dl_report", type="primary")
    st.caption("Opens in any browser; print it to save a PDF.")
    # Enhancement 3: the same figures, findings and sources on one A4 page, for a manager (docs/enhancement_brief.md)
    try:
        one_page = B.build(data, f, answer=last)
    except Exception as exc:              # the brief must never break the dashboard either
        st.caption(f"The one-page brief could not be built for this selection ({exc.__class__.__name__}).")
        return
    _show(st.download_button, "Download the one-page brief (for managers)", data=one_page.encode("utf-8"),
          file_name=B.file_name(f), mime="text/html", key="dl_brief")
    st.caption("The headline, the key figures and the answer with its sources, on one A4 page.")


# --------------------------------------------------------------------------
# The page
# --------------------------------------------------------------------------
def render_dashboard(data: PreparedData | None = None, show_header: bool = True) -> A.Filters:
    data = data or _load()
    _html(CSS)
    with st.sidebar:
        f, by_nat = sidebar_filters(data)
    if show_header:
        header(data, f)
    selection_bar(data, f)
    data_notes(data, f, by_nat)

    # Organised for employees (feedback of 6 December 2026): every part is one click away at the top.
    # No Usage tab: the query log is still stored in the database, and its analysis is written by
    # scripts/analyse_query_log.py to docs/query_log_analysis.md, outside the app.
    overview, asking, charts, spending, watch, sources = st.tabs(
        ["Overview", "Ask a question", "Charts", "Spending", "Watch list", "Data & sources"])
    with overview:
        key_numbers(data, f)
        findings(data, f)
        with _panel("summary"):
            summary_table(data, f)
        with _panel("years"):
            year_table(data, f)
    with asking, _panel("ask"):
        ask.render_ask(data)
    with charts:                         # each chart full width, so names, values and buttons are never cut off
        with _panel("trend"):
            chart_trend(data, f)
        with _panel("comparison"):
            chart_comparison(data, f, by_nat)
        with _panel("heatmap"):
            chart_heatmap(data, f)
    with spending:
        chart_composition(data, f)
    with watch, _panel("watch"):
        priority_section(data, f)
    with sources, _panel("sources"):
        sources_section(data)

    with st.sidebar:                     # after the tabs, so the report includes the newest answer
        report_step(data, f, by_nat)

    st.divider()
    st.caption(config.ATTRIBUTION)
    st.caption(config.OWN_ANALYSIS_NOTE)
    return f


if __name__ == "__main__":
    st.set_page_config(page_title="PriceLens BH · Bahrain cost of living", page_icon="📊", layout="wide")
    render_dashboard()
