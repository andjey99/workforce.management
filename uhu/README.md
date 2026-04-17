# Workforce Scheduling DSS

A Multi-Objective Workforce Decision Support System (DSS) for optimizing staff shift schedules. The application uses mathematical modeling (Integer Linear Programming) to dynamically create shift schedules, balancing total wage costs against employee fairness.

## Requirements
- Python 3.8 or newer

## Installation

### Windows
1. Open a terminal (e.g., PowerShell or Command Prompt) in the project directory (`Aufgabe-master`).
2. Create a virtual environment (recommended):
   ```powershell
   python -m venv venv
   ```
3. Activate the virtual environment:
   - **PowerShell:** `.\venv\Scripts\Activate.ps1`
   - **Command Prompt (cmd):** `.\venv\Scripts\activate.bat`
4. Install the required packages:
   ```powershell
   pip install streamlit pandas pulp plotly xlsxwriter
   ```

### Linux / macOS
You can simply run the provided shell script, which handles the installation and starts the app:
```bash
bash run_app.sh
```

Alternatively, install manually:
1. Open the directory and create a virtual environment: `python3 -m venv venv`
2. Activate it: `source venv/bin/activate`
3. Install the packages: `pip install streamlit pandas pulp plotly xlsxwriter`

## Usage

Make sure your virtual environment is activated. Start the application by running the following command in the terminal:

```bash
streamlit run app.py
```
Your default web browser should open automatically and display the application (usually at `http://localhost:8501`).

### Step-by-Step Guide (User Interface)

1. **Manage Employee Data:** In the "Employee Master Data" table, you can edit names, hourly wages, and maximum weekly working hours. You can also add new employees by clicking the `+` button.
2. **Add Approved Leaves:** In the table on the right, you can check boxes to indicate approved leave days for each employee. The algorithm will ensure these employees aren't scheduled on their days off.
3. **Configure Settings (Sidebar):**
   - **Strategic Weights:** Adjust the slider to determine whether the optimizer should prioritize minimum wage costs or maximum fairness in shift distribution.
   - **Store Hours & Shift Demand:** Set the store's opening and closing hours. Enter the minimum number of employees required for the morning, evening, and night shifts.
4. **Evaluate the Schedule:** The optimizer instantly calculates the newly tailored schedule. KPIs such as the Total Wage Cost and Fairness Penalty Score are displayed at the top, along with a complete view of the generated shift timetable.
5. **Export to Excel:** At the bottom, click the "Download Schedule as Excel (.xlsx)" button to download all data tables, parameters, and the generated schedule in an Excel file.
