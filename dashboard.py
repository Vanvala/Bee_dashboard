import streamlit as st
import requests
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import math
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

# Настройка параметров страницы Streamlit
st.set_page_config(
    page_title="S/Y «Пчёлка» — Бортовой терминал Железка",
    page_icon="⛵",
    layout="wide"
)

# --- 1. НАВИГАЦИОННЫЕ ФУНКЦИИ ---

def haversine_nm(lat1, lon1, lat2, lon2):
    """Расчёт ортодромической дистанции между двумя точками в морских милях (NM)."""
    R_nm = 3440.065
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2)**2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2)**2
    return 2 * R_nm * math.atan2(math.sqrt(a), math.sqrt(1 - a))

def initial_bearing(lat1, lon1, lat2, lon2):
    """Расчёт начального истинного пеленга от точки 1 к точке 2 в градусах (0-360°)."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dlambda = math.radians(lon2 - lon1)
    x = math.sin(dlambda) * math.cos(phi2)
    y = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(dlambda)
    return (math.degrees(math.atan2(x, y)) + 360) % 360

def parse_points(raw_text):
    """Разбор многострочного текста с координатами формата 'Название | Широта, Долгота'."""
    pts = []
    for line in raw_text.strip().splitlines():
        if not line.strip():
            continue
        try:
            name, c_str = line.split("|", 1) if "|" in line else ("Точка", line)
            p_lat, p_lon = [float(x.strip()) for x in c_str.split(",")]
            pts.append({"name": name.strip(), "lat": p_lat, "lon": p_lon})
        except Exception:
            continue
    return pts

def calc_zoom(lats, lons):
    """Автоматический подбор масштаба (zoom) карты под охват маршрута."""
    span = max(max(lats) - min(lats), max(lons) - min(lons))
    if span > 15:
        return 3.8
    elif span > 8:
        return 4.8
    elif span > 3:
        return 6.0
    elif span > 1:
        return 7.5
    return 9.0

# --- 2. БОКОВАЯ ПАНЕЛЬ (ВВОДНЫЕ С МОСТИКА) ---

st.sidebar.header("🧭 Вводные с мостика")
with st.sidebar.form("nav_form"):
    coords_str = st.text_input(
        "Позиция S/Y «Пчёлка» (Google Карты)",
        value="28.0905, -17.1105",
        help="Старт: Сан-Себастьян-де-ла-Гомера (28.0905, -17.1105)"
    )
    cog = st.number_input("Курс яхты COG (°)", value=205, min_value=0, max_value=360)
    sog = st.number_input("Скорость яхты SOG (узл.)", value=6.5, step=0.5)

    st.markdown("---")
    waypoints_text = st.text_area(
        "🗺️ Маршрут: Канары — Кабо-Верде",
        value=(
            "WP1 Юг Иерро | 27.6000, -18.0500\n"
            "WP2 Пассатный коридор (22°N) | 22.0000, -21.2000\n"
            "WP3 Подход о. Сал (Палмейра) | 16.7600, -23.0000\n"
            "Финиш Минделу (о. Сан-Висенте) | 16.8880, -24.9920"
        ),
        height=130
    )

    hazards_text = st.text_area(
        "⚠️ Опасности / Банки (опционально)",
        value="Банка Консепсьон | 29.9500, -12.7500\nРифы Боавишта (север) | 16.2300, -22.9200",
        height=75
    )
    st.form_submit_button("✅ Применить и проложить курс")

if st.sidebar.button("🔄 Сбросить кэш метео"):
    st.cache_data.clear()

# --- 3. ВАЛИДАЦИЯ И РАЗБОР КООРДИНАТ ---

try:
    parts = [p.strip() for p in coords_str.split(",")]
    if len(parts) != 2:
        raise ValueError
    lat, lon = float(parts[0]), float(parts[1])
except Exception:
    st.sidebar.error("⚠️ Формат позиции: 28.0905, -17.1105")
    st.stop()

waypoints = parse_points(waypoints_text)
hazards = parse_points(hazards_text)

# --- 4. ПОЛУЧЕНИЕ МЕТЕО И ВОЛНЕНИЯ С OPEN-METEO ---

@st.cache_data(ttl=900)
def get_meteo_data(latitude, longitude):
    domain = "open-meteo.com"
    w_host = f"https://api.{domain}/v1/forecast"
    m_host = f"https://marine-api.{domain}/v1/marine"

    w_res = requests.get(
        w_host,
        params={
            "latitude": latitude,
            "longitude": longitude,
            "current": "temperature_2m,relative_humidity_2m,surface_pressure,wind_speed_10m,wind_direction_10m,wind_gusts_10m",
            "hourly": "wind_speed_10m,wind_gusts_10m",
            "wind_speed_unit": "kn",
            "forecast_days": 2,
            "timezone": "UTC"
        },
        timeout=15
    )
    w_res.raise_for_status()

    m_res = requests.get(
        m_host,
        params={
            "latitude": latitude,
            "longitude": longitude,
            "current": "wave_height,wave_direction,wave_period",
            "timezone": "UTC"
        },
        timeout=15
    )
    m_res.raise_for_status()

    return w_res.json(), m_res.json()
# --- 5. ЗАГОЛОВОК И ТЕКУЩАЯ МЕТЕОСВОДКА ---

now_utc = datetime.now(ZoneInfo("UTC"))
st.title("⛵ Бортовой терминал S/Y «Пчёлка» — Атлантика")
st.caption(f"Позиция: {lat:.4f}° N, {abs(lon):.4f}° W | Курс: {cog:03d}° ({sog} узл.) | Время UTC: {now_utc.strftime('%H:%M')}")

try:
    w_data, m_data = get_meteo_data(lat, lon)
    curr_w = w_data.get("current", {})
    curr_m = m_data.get("current", {})

    wind_spd = curr_w.get("wind_speed_10m", 0) or 0
    wind_dir = curr_w.get("wind_direction_10m", 0) or 0
    wind_gusts = curr_w.get("wind_gusts_10m", 0) or 0

    st.divider()
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Ветер (10 м)", f"{wind_spd} узл.", f"Порывы: {wind_gusts} узл.")
    c2.metric("Направление ветра", f"{wind_dir}°")
    c3.metric("Температура", f"{curr_w.get('temperature_2m', '—')} °C", f"Влажность: {curr_w.get('relative_humidity_2m', '—')}%")
    c4.metric("Давление", f"{curr_w.get('surface_pressure', '—')} гПа")
    c5.metric("Высота волны", f"{curr_m.get('wave_height', '—')} м", f"Период: {curr_m.get('wave_period', '—')} сек")

    # --- 6. БЛОК ВЕКТОРОВ И ПОЧАСОВОГО ПРОГНОЗА ---
    st.divider()
    col_vec, col_chart = st.columns([1, 2])

    with col_vec:
        st.subheader("🧭 Вектор ветра и курса")
        fig_polar = go.Figure()
        fig_polar.add_trace(go.Scatterpolar(
            r=[0, wind_spd], theta=[0, wind_dir], mode="lines+markers",
            name=f"Ветер ({wind_spd} узл., {wind_dir}°)", line=dict(color="#EF553B", width=4),
            marker=dict(size=10, symbol="arrow", angleref="previous")
        ))
        fig_polar.add_trace(go.Scatterpolar(
            r=[0, sog], theta=[0, cog], mode="lines+markers",
            name=f"Курс ({sog} узл., {cog:03d}°)", line=dict(color="#00CC96", width=4),
            marker=dict(size=10, symbol="arrow", angleref="previous")
        ))
        fig_polar.update_layout(
            polar=dict(
                angularaxis=dict(direction="clockwise", rotation=90),
                radialaxis=dict(range=[0, max(15, wind_spd + 3, sog + 3)])
            ),
            height=330, margin=dict(l=30, r=30, t=20, b=40),
            legend=dict(orientation="h", y=-0.2)
        )
        st.plotly_chart(fig_polar, use_container_width=True)

    with col_chart:
        st.subheader("📈 Прогноз ветра на 24 часа (UTC)")
        df_hourly = pd.DataFrame({
            "Время": pd.to_datetime(w_data["hourly"]["time"][:24]),
            "Ветер (узлы)": w_data["hourly"]["wind_speed_10m"][:24],
            "Порывы (узлы)": w_data["hourly"]["wind_gusts_10m"][:24]
        })
        fig_line = px.line(df_hourly, x="Время", y=["Ветер (узлы)", "Порывы (узлы)"], markers=True, height=330)
        fig_line.update_layout(yaxis_title="Узлы", xaxis_title="", legend_title="", margin=dict(l=0, r=0, t=20, b=0))
        st.plotly_chart(fig_line, use_container_width=True)

    # --- 7. КАРТА МАРШРУТА И ШТУРМАНСКИЙ РАСЧЁТ ---
    st.divider()
    st.subheader("🗺️ Прокладка маршрута: Канары — Кабо-Верде")

    route_lats = [lat] + [wp["lat"] for wp in waypoints]
    route_lons = [lon] + [wp["lon"] for wp in waypoints]
    route_names = ["⛵ S/Y «Пчёлка»"] + [wp["name"] for wp in waypoints]

    leg_rows = []
    total_dist = 0.0
    for i in range(len(route_lats) - 1):
        d = haversine_nm(route_lats[i], route_lons[i], route_lats[i+1], route_lons[i+1])
        b = initial_bearing(route_lats[i], route_lons[i], route_lats[i+1], route_lons[i+1])
        total_dist += d
        eta_h = (d / sog) if sog > 0 else 0
        days, rem_h = divmod(int(eta_h), 24)
        leg_rows.append({
            "Отрезок": f"{route_names[i]} → {route_names[i+1]}",
            "Пеленг": f"{b:05.1f}°",
            "Миль (NM)": round(d, 1),
            "Ход": f"{days}д {rem_h}ч" if days else f"{rem_h}ч {int((eta_h % 1)*60)}м"
        })

        fig_map = go.Figure()

    if len(route_lats) > 1:
        fig_map.add_trace(go.Scattermap(
            lat=route_lats,
            lon=route_lons,
            mode="lines+markers+text",
            line=dict(width=3, color="#FFA15A"),
            marker=dict(size=8, color="#FFA15A"),
            text=route_names,
            textposition="top left",
            name="Курс перехода"
        ))

    fig_map.add_trace(go.Scattermap(
        lat=[lat],
        lon=[lon],
        mode="markers+text",
        marker=dict(size=14, color="#00CC96"),
        text=["⛵ Пчёлка"],
        textposition="top right",
        name="Текущая позиция"
    ))

    if hazards:
        fig_map.add_trace(go.Scattermap(
            lat=[h["lat"] for h in hazards],
            lon=[h["lon"] for h in hazards],
            mode="markers+text",
            marker=dict(size=11, color="#EF553B"),
            text=[f"⚠️ {h['name']}" for h in hazards],
            textposition="bottom right",
            name="Опасности / Банки"
        ))

    fig_map.update_layout(
        map=dict(
            style="open-street-map",
            center=dict(lat=sum(route_lats)/len(route_lats), lon=sum(route_lons)/len(route_lons)),
            zoom=calc_zoom(route_lats, route_lons)
        ),
        height=520,
        margin=dict(l=0, r=0, t=10, b=0),
        legend=dict(orientation="h", y=1.02, x=0)
    )


    col_map, col_legs = st.columns([2, 1])

    with col_map:
        st.plotly_chart(fig_map, use_container_width=True)

    with col_legs:
        st.markdown("**📋 Штурманский расчёт (океанский переход)**")
        if leg_rows:
            st.dataframe(pd.DataFrame(leg_rows), hide_index=True, use_container_width=True)
            total_hours = (total_dist / sog) if sog > 0 else 0
            t_days, t_rem = divmod(int(total_hours), 24)
            eta_time = now_utc + timedelta(hours=total_hours)
            st.info(
                f"**Дистанция:** {total_dist:.1f} NM\n\n"
                f"**В пути ({sog} узл.):** {t_days} сут. {t_rem} ч\n\n"
                f"**Прибытие (ETA):** {eta_time.strftime('%d.%m.%Y %H:%M')} UTC"
            )
        else:
            st.caption("Укажи путевые точки в левой панели для расчёта.")

except Exception as e:
    st.error(f"Ошибка приёма данных, кэп: {e}")
