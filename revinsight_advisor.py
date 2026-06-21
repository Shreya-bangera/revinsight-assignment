"""
RevInsight Store Staffing Advisor
----------------------------------
Reads a monthly sales-by-salesperson CSV, detects seasonal patterns,
projects the next 6 months of gross margin, and recommends whether to
replace a resigned staff member.

Usage:
    python revinsight_advisor.py <path_to_csv>

Example:
    python revinsight_advisor.py data/RevI-Test.csv

Expected CSV columns:
    Month, Sales, sale sp1, sale sp2, ..., sale spN
    - Month:  integer month number (1-based, sequential)
    - Sales:  total store sales that month
    - sale spX: individual salesperson sales (0 if not active that month)

Financial parameters (edit if needed):
    SALARY_PER_HEAD  = 3   (fixed monthly salary per salesperson)
    COMMISSION_RATE  = 0.05 (5% of sales paid as commission)
    GROSS_MARGIN_PCT = 0.50 (50% gross margin on sales before deductions)
"""

import sys
import pandas as pd
import numpy as np


# ---------- Financial constants ----------
SALARY_PER_HEAD  = 3
COMMISSION_RATE  = 0.05
GROSS_MARGIN_PCT = 0.50
NET_MARGIN_RATE  = GROSS_MARGIN_PCT - COMMISSION_RATE   # 0.45 per unit sales
BREAKEVEN_SALES  = SALARY_PER_HEAD / NET_MARGIN_RATE    # ~6.67


def gross_margin(sales: float, n_staff: int) -> float:
    return NET_MARGIN_RATE * sales - SALARY_PER_HEAD * n_staff


# ---------- Helpers ----------

def load_data(path: str) -> tuple[pd.DataFrame, list[str]]:
    df = pd.read_csv(path)
    df.columns = df.columns.str.strip()
    df['Sales'] = pd.to_numeric(df['Sales'], errors='coerce')
    sp_cols = [c for c in df.columns if c.lower().startswith('sale sp')]
    for c in sp_cols:
        df[c] = pd.to_numeric(df[c], errors='coerce').fillna(0)
    df = df.sort_values('Month').reset_index(drop=True)
    return df, sp_cols


def detect_cycle_length(sales: np.ndarray, max_period: int = 15) -> int:
    """Return the dominant cycle length via autocorrelation."""
    n = len(sales)
    normed = sales - sales.mean()
    best_period, best_corr = 3, -np.inf
    for period in range(3, min(max_period + 1, n // 2)):
        corr = np.corrcoef(normed[:-period], normed[period:])[0, 1]
        if corr > best_corr:
            best_corr, best_period = corr, period
    return best_period


def cycle_position_averages(df: pd.DataFrame, period: int,
                             warmup_months: int = 9) -> dict[int, float]:
    """Average sales for each position within the cycle, skipping warm-up."""
    data = df[df['Month'] > warmup_months]
    pos_vals: dict[int, list] = {}
    for _, row in data.iterrows():
        pos = ((int(row['Month']) - 1) % period) + 1
        pos_vals.setdefault(pos, []).append(row['Sales'])
    return {pos: float(np.mean(v)) for pos, v in pos_vals.items()}


def current_staff_info(df: pd.DataFrame, sp_cols: list[str]) -> dict:
    last_month = int(df['Month'].max())
    last_row = df[df['Month'] == last_month].iloc[0]
    active   = [sp for sp in sp_cols if last_row[sp] > 0]
    resigned = [sp for sp in sp_cols
                if df[sp].max() > 0 and last_row[sp] == 0
                and int(df[df[sp] > 0]['Month'].max()) == last_month - 1]
    # fallback: most recently resigned = last to drop out before current month
    if not resigned:
        ex_staff = [(sp, int(df[df[sp] > 0]['Month'].max()))
                    for sp in sp_cols
                    if df[sp].max() > 0 and last_row[sp] == 0]
        if ex_staff:
            resigned = [max(ex_staff, key=lambda x: x[1])[0]]
    return {
        'last_month': last_month,
        'active': active,
        'n_active': len(active),
        'resigned': resigned,
    }


def new_hire_ramp_ratio(df: pd.DataFrame, sp_cols: list[str],
                        ramp_window: int = 6) -> float:
    """Average ratio of first-N-months avg to mature avg across all SPs with enough data."""
    ratios = []
    for sp in sp_cols:
        active = df[df[sp] > 0].sort_values('Month').reset_index(drop=True)
        if len(active) < ramp_window + 3:
            continue
        first_avg  = active.head(ramp_window)[sp].mean()
        mature_avg = active.iloc[ramp_window:][sp].mean()
        if mature_avg > 0:
            ratios.append(first_avg / mature_avg)
    return float(np.mean(ratios)) if ratios else 0.62


def mature_avg_per_person(df: pd.DataFrame, sp_cols: list[str],
                           ramp_window: int = 6) -> float:
    """Average mature monthly sales contribution per active salesperson."""
    mature_vals = []
    for sp in sp_cols:
        active = df[df[sp] > 0].sort_values('Month').reset_index(drop=True)
        if len(active) < ramp_window + 3:
            continue
        mature_vals.extend(active.iloc[ramp_window:][sp].tolist())
    return float(np.mean(mature_vals)) if mature_vals else 15.0


def project_6_months(pos_avgs: dict, last_month: int, period: int) -> list[float]:
    """Return projected sales for the next 6 months based on cycle position averages."""
    projected = []
    for offset in range(1, 7):
        pos = ((last_month - 1 + offset) % period) + 1
        projected.append(pos_avgs.get(pos, np.mean(list(pos_avgs.values()))))
    return projected


def marginal_sales_from_8th_person(df: pd.DataFrame, sp_cols: list[str]) -> float:
    """Estimate extra store sales when headcount = n+1 vs n (from historical data)."""
    staff_sales = {}
    for _, row in df.iterrows():
        n = sum(1 for sp in sp_cols if row[sp] > 0)
        staff_sales.setdefault(n, []).append(row['Sales'])
    avgs = {n: np.mean(v) for n, v in staff_sales.items() if len(v) >= 3}
    counts = sorted(avgs.keys())
    deltas = []
    for i in range(len(counts) - 1):
        deltas.append(avgs[counts[i+1]] - avgs[counts[i]])
    return float(np.mean(deltas)) if deltas else 5.0


# ---------- Main analysis ----------

def analyze(path: str) -> None:
    df, sp_cols = load_data(path)
    n_months = len(df)

    print("=" * 60)
    print("  RevInsight Store Staffing Advisor")
    print("=" * 60)
    print(f"\nData loaded: {n_months} months, {len(sp_cols)} salesperson columns\n")

    # --- Staffing snapshot ---
    info = current_staff_info(df, sp_cols)
    last_m  = info['last_month']
    n_now   = info['n_active']
    active  = info['active']
    resigned = info['resigned']

    print(f"Current staff count (month {last_m}): {n_now}")
    if resigned:
        print(f"Recently resigned: {resigned[0]}")
    else:
        print("No recent resignation detected in the last 2 months.")

    # --- Seasonality ---
    period = detect_cycle_length(df['Sales'].values)
    print(f"\nDetected sales cycle length: {period} months")

    pos_avgs = cycle_position_averages(df, period)
    print(f"Avg sales by cycle position (excluding warm-up):")
    for p in sorted(pos_avgs):
        print(f"  Position {p:2d}: {pos_avgs[p]:6.1f}")

    # --- 6-month projection ---
    projected = project_6_months(pos_avgs, last_m, period)
    total_proj = sum(projected)
    print(f"\nProjected sales for next 6 months (M{last_m+1}-M{last_m+6}):")
    for i, s in enumerate(projected):
        pos = ((last_m - 1 + i + 1) % period) + 1
        print(f"  M{last_m+1+i} (cycle pos {pos}): {s:.1f}")
    print(f"  Total: {total_proj:.1f}")

    # --- Ramp-up & incremental stats ---
    ramp   = new_hire_ramp_ratio(df, sp_cols)
    mature = mature_avg_per_person(df, sp_cols)
    incr   = marginal_sales_from_8th_person(df, sp_cols)

    print(f"\nNew hire stats (from historical data):")
    print(f"  Ramp ratio (first 6m / mature): {ramp:.2f}")
    print(f"  Mature avg monthly sales/person: {mature:.2f}")
    print(f"  Incremental store sales from extra headcount: {incr:.2f}/month")
    print(f"  Break-even sales needed to justify hire: {BREAKEVEN_SALES:.2f}/month")

    # --- Scenario modelling ---
    print(f"\n{'='*60}")
    print(f"  SCENARIO ANALYSIS (next 6 months)")
    print(f"{'='*60}")

    # Scenario A: keep current headcount
    gm_A = sum(gross_margin(s, n_now) for s in projected)
    print(f"\nScenario A - Keep {n_now} staff (no replacement):")
    for i, s in enumerate(projected):
        print(f"  M{last_m+1+i}: sales={s:.1f}, GM={gross_margin(s, n_now):.2f}")
    print(f"  --> 6-month total GM: {gm_A:.2f}")

    # Scenario B: replace (n_now + 1 staff)
    n_B = n_now + 1
    gm_B = sum(gross_margin(s + incr, n_B) for s in projected)
    print(f"\nScenario B - Hire replacement ({n_B} staff):")
    for i, s in enumerate(projected):
        print(f"  M{last_m+1+i}: sales={s+incr:.1f}, GM={gross_margin(s+incr, n_B):.2f}")
    print(f"  --> 6-month total GM: {gm_B:.2f}")

    # Scenario C: reduce (n_now - 1), drop weakest
    n_C = n_now - 1
    # weakest = lowest avg sales in recent 6 months
    recent_6 = df[df['Month'] > last_m - 6]
    sp_recent_avg = {sp: recent_6[recent_6[sp] > 0][sp].mean()
                     for sp in active if len(recent_6[recent_6[sp] > 0]) > 0}
    weakest_sp  = min(sp_recent_avg, key=sp_recent_avg.get) if sp_recent_avg else active[-1]
    weakest_avg = sp_recent_avg.get(weakest_sp, incr)
    gm_C = sum(gross_margin(s - weakest_avg, n_C) for s in projected)
    print(f"\nScenario C - Drop weakest ({weakest_sp}, avg {weakest_avg:.1f}/month) -> {n_C} staff:")
    for i, s in enumerate(projected):
        print(f"  M{last_m+1+i}: sales={s-weakest_avg:.1f}, GM={gross_margin(s-weakest_avg, n_C):.2f}")
    print(f"  --> 6-month total GM: {gm_C:.2f}")

    # --- Optimal headcount sweep ---
    print(f"\n{'='*60}")
    print(f"  OPTIMAL HEADCOUNT (avg monthly sales basis)")
    print(f"{'='*60}")
    avg_sales_7 = df[df.apply(lambda r: sum(1 for sp in sp_cols if r[sp] > 0), axis=1) == n_now]['Sales'].mean()
    if np.isnan(avg_sales_7):
        avg_sales_7 = mature * n_now
    per_person = avg_sales_7 / n_now
    best_n, best_gm = n_now, gross_margin(avg_sales_7, n_now)
    print(f"{'Staff':>6}  {'Est Monthly Sales':>18}  {'Monthly GM':>10}  {'6m GM':>10}")
    for n in range(max(1, n_now - 3), n_now + 4):
        if n <= n_now:
            est_sales = per_person * n
        else:
            est_sales = avg_sales_7 + incr * (n - n_now)
        m_gm  = gross_margin(est_sales, n)
        six_gm = m_gm * 6
        marker = " <-- current" if n == n_now else ""
        print(f"{n:>6}  {est_sales:>18.1f}  {m_gm:>10.2f}  {six_gm:>10.2f}{marker}")
        if m_gm > best_gm:
            best_gm, best_n = m_gm, n

    # --- Recommendation ---
    print(f"\n{'='*60}")
    print(f"  RECOMMENDATION")
    print(f"{'='*60}")

    best_scenario = max(
        [('A (keep current)', gm_A), ('B (hire replacement)', gm_B), ('C (reduce staff)', gm_C)],
        key=lambda x: x[1]
    )

    print(f"\nOptimal scenario: {best_scenario[0]}  |  6m GM = {best_scenario[1]:.2f}")
    print(f"Optimal headcount by monthly GM model: {best_n} staff")
    print(f"\nBreak-even analysis:")
    print(f"  A new hire must sell > {BREAKEVEN_SALES:.2f}/month to pay for themselves.")
    print(f"  Historical new hire avg (first 6m) = {mature * ramp:.2f}/month.")
    if mature * ramp > BREAKEVEN_SALES:
        print(f"  --> Hiring IS financially justified based on historical ramp performance.")
    else:
        print(f"  --> Hiring is NOT justified; new hire unlikely to cover their cost.")

    if gm_B >= gm_A:
        print(f"\nFinal answer: YES, replace the resigned staff member.")
    else:
        delta = gm_A - gm_B
        print(f"\nFinal answer: NO, do NOT replace. Keeping {n_now} staff")
        print(f"  earns {delta:.2f} more over the next 6 months vs hiring.")
        print(f"  However, if the new hire can sell > {BREAKEVEN_SALES:.2f}/month,")
        print(f"  replacement becomes beneficial.")

    print(f"\nStaffing rule-of-thumb check:")
    if best_n == n_now:
        print(f"  Your {n_now}-staff rule is OPTIMAL based on this data.")
    elif best_n > n_now:
        print(f"  Consider increasing to {best_n} staff for higher GM.")
    else:
        print(f"  Consider reducing to {best_n} staff for higher GM.")

    print("\n" + "=" * 60)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python revinsight_advisor.py <path_to_csv>")
        sys.exit(1)
    analyze(sys.argv[1])
