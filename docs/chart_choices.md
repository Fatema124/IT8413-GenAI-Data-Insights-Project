# Chart choices (for the report and the presentation)

Why each view on the dashboard uses the chart type it does. The on-screen title and reading line come
from the same source, `src/dashboard/explain.py`. On screen, each chart shows only its type, in a small
label beside its title (Line chart, Bar chart, Heat map); the reasons below are for the report and the
presentation, so the page stays short (tutor feedback, 6 December 2026).

| View | Question it answers | Chart type | Why this chart |
|---|---|---|---|
| Charts tab (top left) | How have prices changed over time? | Line chart · change over time | A line is the clearest way to show how a value moves month by month and to compare a few categories on one scale. Brief F3: change over time. |
| Charts tab (top right) | How do the categories compare? | Bar chart · comparison between categories | Bars of the same width are compared by length, which people read more accurately than angles or colours. Brief F3: comparison between categories. |
| Spending tab (left) | What do households spend their money on? | Bar chart · composition | With 12 groups, a sorted bar chart shows the shares far more clearly than a pie chart. Brief F3: composition. |
| Spending tab (right) | What pushed overall prices up or down? | Bar chart · contribution to inflation | A category matters by how much it changed AND how much households spend on it. This chart combines the two, so it explains the headline figure. |
| Charts tab (below, full width) | Which months saw the biggest changes? (with *Price level* chosen: How high were prices, month by month?) | Heat map · distribution across categories and months | A heat map shows many months and categories at once, so patterns such as a seasonal rise or one unusual month stand out. Red = above the reference (no change, or April 2019 = 100), blue = below, grey = about the same; the line under the title changes with the measure. Brief F3: distribution. |
| Overview tab (below the categories table) | How did whole years compare? | Table · annual averages | Replies often compare this year with earlier ones; the average of all 12 months smooths out single months, and a year is shown only when all 12 months are published. A table gives the exact figures to quote. Proposal: comparisons between periods, including annual averages. |

Other views, all in the Overview tab except the last: four key-number cards (each with a plain-language sentence and the name of the measure),
an "In plain words" summary generated from the data, a table of every selected category with a CSV
download, and the monitoring-priorities table with a plain reason for each spending group.

## Motion and finish (15 December 2026)

The page uses short, purposeful motion so that a first-time user sees where to look, in the order the page is
read. All of it is in the page's style sheet (`CSS` in [`src/dashboard/page.py`](../src/dashboard/page.py)) and
changes only how things appear: no figure, chart data, prompt, tool or setting changes, so v1 and v2 remain the
evaluated versions.

| Where | What moves | Why |
|---|---|---|
| Header | Colours drift slowly; a light sweeps across once; a pulsing dot beside "Latest month" | Shows at once that the data is current |
| Key-number cards | Each value counts up from zero and stops on the exact figure; the arrow appears after it; the small chart draws itself; the cards rise in one after another | Draws the eye to the four numbers first, in reading order |
| Findings, panels, charts, tables | Fade in and rise slightly, one after another | The page builds in the order it is read |
| Tabs | An icon for each tab; the chosen tab is tinted and underlined; the content fades in | Each tab is recognisable at a glance |
| Ask a question | Questions and answers appear as bubbles; while the model works, the waiting line shimmers with moving dots | Shows the app is working, so a wait of a few seconds does not look like a freeze |
| Filter panel and buttons | Numbered steps in solid circles; buttons lift on hover and show a download icon | The filters read as steps 1-2-3-4 |

**Rules.** Apart from a few slow background effects (the header's colour drift, the live dot, the pulse on the
header chart's latest point and the waiting line), every motion plays once and has finished
about 2.5 seconds after the page opens. The exact figure is always in the page: the counting copy is hidden from screen readers, and copying
a card gives the figure itself. On a computer set to reduce motion, every animation stops at its last frame at
once, so the finished page appears with the exact figures. The Watch list's bars are drawn by Streamlit's own table
and are not animated. Checked on the live app (Streamlit 1.67) on 15 December 2026.
