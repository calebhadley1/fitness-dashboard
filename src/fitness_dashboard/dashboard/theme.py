"""The page's colors in light and dark mode."""

from dataclasses import dataclass

import streamlit as st


@dataclass(frozen=True)
class Theme:
    sports: tuple[str, ...]  # In the order of SPORTS.
    surface: str
    muted: str
    grid: str


# A colorblind-checked palette. The order is part of the check, so sports keep their color.
LIGHT = Theme(
    sports=("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"),
    surface="#ffffff",
    muted="#666666",
    grid="#e7e7e7",
)
DARK = Theme(
    sports=("#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b"),
    surface="#191919",
    muted="#9c9c9c",
    grid="#303030",
)


def current() -> Theme:
    return DARK if st.context.theme.type == "dark" else LIGHT
