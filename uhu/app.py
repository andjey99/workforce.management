import streamlit as st
import pandas as pd
import numpy as np
import pulp
import plotly.express as px
import plotly.graph_objects as go
import io

# Setup Page Configuration
st.set_page_config(
    page_title="Workforce Scheduling DSS",
    page_icon="📅",
    layout="wide",
    initial_sidebar_state="expanded"
)

# --- 1. Data Generation (Initial Defaults) ---
@st.cache_data
def generate_default_data():
    """Generates default employee and leave data for the editor."""
    employees = [
        "Alice Meyer", "Ben Müller", "Clara Schmidt", "David Bauer",
        "Elena Fischer", "Felix Wagner", "Grace Schulz", "Hans Weber",
        "Ida Richter", "Jonas Koch"
    ]
    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    shifts = ["Morning", "Evening", "Night"]
    
    # Base Employee Data
    data = {
        "Employee": employees,
        "Wage_per_Hour": [20.0, 22.5, 18.0, 25.0, 21.0, 19.5, 30.0, 15.0, 17.5, 24.0],
        "Max_Hours_Week": [40, 40, 32, 48, 40, 40, 32, 48, 40, 40]
    }
    df_emp_default = pd.DataFrame(data)
    
    # Approved Leave Data (0 = Available, 1 = On Leave)
    # Defaulting to no leave for clean start, user can edit
    leave_data = np.zeros((10, 7), dtype=int)
    df_leave_default = pd.DataFrame(leave_data, columns=days, index=employees)
    
    return df_emp_default, df_leave_default, days, shifts

df_emp_default, df_leave_default, days, shifts = generate_default_data()
# shift_hours was previously a fixed 8h constant.
# It has been replaced by per-shift effective hours computed from store opening times.
# Kept as a reference default only; not used in solver calculations.
# shift_hours = 8

# --- Parameter Sidebar ---
st.sidebar.title("⚙️ Optimization Parameters")
st.sidebar.markdown("Adjust priorities and demands the solver should meet.")

st.sidebar.markdown("### 1. Strategic Weights")
weight_cost = st.sidebar.slider("Weight: Total Wage Cost (%)", 0, 100, 50, step=10)
weight_fairness = 100 - weight_cost
st.sidebar.metric("Weight: Fairness Penalty (%)", f"{weight_fairness}%")

st.sidebar.markdown("### 2. Store Operating Hours")
st.sidebar.caption("Set when your store is open. Only overlapping shifts will be scheduled.")

store_open = st.sidebar.slider("Store Opens (hour)", min_value=0, max_value=23, value=0, format="%d:00")
store_close = st.sidebar.slider("Store Closes (hour)", min_value=1, max_value=24, value=24, format="%d:00")

if store_open >= store_close:
    st.sidebar.error("⚠️ Store Close time must be after Open time.")

# --- Compute Shift Activity Based on Store Hours ---
# Each shift occupies a fixed window across the 24-hour clock.
# We calculate the overlap (intersection) of each shift with the store's open window.
# Overlap hours = min(shift_end, store_close) - max(shift_start, store_open)
SHIFT_WINDOWS = {
    "Morning": (8, 16),   # 08:00 – 16:00
    "Evening": (16, 24),  # 16:00 – 24:00
    "Night":   (0, 8),    # 00:00 – 08:00
}

shift_eff_hours = {}   # Actual payable hours within open window
shift_active = {}      # Whether the shift has ANY overlap with store hours

for s, (s_start, s_end) in SHIFT_WINDOWS.items():
    overlap = max(0, min(s_end, store_close) - max(s_start, store_open))
    shift_eff_hours[s] = overlap
    shift_active[s] = overlap > 0

st.sidebar.markdown("**Active Shifts & Effective Hours:**")
for s, active in shift_active.items():
    icon = "✅" if active else "🚫"
    hrs = shift_eff_hours[s]
    s_start, s_end = SHIFT_WINDOWS[s]
    # Clip display times to store hours
    disp_start = max(s_start, store_open)
    disp_end   = min(s_end, store_close)
    if active:
        st.sidebar.caption(f"{icon} **{s}**: {disp_start:02d}:00 – {disp_end:02d}:00 ({hrs}h paid)")
    else:
        st.sidebar.caption(f"{icon} **{s}**: Store closed — not scheduled")

st.sidebar.markdown("### 3. Daily Shift Demand")
st.sidebar.caption("Minimum staff required per **active** shift.")

demand_morning = st.sidebar.number_input(
    "Morning", min_value=0, max_value=10,
    value=2 if shift_active["Morning"] else 0,
    disabled=not shift_active["Morning"]
)
demand_evening = st.sidebar.number_input(
    "Evening", min_value=0, max_value=10,
    value=2 if shift_active["Evening"] else 0,
    disabled=not shift_active["Evening"]
)
demand_night = st.sidebar.number_input(
    "Night", min_value=0, max_value=10,
    # BUG #4 FIX: Force value to 0 when the shift is inactive so the solver
    # never receives a stale non-zero demand for a closed shift window.
    value=0 if not shift_active["Night"] else 1,
    disabled=not shift_active["Night"]
)

demand = {
    "Morning": demand_morning if shift_active["Morning"] else 0,
    "Evening": demand_evening if shift_active["Evening"] else 0,
    "Night":   demand_night   if shift_active["Night"]   else 0,
}

# --- 2. Interactive Data UI ---
st.title("🎯 Multi-Objective Workforce DSS")
st.markdown("Optimize staff shifts by dynamically balancing **Wage Cost** versus **Employee Fairness** constraints using Integer Linear Programming.")

with st.expander("ℹ️ How to use this tool", expanded=False):
    st.markdown("""
    This tool automatically generates an **optimal weekly shift schedule** for your team using mathematical optimization (Integer Linear Programming). Here's how each part works:

    ---

    #### 📋 Step 1 — Set Up Your Team (Employee Table)
    - Edit the **Employee Master Data** table on the left: change names, hourly wages, and weekly max hours directly by clicking on a cell.
    - You can **add new employees** with the `+` button at the bottom of the table, or **delete rows** by selecting them.

    #### 🗓️ Step 2 — Manage Approved Leave (Leave Calendar)
    - In the **Approved Leaves** table on the right, **check the box** for any day an employee is on approved leave.
    - The solver will automatically ensure no one is scheduled on their leave day.

    #### ⚙️ Step 3 — Configure the Sidebar
    | Setting | What it does |
    |---|---|
    | **Weight: Cost** | Higher = solver focuses more on minimizing wage spend |
    | **Weight: Fairness** | Higher = solver distributes shifts more evenly (fewer night/weekend penalties) |
    | **Morning / Evening / Night demand** | Minimum number of staff required for each shift, every day |

    > 💡 **Tip:** If you set demand too high and the solver says "Infeasible", try reducing demand or increasing max hours.

    #### 📊 Step 4 — Read the Results
    - **KPIs** at the top show the solver status, total wage cost, and fairness penalty score.
    - **Timetable** shows the generated schedule. Use the toggle to switch between **Shift Name** (Morning/Evening/Night) and **Working Hours** (08:00–16:00 etc.).
    - **Charts** show the objective tradeoffs and shift distribution per employee.

    #### 💾 Step 5 — Export
    - Click **Download Schedule as Excel** to get the full timetable, employee data, and leave calendar as a `.xlsx` file.
    """)


st.markdown("### 👥 Manage Employee Data & Leaves")
st.markdown("Edit the tables below to adjust **Names, Wages, Max Hours**, and **Approved Leaves** (Check the box to assign a leave day). The Solver will automatically adapt to your changes.")

col_data1, col_data2 = st.columns([1, 1.2])

with col_data1:
    st.caption("Employee Master Data")
    df_emp = st.data_editor(
        df_emp_default, 
        num_rows="dynamic", 
        width='stretch',
        key="emp_data_editor"
    )

with col_data2:
    st.caption("Approved Leaves (Checked = On Leave)")
    # Convert 0/1 to boolean for nicer checkbox UI
    df_leave_bool = df_leave_default.copy()

    # FIX #5 & #6: Filter out empty rows from employee editor before using them
    df_emp_clean = df_emp.dropna(subset=["Employee"]).reset_index(drop=True)
    df_emp_clean = df_emp_clean[df_emp_clean["Employee"].astype(str).str.strip() != ""]

    if not df_emp_clean.empty:
        current_names = df_emp_clean["Employee"].tolist()
        default_names = df_leave_bool.index.tolist()

        # Remap the leave table rows to match the current employee list
        new_leave = pd.DataFrame(False, columns=days, index=current_names)
        for i, name in enumerate(current_names):
            if i < len(default_names):
                # Cast to bool explicitly to avoid pandas FutureWarning
                new_leave.loc[name] = df_leave_bool.iloc[i].values.astype(bool)
        df_leave_bool = new_leave

    df_leave_bool = df_leave_bool.astype(bool)

    df_leave_edited = st.data_editor(
        df_leave_bool,
        width='stretch',
        key="leave_data_editor"
    )
    # Convert back to 0/1 for the math solver
    # FIX #2: Index is now always aligned with current employee names
    df_leave = df_leave_edited.astype(int)

# --- 3. Mathematical Optimization Logic ---
# FIX #1: Removed @st.cache_data — the solver must rerun every time the user
# edits the data tables, otherwise stale cached results would be shown.
def solve_schedule(weight_cost_val, weight_fair_val, demand_dict, _df_emp, _df_leave, days_list, shifts_list, _shift_active, _shift_eff_hours):
    """Formulates and solves the ILP problem using PuLP."""
    
    prob = pulp.LpProblem("Weekly_Workforce_Scheduling", pulp.LpMinimize)
    
    E = _df_emp["Employee"].tolist()
    # BUG #5 FIX: PuLP constraint names cannot contain spaces.
    # Sanitize employee names so "Alice Meyer" becomes "Alice_Meyer" in labels.
    E_label = {e: e.replace(" ", "_").replace("-", "_") for e in E}
    D = days_list
    S = shifts_list
    
    # Decision Variables
    # x[e, d, s] = 1 if employee 'e' works on day 'd' in shift 's'
    x = pulp.LpVariable.dicts("x", (E, D, S), cat="Binary")
    
    # Auxiliary variables for Fairness Obj
    cw = pulp.LpVariable.dicts("cons_weekend", E, cat="Binary")
    max_night = pulp.LpVariable("max_night", lowBound=0, cat="Continuous")
    min_night = pulp.LpVariable("min_night", lowBound=0, cat="Continuous")
    
    # --- HARD CONSTRAINTS ---

    # A0. Store Hours — Block inactive shifts entirely.
    # If a shift has 0 effective hours (store is closed during that window),
    # no employee can ever be assigned to it.
    for e in E:
        for d in D:
            for s in S:
                if not _shift_active[s]:
                    prob += x[e][d][s] == 0, f"Inactive_{e}_{d}_{s}"
    
    # A. Demand Coverage (only enforce for active shifts)
    for d in D:
        for s in S:
            if _shift_active[s] and demand_dict[s] > 0:
                prob += pulp.lpSum(x[e][d][s] for e in E) >= demand_dict[s], f"Demand_{d}_{s}"
            
    for e in E:
        max_h = _df_emp.loc[_df_emp["Employee"] == e, "Max_Hours_Week"].values[0]
        el = E_label[e]  # Sanitized label for constraint names
        
        # B. Contract Limits
        prob += pulp.lpSum(
            x[e][d][s] * _shift_eff_hours[s] for d in D for s in S
        ) <= max_h, f"MaxHrs_{el}"
        
        for d_idx, d in enumerate(D):
            # C. Max 1 Shift per Day
            prob += pulp.lpSum(x[e][d][s] for s in S) <= 1, f"Max1Shift_{el}_{d}"
            
            # D. Leave Compliance
            is_on_leave = _df_leave.loc[e, d] == 1
            if is_on_leave:
                for s in S:
                    prob += x[e][d][s] == 0, f"Leave_{el}_{d}_{s}"
                    
            # E. Legal Rest (11-hours minimum)
            if d_idx < len(D) - 1:
                next_d = D[d_idx + 1]
                prob += x[e][d]["Evening"] + x[e][next_d]["Morning"] <= 1, f"Rest_EM_{el}_{d}"
                prob += x[e][d]["Night"] + x[e][next_d]["Evening"] <= 1, f"Rest_NE_{el}_{d}"
                prob += x[e][d]["Night"] + x[e][next_d]["Morning"] <= 1, f"Rest_NM_{el}_{d}"
                
        # --- FAIRNESS AUXILIARY CONSTRAINTS ---
        sat_worked = pulp.lpSum(x[e]["Sat"][s] for s in S)
        sun_worked = pulp.lpSum(x[e]["Sun"][s] for s in S)
        prob += cw[e] >= sat_worked + sun_worked - 1, f"CW_{el}"
        
        total_nights_e = pulp.lpSum(x[e][d]["Night"] for d in D)
        prob += max_night >= total_nights_e, f"MaxN_{el}"
        prob += min_night <= total_nights_e, f"MinN_{el}"

    # --- OBJECTIVES ---
    
    # Obj 1: Cost — wage × effective hours in each shift
    # Night shifts carry a 20% premium on the base wage.
    cost_components = []
    for e in E:
        w = _df_emp.loc[_df_emp["Employee"] == e, "Wage_per_Hour"].values[0]
        for d in D:
            eff_m = _shift_eff_hours["Morning"]
            eff_e = _shift_eff_hours["Evening"]
            eff_n = _shift_eff_hours["Night"]
            cost_components.append(x[e][d]["Morning"] * w * eff_m)
            cost_components.append(x[e][d]["Evening"] * w * eff_e)
            cost_components.append(x[e][d]["Night"]   * w * eff_n * 1.2)  # 20% night premium
            
    total_cost_expr = pulp.lpSum(cost_components)
    
    # Obj 2: Fairness Penalty (+10 for weekend, +5 for unbalanced nights)
    fairness_penalty_expr = pulp.lpSum(cw[e] * 10 for e in E) + (max_night - min_night) * 5
    
    # Global Objective Z
    prob += (weight_cost_val * total_cost_expr) + (weight_fair_val * fairness_penalty_expr), "Total_Objective"
    
    # Solve the Model
    solver = pulp.PULP_CBC_CMD(msg=False, timeLimit=60)
    prob.solve(solver)
    
    status = pulp.LpStatus[prob.status]
    
    if status == "Optimal":
        # Extract Results
        # FIX #4: pulp.value() returns floats (e.g. 0.9999999 or 1.0000001)
        # due to floating-point solver tolerances. Using >= 0.5 is the
        # standard robust way to read binary variable values.
        results = []
        for e in E:
            for d in D:
                for s in S:
                    if (pulp.value(x[e][d][s]) or 0) >= 0.5:
                        results.append({"Employee": e, "Day": d, "Shift": s})
                        
        df_schedule = pd.DataFrame(results)
        final_cost = pulp.value(total_cost_expr)

        # BUG FIX: Recompute fairness directly from solved x values.
        # When w2=0, the solver sets auxiliary vars (cw, max_night, min_night) to 0
        # because they're unconstrained from above — making fairness appear = 0.
        # We instead derive the true penalty from the actual schedule assignments.
        actual_cw_penalty = 0
        for e in E:
            sat = any((pulp.value(x[e]["Sat"][s]) or 0) >= 0.5 for s in S)
            sun = any((pulp.value(x[e]["Sun"][s]) or 0) >= 0.5 for s in S)
            if sat and sun:
                actual_cw_penalty += 10

        night_counts = {
            e: sum((pulp.value(x[e][d]["Night"]) or 0) >= 0.5 for d in D)
            for e in E
        }
        max_n = max(night_counts.values()) if night_counts else 0
        min_n = min(night_counts.values()) if night_counts else 0
        final_fairness = actual_cw_penalty + (max_n - min_n) * 5
        
        return status, df_schedule, final_cost, final_fairness
    else:
        return status, None, None, None

# --- 4. Streamlit UI Build (Results) ---

st.divider()

# FIX #5 (cont): Use cleaned employee data (no empty rows) for the solver
if df_emp_clean.empty:
    st.warning("⚠️ No valid employees found. Please add at least one employee with a name.")
    st.stop()

# Execute Solver
with st.spinner("Optimizing Schedule with PuLP Solver..."):
    status, df_res, total_cost, fairness_score = solve_schedule(
        weight_cost, weight_fairness, demand, df_emp_clean, df_leave,
        days, shifts, shift_active, shift_eff_hours
    )

if status != "Optimal":
    st.error(f"⚠️ **Solver Status: {status}** - Could not find a feasible schedule. Try reducing the Demand Requirements or checking constraints.")
else:
    # --- Top Section (KPIs) ---
    st.markdown("### 📊 Performance Indicators")
    col1, col2, col3 = st.columns(3)
    
    col1.metric("Solver Status", f"✅ {status}")
    col2.metric("Total Wage Cost", f"${total_cost:,.2f}")
    col3.metric("Fairness Penalty Score", f"{fairness_score:,.1f} pts")
    
    st.divider()
    
    # --- Middle Section (The Timetable) ---
    # Build dynamic SHIFT_TIME_MAP using actual store-adjusted hours
    def make_shift_label(s):
        s_start, s_end = SHIFT_WINDOWS[s]
        disp_start = max(s_start, store_open)
        disp_end   = min(s_end, store_close)
        if shift_active[s]:
            return f"{disp_start:02d}:00 – {disp_end:02d}:00"
        return s  # fallback (shouldn't appear since inactive shifts are blocked)

    SHIFT_TIME_MAP = {
        "Morning": make_shift_label("Morning"),
        "Evening": make_shift_label("Evening"),
        "Night":   make_shift_label("Night"),
        "Off":     "Off",
        "Leave":   "Leave",
    }

    timetable_col, toggle_col = st.columns([3, 1])
    with timetable_col:
        st.markdown("### 🗓️ Generated Shift Timetable")
    with toggle_col:
        view_mode = st.radio(
            "Display as:",
            options=["Shift Name", "Working Hours"],
            horizontal=True,
            label_visibility="collapsed"
        )
    
    # Pivot DataFrame for Clean Display
    # FIX #6: Use df_emp_clean (filtered) as the authoritative employee list
    timetable = df_res.pivot(index="Employee", columns="Day", values="Shift").reindex(columns=days, index=df_emp_clean["Employee"])
    timetable.fillna("Off", inplace=True)
    
    # Overlay Leave Data
    for e in timetable.index:
        for d in days:
            if timetable.loc[e, d] == "Off" and df_leave.loc[e, d] == 1:
                timetable.loc[e, d] = "Leave"

    # Build the display table: either shift names or time ranges
    if view_mode == "Working Hours":
        display_table = timetable.map(lambda v: SHIFT_TIME_MAP.get(v, v))
    else:
        display_table = timetable
                
    # Style the display table (always based on the original shift labels for color)
    def color_shifts(val):
        # Map time strings back to color keys
        TIME_TO_SHIFT = {v: k for k, v in SHIFT_TIME_MAP.items()}
        shift_key = TIME_TO_SHIFT.get(val, val)
        colors = {
            "Morning": "background-color: #d1ecf1; color: #0c5460; font-weight: bold;",
            "Evening": "background-color: #fff3cd; color: #856404; font-weight: bold;",
            "Night":   "background-color: #c3e6cb; color: #155724; font-weight: bold;",
            "Leave":   "background-color: #f8d7da; color: #721c24; font-style: italic;",
            "Off":     "color: #adb5bd;"
        }
        return colors.get(shift_key, "")

    # Handle pandas version compat for `.map` vs `.applymap`
    if hasattr(display_table.style, "map"):
        styled_table = display_table.style.map(color_shifts)
    else:
        styled_table = display_table.style.applymap(color_shifts)
        
    st.dataframe(styled_table, width='stretch', height=400)
    
    st.divider()

    # --- Visual Analytics ---
    st.markdown("### 📈 Visual Analytics")
    
    col_chart1, col_chart2 = st.columns([1, 1])
    
    with col_chart1:
        # Use raw values for display so both slices always appear
        # (weighted contribs collapse to 0 when a weight = 0%)
        # Normalize to same scale: cost in €, fairness in pts → show as % of their sum
        cost_display = float(total_cost)
        fair_display = float(fairness_score) if fairness_score and fairness_score > 0 else 0.01

        fig_obj = go.Figure(data=[go.Pie(
            labels=[f'Wage Cost (C)  [w₁={weight_cost}%]',
                    f'Fairness Penalty (F)  [w₂={weight_fairness}%]'],
            values=[cost_display, fair_display],
            hole=0.45,
            marker_colors=['#4f8ef7', '#dc3545'],
            textinfo='label+percent',
            hovertemplate='<b>%{label}</b><br>Raw value: %{value:,.1f}<br>Share: %{percent}<extra></extra>'
        )])
        fig_obj.update_layout(
            title=f"Cost vs Fairness  (C={total_cost:,.0f} € | F={fairness_score:.1f} pts)",
            template="plotly_dark",
            showlegend=False,
            margin=dict(t=60, b=20, l=20, r=20)
        )
        st.plotly_chart(fig_obj, width='stretch')
        
    with col_chart2:
        # Shift Count Bar Chart
        if not df_res.empty:
            shift_counts = df_res.groupby(['Employee', 'Shift']).size().reset_index(name='Count')
            fig_dist = px.bar(
                shift_counts, 
                x="Employee", 
                y="Count", 
                color="Shift", 
                title="Shift Distribution per Employee",
                color_discrete_map={"Morning":"#17a2b8", "Evening":"#ffc107", "Night":"#28a745"},
                template="plotly_white"
            )
            st.plotly_chart(fig_dist, width='stretch')

    st.divider()
    
    # --- Export Functionality ---
    st.markdown("### 💾 Export Data")
    
    # Create an in-memory stream for the Excel file
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        timetable.to_excel(writer, sheet_name='Generated_Schedule')
        df_emp.to_excel(writer, sheet_name='Employee_Data', index=False)
        df_leave.to_excel(writer, sheet_name='Leave_Data')
    
    st.download_button(
        label="📥 Download Schedule as Excel (.xlsx)",
        data=output.getvalue(),
        file_name="Workforce_Schedule.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary"
    )
