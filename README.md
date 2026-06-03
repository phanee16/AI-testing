# 🎭 Playwright AI Test Generator

Automatically generates Playwright test cases for your web pages using Claude Opus AI — including forms, modals, AND data tables.

---

## 📁 Files in This Project

```
playwright-test-gen/
├── test_generator.py   ← Main script (run this)
├── system_prompt.txt   ← Instructions given to Claude
├── mcp_config.json     ← Playwright MCP configuration
├── requirements.txt    ← Python dependencies
└── generated_tests/    ← Your test files appear here (auto-created)
```

---

## ⚙️ Setup (Do This Once)

### 1. Install Python dependencies
```bash
pip install -r requirements.txt
```

### 2. Install Playwright browsers
```bash
playwright install chromium
```

### 3. Set your Anthropic API key
```bash
# On Mac/Linux:
export ANTHROPIC_API_KEY=your_api_key_here

# On Windows:
set ANTHROPIC_API_KEY=your_api_key_here
```

---

## 🚀 How to Use

### Generate tests for a single page:
```bash
python test_generator.py --url https://yourapp.com/dashboard
```

### Specify a custom output folder:
```bash
python test_generator.py --url https://yourapp.com/users --output my_tests/
```

### Pass API key directly:
```bash
python test_generator.py --url https://yourapp.com/page --api-key sk-ant-xxxx
```

---

## ▶️ Run the Generated Tests

```bash
pytest generated_tests/ -v
```

---

## 🔧 Supported Table Types

| Table Type       | Auto-Detected | Wait Strategy                  |
|------------------|---------------|--------------------------------|
| Standard HTML    | ✅            | `table tbody tr`               |
| AG Grid          | ✅            | `.ag-row`                      |
| ARIA Grid        | ✅            | `[role='row']`                 |
| jQuery DataTables | ✅           | `.dataTables_wrapper tbody tr` |
| PrimeNG          | ✅            | `.p-datatable-tbody tr`        |
| Kendo Grid       | ✅            | `.k-grid-table tr`             |

---

## 💡 Tips

- Make sure your app is **running and accessible** at the URL before running the script
- For pages behind login, add authentication steps to `capture_dom_snapshot()` in `test_generator.py`
- To customize what tests get generated, edit `system_prompt.txt`
