# ASM Global Item Report — Fetch Script Guide

This guide walks you through running `fetch_ir.py`, a script that downloads the ASM global COUNTER Item Report (IR) directly to your computer as a CSV file.

---

## What the script does

The web tool times out when trying to pull the global item report because the file is too large for it to handle. This script solves that by downloading the report in chunks and writing it directly to a CSV file on your computer — no size limits, no timeouts.

---

## One-time setup

### Step 1 — Check that Python is installed

1. Open **Terminal** (Mac: press `⌘ + Space`, type `Terminal`, press Enter)
2. Type the following and press Enter:
   ```
   python3 --version
   ```
3. You should see something like `Python 3.11.4`. Any version **3.8 or higher** works.

If you see `command not found`, download Python from [python.org/downloads](https://www.python.org/downloads/) and install it, then repeat this step.

---

### Step 2 — Install the required packages

In Terminal, run this command (copy and paste it exactly):

```
pip3 install requests ijson
```

You will see some text scroll by as the packages install. Wait for it to finish. You only need to do this once.

---

### Step 3 — Locate the script

The script file is named `fetch_ir.py`. Save it somewhere easy to find, such as your Desktop or a folder called `ASM Reports`.

---

## Running the script

### Step 4 — Navigate to the script's folder in Terminal

In Terminal, type `cd ` (with a space after it), then drag the folder containing `fetch_ir.py` from Finder into the Terminal window. The folder path will appear automatically. Press Enter.

For example:
```
cd /Users/yourname/Desktop/ASM\ Reports
```

---

### Step 5 — Run the script

Copy the command below, fill in your details, and paste it into Terminal:

```
python3 fetch_ir.py \
  --requestor-id YOUR_EMAIL \
  --begin-date YYYY-MM-DD \
  --end-date YYYY-MM-DD
```

**Example** — to pull the global IR for all of 2024:

```
python3 fetch_ir.py \
  --requestor-id jane.smith@example.org \
  --begin-date 2024-01-01 \
  --end-date 2024-12-31
```

Press Enter. The script will show its progress:

```
Fetching: https://journals.asm.org/r51/reports/ir?...
  Downloaded 47.3 MB ...
  Download complete: 112.6 MB
Parsing and writing CSV ...
  25,000 rows written ...
  Done: 58,412 rows written.

Saved → asm_51_ir_20250417.csv  (58,412 rows)
```

When it finishes, the CSV file will appear **in the same folder as the script**.

---

## Options

You can add any of the following to the command to change what gets pulled:

| Option | What it does | Example |
|---|---|---|
| `--requestor-id` | Your email address **(required)** | `--requestor-id jane@example.org` |
| `--begin-date` | Start of the date range **(required)** | `--begin-date 2024-01-01` |
| `--end-date` | End of the date range **(required)** | `--end-date 2024-12-31` |
| `--customer-id` | Pull for one institution only (default is the global all-customer report) | `--customer-id 1234567890123456` |
| `--report-type` | Which COUNTER report to pull (default: `ir`) | `--report-type tr_j1` |
| `--version` | COUNTER version, `5` or `5.1` (default: `5.1`) | `--version 5` |
| `--output` | Name the output file yourself (default: auto-named) | `--output my_report.csv` |
| `--timeout` | How long to wait for the server in seconds (default: 600) | `--timeout 900` |
| `--keep-json` | Also save the raw JSON file alongside the CSV | `--keep-json` |

**Example with multiple options:**

```
python3 fetch_ir.py \
  --requestor-id jane.smith@example.org \
  --begin-date 2025-01-01 \
  --end-date 2025-06-30 \
  --report-type tr_j1 \
  --version 5 \
  --output asm_trj1_h1_2025.csv
```

---

## Output file

The CSV will have the same column layout as the web tool:

- **Institution Name / ID**
- **Item** (article title)
- **Publisher, Platform, DOI, Proprietary ID, URI**
- **Metric Type** (e.g. `Total_Item_Requests`)
- **Reporting Period Total**
- **Monthly columns** (e.g. `Jan-25`, `Feb-25`, …)

Open it in Excel or any spreadsheet application.

---

## Troubleshooting

**"command not found: python3"**
Python is not installed. Go to [python.org/downloads](https://www.python.org/downloads/), download the installer, and run it. Then repeat from Step 1.

**"No module named requests" or "No module named ijson"**
The packages were not installed. Run `pip3 install requests ijson` again and wait for it to complete.

**The download starts but then shows an error like `403` or `401`**
Your `--requestor-id` may not be authorized for the global report. Confirm with the ASM contact that your email has access.

**The download stalls or shows a timeout error**
The server took too long to respond. Try adding `--timeout 900` (15 minutes) to give it more time:
```
python3 fetch_ir.py --requestor-id jane@example.org --begin-date ... --end-date ... --timeout 900
```

**The output CSV is empty or has only a header row**
The date range may have returned no data. Double-check your `--begin-date` and `--end-date`, and confirm the report type is correct.

---

## Quick reference card

```
python3 fetch_ir.py \
  --requestor-id  <your email>   (required) \
  --begin-date    <YYYY-MM-DD>   (required) \
  --end-date      <YYYY-MM-DD>   (required) \
  --customer-id   <id>           (optional, default = global report) \
  --report-type   <type>         (optional, default = ir) \
  --version       <5 or 5.1>     (optional, default = 5.1) \
  --output        <filename.csv> (optional, default = auto-named) \
  --timeout       <seconds>      (optional, default = 600)
```
