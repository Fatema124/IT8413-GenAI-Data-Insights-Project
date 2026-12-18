# Chart choices (for the report and the presentation)

Why each view on the dashboard uses the chart type it does. The on-screen title and reading line come
from the same source, `src/dashboard/explain.py`. On screen, each chart shows only its type, in a small
label beside its title (Line chart, Bar chart, Heat map); the reasons below are for the report and the
presentation, so the page stays short (tutor feedback, 6 December 2026).

| View | Question it answers | Chart type | Why this chart |
|---|---|---|---|
| Charts tab (1st) | How have prices changed over time? | Line chart · change over time | A line is the clearest way to show how a value moves month by month and to compare a few categories on one scale. Brief F3: change over time. |
| Charts tab (2nd) | How do the categories compare? | Bar chart · comparison between categories | Bars of the same width are compared by length, which people read more accurately than angles or colours. Brief F3: comparison between categories. |
| Spending tab (1st) | What do households spend their money on? | Bar chart · composition | With 12 groups, a sorted bar chart shows the shares far more clearly than a pie chart. Brief F3: composition. |
| Spending tab (2nd) | What pushed overall prices up or down? | Bar chart · contribution to inflation | A category matters by how much it changed AND how much households spend on it. This chart combines the two, so it explains the headline figure. |
| Charts tab (3rd) | Which months saw the biggest changes? (with *Price level* chosen: How high were prices, month by month?) | Heat map · distribution across categories and months | A heat map shows many months and categories at once, so patterns such as a seasonal rise or one unusual month stand out. Red = above the reference (no change, or April 2019 = 100), blue = below, grey = about the same; the line under the title changes with the measure. Brief F3: distribution. |
| Overview tab (below the categories table) | How did whole years compare? | Table · annual averages | Replies often compare this year with earlier ones; the average of all 12 months smooths out single months, and a year is shown only when all 12 months are published. A table gives the exact figures to quote. Proposal: comparisons between periods, including annual averages. |

Other views, all in the Overview tab except the last: four key-number cards (each with a plain-language sentence and the name of the measure),
an "In plain words" summary generated from the data, a table of every selected category with a CSV
download, and the monitoring-priorities table with a plain reason for each spending group.

## Key-number cards (17 December 2026)

The tutor asked for standard chart types that everyone can read on all four key-number cards. The cards used
sparklines: tiny charts with no values, no dates and a shaded area down to an arbitrary floor; three of them
ignored the start of the selected period (brief F2), and card 4 plotted the price level under a % change.
Each card now has an ordinary small chart of its own measure over the selected period:

| Card | Chart | What it plots | Reference line | Under the chart |
|---|---|---|---|---|
| Price level | Line | The index, month by month | Dashed, at 100 (April 2019), labelled | First and last month with their values |
| Monthly change | Columns | Month-on-month %, the last 12 months of the period (the whole period if shorter), so the columns stay readable | Solid, at 0%; red columns above (rose), blue below (fell), all the same strength | First month; last month with its value |
| Yearly change | Line | Year-on-year %, month by month | Dashed, at 0%, labelled | First and last month with their values |
| Change over your period | Line | % change since the first month with a value: (index ÷ index in that month − 1) × 100. It starts at 0% and ends exactly on the card's number | Dashed, at 0%, labelled | First month at 0%; last month with the card's number |

For all four: no shaded area (it suggested a baseline that is not there); fixed proportions (a chart never
stretches or squashes with the card's width); each starts at its first month with a value (Bahraini and
non-Bahraini series start in May 2019), and a missing month inside the period stays a gap; hovering a point or
column shows its month and value; a caption gives the period and the reference line. The line above the cards
reads, for example, "Overall prices · All households · Sep 2023 – Aug 2026" (on screen only: the name the model's
tools use is unchanged). The cards are summary figures (brief F3), not one of the three F3 charts, and only how
they look changed: no figure, prompt, tool or setting changed, so v1 and v2 remain the evaluated versions.
Code: `card_series` in [`src/dashboard/chart_data.py`](../src/dashboard/chart_data.py) (tested: card 4 ends on
its number for every period), `spark_line` and `spark_bars` in [`src/dashboard/visuals.py`](../src/dashboard/visuals.py).

## Layout and readability (16 December 2026)

The chart types stay as above: each is the standard type for its job, and the brief's three kinds (change over
time, comparison between categories, composition or distribution) each have their own. What changed is how
readable they are on a laptop or a projector, checked on the live app before the change:

| Where | Before | Now | Why |
|---|---|---|---|
| Charts and Spending tabs | Two charts side by side | Every chart full width, one under the other | Side by side, the long category names left the bars little room: the largest value on the contributions chart (+1.54) and its axis title were cut off, and the chart buttons read "Yearly chan…" |
| Line chart | A dot on every month | Dots only for a year or less; the end labels and the tooltip still give each value | Over three years, 36 dots on each line hid the trend |
| Bar chart, *Price level* | Bars from 0, all about 100 long | Bars from the 100 line (April 2019 = 100): right is above that level, left below | The same reading as the other measures, where bars start at no change (0) |
| Heat map, up to 3 years | Every month, turned on its side | Every third month (Jan, Apr, Jul, Oct), level; on a narrow screen, every other one of these, so labels never overlap | Reads at a glance; hover still gives each month |
| Contributions chart | Faded bars not explained | The line above the chart says that faded bars are groups you did not select | One less thing to explain |

Only how the charts look changed: no figure, chart data, prompt, tool or setting changed, so v1 and v2 remain
the evaluated versions.

## Motion and finish (15 December 2026)

The page uses short, purposeful motion so that a first-time user sees where to look, in the order the page is
read. All of it is in the page's style sheet (`CSS` in [`src/dashboard/page.py`](../src/dashboard/page.py)) and
changes only how things appear: no figure, chart data, prompt, tool or setting changes, so v1 and v2 remain the
evaluated versions.

| Where | What moves | Why |
|---|---|---|
| Header | Colours drift slowly; a light sweeps across once; a pulsing dot beside "Latest month" | Shows at once that the data is current |
| Key-number cards | Each value counts up from zero and stops on the exact figure; the arrow appears after it; each card's line draws from its first month to its last (a hollow dot at the start, a filled dot at the end that pulses twice), or its columns grow one after another; the first and last values appear under the chart; the cards rise in one after another | Draws the eye to the four numbers first, in reading order |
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
