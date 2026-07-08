#!/usr/bin/env python3
"""
Streamlit app for generating synthetic earthquake catalogs for PTHA.

Run:
    streamlit run streamlit_ptha_app.py
"""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any

import streamlit as st

import synthetic_ptha_catalog as ptha


DEFAULT_YEARS = 10000.0
DEFAULT_SEED = 42
DEFAULT_SHEAR_MODULUS_GPA = 30.0


def config_to_sources(config: dict[str, Any]) -> list[ptha.SourceZone]:
    raw_sources = config.get("sources", [])
    if not isinstance(raw_sources, list) or not raw_sources:
        raise ValueError("Configuration must contain a non-empty 'sources' list.")
    return [ptha.parse_source(item) for item in raw_sources]


def events_to_csv(events: list[ptha.Event]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(ptha.Event.__dataclass_fields__.keys()))
    writer.writeheader()
    for event in events:
        writer.writerow(ptha.format_event(event))
    return buffer.getvalue()


def events_to_geojson(events: list[ptha.Event]) -> str:
    features = []
    for event in events:
        properties = ptha.format_event(event)
        properties.pop("longitude")
        properties.pop("latitude")
        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [event.longitude, event.latitude, event.depth_km],
                },
                "properties": properties,
            }
        )
    return json.dumps({"type": "FeatureCollection", "features": features}, indent=2)


def events_to_rows(events: list[ptha.Event]) -> list[dict[str, Any]]:
    rows = []
    for event in events:
        rows.append(
            {
                "event_id": event.event_id,
                "time_year": round(event.time_year, 4),
                "source": event.source,
                "Mw": round(event.magnitude, 3),
                "longitude": round(event.longitude, 5),
                "latitude": round(event.latitude, 5),
                "depth_km": round(event.depth_km, 2),
                "strike": round(event.strike_deg, 1),
                "dip": round(event.dip_deg, 1),
                "rake": round(event.rake_deg, 1),
                "length_km": round(event.length_km, 2),
                "width_km": round(event.width_km, 2),
                "slip_m": round(event.slip_m, 4),
            }
        )
    return rows


def load_initial_config() -> dict[str, Any]:
    example_path = Path(__file__).with_name("ptha_sources_example.json")
    if example_path.exists():
        return json.loads(example_path.read_text(encoding="utf-8"))
    return ptha.default_config()


def metric_row(events: list[ptha.Event], years: float) -> None:
    if events:
        max_mw = max(event.magnitude for event in events)
        mean_mw = sum(event.magnitude for event in events) / len(events)
        annual_rate = len(events) / years
    else:
        max_mw = 0.0
        mean_mw = 0.0
        annual_rate = 0.0

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Events", f"{len(events):,}")
    col2.metric("Annual rate", f"{annual_rate:.4f}")
    col3.metric("Mean Mw", f"{mean_mw:.2f}")
    col4.metric("Max Mw", f"{max_mw:.2f}")


def render_source_summary(config: dict[str, Any]) -> None:
    rows = []
    for source in config.get("sources", []):
        rows.append(
            {
                "Source": source.get("name"),
                "Rate >= Mmin": source.get("annual_rate_mmin"),
                "b-value": source.get("b_value"),
                "Mmin": source.get("m_min"),
                "Mmax": source.get("m_max"),
                "Depth km": source.get("depth_km"),
            }
        )
    st.dataframe(rows, use_container_width=True, hide_index=True)


def main() -> None:
    st.set_page_config(
        page_title="PTHA Synthetic Catalog",
        page_icon="P",
        layout="wide",
    )

    st.title("PTHA Synthetic Earthquake Catalog")

    if "config_text" not in st.session_state:
        st.session_state.config_text = json.dumps(load_initial_config(), indent=2)

    with st.sidebar:
        st.header("Catalog")
        years = st.number_input(
            "Simulation years",
            min_value=1.0,
            value=DEFAULT_YEARS,
            step=1000.0,
            format="%.1f",
        )
        seed_enabled = st.checkbox("Use random seed", value=True)
        seed = st.number_input("Seed", value=DEFAULT_SEED, step=1, disabled=not seed_enabled)
        shear_modulus = st.number_input(
            "Shear modulus GPa",
            min_value=1.0,
            value=DEFAULT_SHEAR_MODULUS_GPA,
            step=1.0,
            format="%.1f",
        )

        uploaded = st.file_uploader("Load source JSON", type=["json"])
        if uploaded is not None:
            st.session_state.config_text = uploaded.read().decode("utf-8")

        if st.button("Reset example config", use_container_width=True):
            st.session_state.config_text = json.dumps(ptha.default_config(), indent=2)

    left, right = st.columns([0.9, 1.1], gap="large")

    with left:
        st.subheader("Source configuration")
        config_text = st.text_area(
            "JSON",
            key="config_text",
            height=560,
            label_visibility="collapsed",
        )

    with right:
        try:
            config = json.loads(config_text)
            sources = config_to_sources(config)
            st.subheader("Source summary")
            render_source_summary(config)

            run = st.button("Generate catalog", type="primary", use_container_width=True)
            if run:
                st.session_state.events = ptha.generate_catalog(
                    sources=sources,
                    years=years,
                    seed=int(seed) if seed_enabled else None,
                    shear_modulus_gpa=shear_modulus,
                )
                st.session_state.run_years = years

        except Exception as exc:
            st.error(f"Configuration error: {exc}")

    events = st.session_state.get("events", [])
    if not events:
        st.info("Configure source zones, then generate a catalog.")
        return

    st.divider()
    st.subheader("Generated catalog")
    metric_row(events, st.session_state.get("run_years", years))

    rows = events_to_rows(events)
    tab_table, tab_map, tab_download = st.tabs(["Events", "Map", "Downloads"])

    with tab_table:
        st.dataframe(rows, use_container_width=True, hide_index=True)

    with tab_map:
        map_rows = [
            {
                "lat": event.latitude,
                "lon": event.longitude,
                "magnitude": event.magnitude,
                "depth_km": event.depth_km,
            }
            for event in events
        ]
        st.map(map_rows, latitude="lat", longitude="lon", size="magnitude")

    with tab_download:
        csv_text = events_to_csv(events)
        geojson_text = events_to_geojson(events)

        col1, col2 = st.columns(2)
        col1.download_button(
            "Download CSV",
            data=csv_text,
            file_name="synthetic_ptha_catalog.csv",
            mime="text/csv",
            use_container_width=True,
        )
        col2.download_button(
            "Download GeoJSON",
            data=geojson_text,
            file_name="synthetic_ptha_catalog.geojson",
            mime="application/geo+json",
            use_container_width=True,
        )


if __name__ == "__main__":
    main()
