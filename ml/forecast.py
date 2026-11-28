import calendar
from datetime import date, timedelta
import numpy as np
import pandas as pd
from sklearn.linear_model import HuberRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import PolynomialFeatures


def forecast_month_spend(daily_history_df: pd.DataFrame, ref_date: date) -> dict | None:
    """
    Прогнозирует итоговые траты за текущий месяц на основе динамики прошлых месяцев.
    Ожидает колонки: month_start, day_of_month, cumulative_spend.
    """
    if daily_history_df.empty or daily_history_df["month_start"].nunique() < 2:
        return None

    days_in_cur_month = calendar.monthrange(ref_date.year, ref_date.month)[1]
    cur_month_str = ref_date.replace(day=1).strftime("%Y-%m-%d")

    train_df = daily_history_df[daily_history_df["month_start"].astype(str) != cur_month_str].copy()
    cur_df = daily_history_df[daily_history_df["month_start"].astype(str) == cur_month_str].copy()

    if len(train_df) < 10:
        return None

    # Обучаем полиномиальную регрессию (степень 2) с устойчивой функцией потерь Huber
    model = make_pipeline(PolynomialFeatures(degree=2), HuberRegressor(max_iter=500))
    model.fit(train_df[["day_of_month"]], train_df["cumulative_spend"])

    # Базовый прогноз на все дни текущего месяца
    all_days = pd.DataFrame({"day_of_month": np.arange(1, days_in_cur_month + 1)})
    base_curve = model.predict(all_days)

    # Корректируем прогноз с учётом того, сколько уже потрачено в текущем месяце
    current_spent = float(cur_df["cumulative_spend"].max()) if not cur_df.empty else 0.0
    expected_today = float(model.predict(pd.DataFrame({"day_of_month": [ref_date.day]}))[0])
    shift = current_spent - expected_today

    adjusted_curve = np.maximum(0, base_curve + shift)
    predicted_total = float(adjusted_curve[-1])

    return {
        "days": all_days["day_of_month"].tolist(),
        "predicted_curve": adjusted_curve.tolist(),
        "predicted_total": round(predicted_total, 2),
        "current_spent": round(current_spent, 2),
    }


def simulate_goal_monte_carlo(
    monthly_savings: np.ndarray,
    current_amount: float,
    target_amount: float,
    deadline: date | None,
    ref_date: date,
    n_sims: int = 3000,
    horizon_months: int = 24,
) -> dict | None:
    """
    Симуляция Монте-Карло для оценки сроков достижения финансовой цели.
    """
    remaining = target_amount - current_amount
    if remaining <= 0:
        return {"already_reached": True}

    if len(monthly_savings) < 2:
        return None

    mean_sav = float(np.mean(monthly_savings))
    std_sav = float(np.std(monthly_savings, ddof=1)) if len(monthly_savings) > 1 else abs(mean_sav) * 0.2
    std_sav = max(std_sav, 10.0)  # минимальный разброс для реалистичности

    rng = np.random.default_rng(42)
    # Матрица случайных ежемесячных пополнений: (n_sims, horizon_months)
    simulated_flows = rng.normal(loc=mean_sav, scale=std_sav, size=(n_sims, horizon_months))
    cumulative_paths = current_amount + np.cumsum(simulated_flows, axis=1)

    # Перцентили траекторий (пессимистичный 10%, медиана 50%, оптимистичный 90%)
    p10 = np.percentile(cumulative_paths, 10, axis=0)
    p50 = np.percentile(cumulative_paths, 50, axis=0)
    p90 = np.percentile(cumulative_paths, 90, axis=0)

    future_dates = [(ref_date.replace(day=1) + timedelta(days=32 * i)).replace(day=1) for i in range(1, horizon_months + 1)]

    # Вероятность успеть к дедлайну (если дедлайн задан)
    prob_on_time = None
    if deadline:
        months_to_deadline = (deadline.year - ref_date.year) * 12 + (deadline.month - ref_date.month)
        if 1 <= months_to_deadline <= horizon_months:
            reached_mask = cumulative_paths[:, months_to_deadline - 1] >= target_amount
            prob_on_time = round(float(np.mean(reached_mask) * 100), 1)
        elif months_to_deadline > horizon_months:
            prob_on_time = round(float(np.mean(cumulative_paths[:, -1] >= target_amount) * 100), 1)
        else:
            prob_on_time = 0.0

    # Медианный месяц достижения цели
    reached_months = np.argmax(cumulative_paths >= target_amount, axis=1) + 1
    never_reached = ~np.any(cumulative_paths >= target_amount, axis=1)
    reached_months = np.where(never_reached, horizon_months + 1, reached_months)
    median_months = int(np.median(reached_months))

    return {
        "already_reached": False,
        "dates": future_dates,
        "p10": p10.tolist(),
        "p50": p50.tolist(),
        "p90": p90.tolist(),
        "prob_on_time": prob_on_time,
        "median_months": median_months if median_months <= horizon_months else None,
        "mean_monthly_savings": round(mean_sav, 2),
    }
