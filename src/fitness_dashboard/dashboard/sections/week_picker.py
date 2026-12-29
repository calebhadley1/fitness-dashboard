"""Which week of the plan is shown, with buttons to move between them."""

from datetime import date

import streamlit as st

from fitness_dashboard.planning.plan import Plan

MOVED = "weeks_from_current"  # Relative, so an open page moves on when a new week starts.


def pick_week(plan: Plan, today: date) -> int:
    """Show the week's dates and return its index in the plan."""
    current, last = plan.position(today), len(plan.weeks) - 1
    chosen = min(max(current + st.session_state.get(MOVED, 0), 0), last)
    week = plan.weeks[chosen]

    def move_to(index: int) -> None:
        st.session_state[MOVED] = index - current

    heading, buttons = st.columns([3, 2], vertical_alignment="center")
    with heading:
        st.subheader(f"{week.start:%b} {week.start.day} - {week.end:%b} {week.end.day}")
        st.caption(" · ".join(filter(None, [plan.phase_label(week), week.note])))
    with buttons, st.container(horizontal=True, horizontal_alignment="right"):
        for label, index, disabled in (
            ("Previous", chosen - 1, chosen == 0),
            ("Current", current, chosen == current),
            ("Next", chosen + 1, chosen == last),
        ):
            st.button(label, on_click=move_to, args=(index,), disabled=disabled)
    return chosen
