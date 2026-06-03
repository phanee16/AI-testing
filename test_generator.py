"""
Playwright Test Case Generator
--------------------------------
Uses Playwright MCP to capture DOM snapshots and Claude Opus API
to generate comprehensive Playwright test cases — including data tables.

Usage:
    python test_generator.py --url https://yourapp.com/page --output tests/

Requirements:
    pip install anthropic playwright pytest-playwright
    npx playwright install chromium
"""

import anthropic
import subprocess
import argparse
import json
import time
import os
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright


# ─────────────────────────────────────────────
# CONFIGURATION
# ─────────────────────────────────────────────

CLAUDE_MODEL = "claude-opus-4-6"  # Your model
MAX_TOKENS = 4096
TABLE_WAIT_TIMEOUT = 15000  # ms — how long to wait for table rows to appear

# Selectors to try when detecting data tables on a page
TABLE_SELECTORS = [
    "table tbody tr",           # Standard HTML table
    ".ag-row",                  # AG Grid
    "[role='row']",             # ARIA grid
    ".dataTables_wrapper tr",   # jQuery DataTables
    ".p-datatable-tbody tr",    # PrimeNG
    ".k-grid-table tr",         # Kendo Grid
    "[class*='table'] [class*='row']",  # Generic class-based tables
]


# ─────────────────────────────────────────────
# STEP 1: CAPTURE DOM SNAPSHOT WITH PLAYWRIGHT
# ─────────────────────────────────────────────

def detect_table_type(page) -> str:
    """Detect what kind of data table exists on the page."""
    checks = {
        "ag_grid":      ".ag-root-wrapper",
        "html_table":   "table tbody",
        "aria_grid":    "[role='grid']",
        "datatables":   ".dataTables_wrapper",
        "primeng":      ".p-datatable",
        "kendo":        ".k-grid",
    }
    for table_type, selector in checks.items():
        try:
            if page.locator(selector).count() > 0:
                return table_type
        except Exception:
            pass
    return "unknown"


def wait_for_table_data(page, table_type: str):
    """Wait for the table to fully load its data based on table type."""
    print(f"  ⏳ Detected table type: {table_type} — waiting for data to load...")

    wait_map = {
        "ag_grid":    ".ag-row",
        "html_table": "table tbody tr",
        "aria_grid":  "[role='row']",
        "datatables": ".dataTables_wrapper tbody tr",
        "primeng":    ".p-datatable-tbody tr",
        "kendo":      ".k-grid-table tr",
    }

    selector = wait_map.get(table_type)

    if selector:
        try:
            page.wait_for_selector(selector, state="visible", timeout=TABLE_WAIT_TIMEOUT)
            print(f"  ✅ Table rows detected with selector: {selector}")
        except Exception:
            print(f"  ⚠️  Timed out waiting for {selector} — proceeding with current DOM")
    else:
        # Fallback: try all known selectors
        for sel in TABLE_SELECTORS:
            try:
                page.wait_for_selector(sel, state="visible", timeout=3000)
                print(f"  ✅ Table rows found with fallback selector: {sel}")
                break
            except Exception:
                continue


def capture_dom_snapshot(url: str) -> dict:
    """
    Opens the page in a real browser, waits for tables to load,
    and captures the full DOM + metadata.
    """
    print(f"\n📸 Capturing DOM snapshot for: {url}")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        page = context.new_page()

        # Navigate and wait for network to settle
        print("  🌐 Navigating to page...")
        page.goto(url, wait_until="domcontentloaded")
        page.wait_for_load_state("networkidle", timeout=20000)

        # Scroll to trigger lazy-loaded content
        print("  📜 Scrolling to trigger lazy load...")
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        time.sleep(1.5)
        page.evaluate("window.scrollTo(0, 0)")
        time.sleep(0.5)

        # Detect and wait for table data
        table_type = detect_table_type(page)
        if table_type != "unknown":
            wait_for_table_data(page, table_type)

        # Capture full page info
        snapshot = {
            "url": url,
            "title": page.title(),
            "table_type": table_type,
            "html": page.content(),  # Full HTML of the page
            "accessibility_tree": page.accessibility.snapshot(),  # Accessibility tree
        }

        # Count rows for context
        row_counts = {}
        for sel in TABLE_SELECTORS:
            try:
                count = page.locator(sel).count()
                if count > 0:
                    row_counts[sel] = count
            except Exception:
                pass
        snapshot["row_counts"] = row_counts

        print(f"  ✅ Snapshot captured — Page: '{snapshot['title']}' | Table: {table_type}")
        if row_counts:
            print(f"  📊 Rows detected: {row_counts}")

        browser.close()
        return snapshot


# ─────────────────────────────────────────────
# STEP 2: SEND TO CLAUDE AND GENERATE TESTS
# ─────────────────────────────────────────────

def load_system_prompt() -> str:
    """Load the system prompt from file."""
    prompt_path = Path(__file__).parent / "system_prompt.txt"
    if prompt_path.exists():
        return prompt_path.read_text()
    else:
        raise FileNotFoundError("system_prompt.txt not found! Make sure it's in the same folder.")


def build_user_message(snapshot: dict) -> str:
    """Build the message we send to Claude with all page context."""

    # Trim HTML to avoid token overflow — send first 8000 chars
    html_preview = snapshot["html"][:8000]
    if len(snapshot["html"]) > 8000:
        html_preview += "\n... [HTML truncated for brevity] ..."

    # Summarize accessibility tree
    acc_tree = json.dumps(snapshot.get("accessibility_tree", {}), indent=2)[:4000]

    message = f"""
Please generate Playwright test cases for the following page.

## Page Information
- URL: {snapshot['url']}
- Title: {snapshot['title']}
- Detected Table Type: {snapshot['table_type']}
- Row Counts Found: {json.dumps(snapshot.get('row_counts', {}))}

## Page HTML (truncated)
{html_preview}

## Accessibility Tree (truncated)
{acc_tree}

## Your Task
1. Analyze the page structure above
2. Identify ALL forms, modals, and data tables present
3. Generate complete pytest-playwright test cases covering:
   - All forms and their validation
   - ALL data tables with the full set of table tests from your instructions
   - Any other interactive elements

Remember: For data tables, use the correct wait strategy based on the detected table type: {snapshot['table_type']}
"""
    return message


def generate_tests(snapshot: dict, api_key: str) -> str:
    """Send the DOM snapshot to Claude and get test cases back."""
    print("\n🧠 Sending to Claude Opus for test generation...")

    client = anthropic.Anthropic(api_key=api_key)
    system_prompt = load_system_prompt()
    user_message = build_user_message(snapshot)

    response = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=MAX_TOKENS,
        system=system_prompt,
        messages=[
            {"role": "user", "content": user_message}
        ]
    )

    generated_code = response.content[0].text
    print("  ✅ Test cases generated successfully!")
    return generated_code


# ─────────────────────────────────────────────
# STEP 3: SAVE THE GENERATED TEST FILE
# ─────────────────────────────────────────────

def save_test_file(code: str, url: str, output_dir: str) -> str:
    """Save the generated test code to a .py file."""
    # Create output directory if it doesn't exist
    Path(output_dir).mkdir(parents=True, exist_ok=True)

    # Generate filename from URL
    from urllib.parse import urlparse
    parsed = urlparse(url)
    page_name = parsed.path.strip("/").replace("/", "_") or "home"
    filename = f"test_{page_name}.py"
    filepath = Path(output_dir) / filename

    # Clean up code — remove markdown fences if Claude added them
    clean_code = code.strip()
    if clean_code.startswith("```python"):
        clean_code = clean_code[9:]
    if clean_code.startswith("```"):
        clean_code = clean_code[3:]
    if clean_code.endswith("```"):
        clean_code = clean_code[:-3]
    clean_code = clean_code.strip()

    filepath.write_text(clean_code)
    print(f"\n💾 Test file saved: {filepath}")
    return str(filepath)


# ─────────────────────────────────────────────
# MAIN ENTRY POINT
# ─────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="AI-powered Playwright test case generator")
    parser.add_argument("--url", required=True, help="URL of the page to generate tests for")
    parser.add_argument("--output", default="generated_tests", help="Output directory for test files")
    parser.add_argument("--api-key", help="Anthropic API key (or set ANTHROPIC_API_KEY env var)")
    args = parser.parse_args()

    # Get API key
    api_key = args.api_key or os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("❌ Error: Provide --api-key or set ANTHROPIC_API_KEY environment variable")
        sys.exit(1)

    print("=" * 60)
    print("🎭 Playwright AI Test Generator")
    print("=" * 60)

    # Step 1: Capture DOM
    snapshot = capture_dom_snapshot(args.url)

    # Step 2: Generate tests with Claude
    test_code = generate_tests(snapshot, api_key)

    # Step 3: Save to file
    output_path = save_test_file(test_code, args.url, args.output)

    print("\n" + "=" * 60)
    print("✅ ALL DONE!")
    print(f"   Run your tests with: pytest {output_path} -v")
    print("=" * 60)


if __name__ == "__main__":
    main()
