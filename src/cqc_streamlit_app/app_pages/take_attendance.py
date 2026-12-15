#  Copyright (c) 2024. Christopher Queen Consulting LLC (http://www.ChristopherQueenConsulting.com/)
"""Take Attendance: the console attendance run as a page.

1. **Start** signs in to MyColleges on a background browser. When the sign-in asks
   for two-factor approval, the matching number appears here.
2. Once your courses are read, the page asks what the console asks: which courses,
   whether to re-check from course start, and what to do about withdrawals. The
   attendance window itself is worked out per course from the local ledger.
3. **Continue** records attendance (and withdrawals, if chosen) while the page shows
   progress, the browser view and the log.
"""
import datetime as DT
import os
import time
from zoneinfo import ZoneInfo

import streamlit as st

from cqc_cpcc.attendance_job import (
    FINISHED_PHASES,
    PHASE_AWAITING_EVA_SETUP,
    PHASE_AWAITING_PLAN,
    PHASE_CANCELLED,
    PHASE_FAILED,
    PHASE_STARTING,
    PHASE_SUCCEEDED,
    AttendanceJob,
)
from cqc_cpcc.pause_gate import MAX_PAUSE_SECONDS
from cqc_cpcc.run_plan import RunPlan, course_choices
from cqc_cpcc.utilities.date import term_for_date
from cqc_cpcc.utilities.env_constants import WITHDRAWALS_TRACKER_DRY_RUN
from cqc_cpcc.utilities.logger import LOGGING_FILENAME, logger
from cqc_streamlit_app.app_settings import load_settings, remember
from cqc_streamlit_app.initi_pages import init_session_state
from cqc_streamlit_app.streamlit_logger import streamlit_handler
from cqc_streamlit_app.utils import on_download_click, page_header, render_mfa_prompt

JOB_KEY = "attendance_job"
# The phase the last full page run drew; the live view reruns the page when it moves.
RENDERED_PHASE_KEY = "attendance_rendered_phase"
# The live-viewer URL the last full page run drew; the status view reruns the page when it changes.
RENDERED_VIEWER_KEY = "attendance_rendered_viewer"
POLL_SECONDS = 1.5
# Keyed pickers: the choice lives in session state, so it survives refreshes and title changes.
VIEW_KEY = "attendance_view"
TAB_KEY = "attendance_snapshot_tab"
VIEW_LIVE = "Live browser"
VIEW_TABS = "Tab snapshots"
VIEW_LOG = "Log"
VIEWS = [VIEW_LIVE, VIEW_TABS, VIEW_LOG]
DEFAULT_VIEW = VIEW_TABS
VIEWER_HEIGHT = 640
# MyColleges may end an idle session; warn the instructor after this long paused.
PAUSE_WARN_SECONDS = 15 * 60

# Initialize session state variables
init_session_state()


def plan_form(job: AttendanceJob) -> None:
    """The console's up-front questions, as form fields."""
    info = job.course_information
    st.subheader("Choose what to process")

    if not info:
        st.warning("No courses were found on your MyColleges Faculty page.")
        if st.button("Close", key="attendance_close_empty"):
            job.cancel()
        return

    # Apply a staged EVA selection before creating either widget. Streamlit forbids
    # changing widget state after its widget was instantiated on the same run.
    queued = st.session_state.pop("attendance_eva_queued_courses", None)
    if queued and any(url not in course_choices(info).urls for url in queued):
        st.session_state["attendance_include_all_terms"] = True
    include_all = st.toggle("Show courses from other terms", value=False,
                            key="attendance_include_all_terms")
    choices = course_choices(info, include_all_terms=include_all)
    labels = dict(zip(choices.urls, choices.labels))

    # Last run's courses when they are still offered, else the active term's courses.
    remembered = [url for url in load_settings().last_attendance_courses if url in choices.urls]
    if queued:
        selection_key = "attendance_courses_%s" % ("all" if include_all else "term")
        st.session_state[selection_key] = [url for url in queued if url in choices.urls]
    selected = st.multiselect(
        "Courses to process",
        options=choices.urls,
        default=remembered or choices.default_urls,
        format_func=lambda url: labels.get(url, url),
        # A new key when the list changes, so the defaults follow it.
        key="attendance_courses_%s" % ("all" if include_all else "term"),
        help="Your last run's courses are pre-selected (else the active term's).",
    )
    if choices.hidden_count:
        st.caption("%d course(s) from other terms are hidden. Turn on "
                   "\"Show courses from other terms\" to include them." % choices.hidden_count)
    elif not include_all:
        st.caption("No %s courses found, so every course is listed." % choices.term_text)

    eva_management_section(job, selected)

    options = st.container(border=True)
    options.markdown("**Options**")
    full_recheck = options.checkbox(
        "Re-check attendance from each course's start date",
        value=False,
        key="attendance_full_recheck",
        help="Normally each course looks back automatically from its last verified "
             "date. Tick this after errors or reported holes; previously verified entries "
             "are read back again and restored if missing, without duplicate attendance.",
    )
    custom_range = options.checkbox(
        "Choose an attendance date range",
        value=False, disabled=full_recheck, key="attendance_custom_start",
        help="Reprocess only dates in this inclusive range. Earlier unfinished dates remain owed "
             "and keep the course checkpoint from skipping ahead.",
    )
    attendance_start = None
    attendance_end = None
    if custom_range and not full_recheck:
        today = DT.datetime.now(ZoneInfo("America/New_York")).date()
        starts = [info[url].get("start_date") for url in selected]
        dates = [value.date() if isinstance(value, DT.datetime) else value
                 for value in starts if isinstance(value, (DT.date, DT.datetime))]
        attendance_start = options.date_input(
            "Attendance start date (inclusive)", value=min(dates + [today]), max_value=today,
            key="attendance_start_date",
        )
        attendance_end = options.date_input(
            "Attendance end date (inclusive)", value=today, max_value=today,
            key="attendance_end_date",
        )
    options.caption("The selected dates are inclusive. Today stays open and is checked again "
                    "on the next run to pick up submissions made later today.")
    write_attendance = options.checkbox(
        "Write attendance to MyColleges (unchecked = dry run, report missing only)",
        value=True,
        key="attendance_write",
    )

    process_withdrawals = options.checkbox("Also process withdrawals after attendance finishes",
                                      value=True, key="attendance_process_withdrawals")
    has_tracker = bool(job.tracker_url)
    sync_to_tracker = options.checkbox(
        "Sync withdrawals to the online Attendance Tracker",
        value=has_tracker,
        disabled=not (process_withdrawals and has_tracker),
        key="attendance_sync_tracker",
        help=None if has_tracker else "Add the Attendance Tracker URL on the Settings page first.",
    )
    write_to_tracker = options.checkbox(
        "Write to the tracker for real (unchecked = dry run, report only)",
        value=not WITHDRAWALS_TRACKER_DRY_RUN,
        disabled=not (process_withdrawals and sync_to_tracker and has_tracker),
        key="attendance_write_tracker",
    )
    remove_reenrolled = options.checkbox(
        "Remove re-enrolled students from the tracker",
        value=False,
        disabled=not (process_withdrawals and sync_to_tracker and has_tracker
                      and write_to_tracker),
        key="attendance_remove_reenrolled",
        help="Deletes the W/S row of a student who attended after the week the row "
             "gives as their last activity. Needs real tracker writes.",
    )

    actions = st.container(horizontal=True)
    if actions.button("Continue", type="primary", disabled=not selected, icon=":material/play_arrow:",
                      key="attendance_continue"):
        try:
            plan = RunPlan.from_selections(
                info,
                course_urls=selected,
                full_recheck=full_recheck,
                attendance_start=attendance_start,
                attendance_end=attendance_end,
                write_attendance=write_attendance,
                process_withdrawals=process_withdrawals,
                sync_to_tracker=sync_to_tracker,
                write_to_tracker=write_to_tracker,
                remove_reenrolled=remove_reenrolled,
                tracker_url=job.tracker_url,
            )
        except ValueError as error:
            st.error(str(error))
        else:
            remember(last_attendance_courses=list(selected))
            job.submit_plan(plan)
            st.rerun()
    if actions.button("Cancel", key="attendance_cancel_plan", icon=":material/close:"):
        job.cancel()
        st.rerun()


def _eva_course_url(config: dict, course_information: dict) -> str | None:
    """Match a saved EVA course without selecting a same-named section in another term."""
    matches = []
    for url, course in course_information.items():
        section = course.get("name", "").split(":")[0].strip()
        if section != config["course_section"]:
            continue
        if course.get("brightspace_course_id") == config["brightspace_course_id"]:
            matches.append(url)
            continue
        term = term_for_date(course.get("start_date"))
        if term and " ".join(term) == config["term"]:
            matches.append(url)
    return matches[0] if len(matches) == 1 else None


def eva_management_section(job: AttendanceJob, selected_courses: list[str]) -> None:
    """Manage saved EVA setup only while the worker is waiting for its run plan."""
    if job.phase != PHASE_AWAITING_PLAN:
        return
    if not st.checkbox("Manage saved EVA activities", key="attendance_manage_eva"):
        return
    from cqc_cpcc.attendance_ledger import AttendanceLedger, default_db_path

    if not os.path.exists(default_db_path()):
        st.info("No saved EVA activities yet. Select courses and continue to set them up.")
        return
    ledger = None
    try:
        ledger = AttendanceLedger()
        configs = ledger.list_eva_activities()
        if not configs:
            st.info("No saved EVA activities yet. Select courses and continue to set them up.")
            return
        config = st.selectbox(
            "Saved EVA course", options=configs,
            format_func=lambda row: "%s · %s" % (row["term"], row["course_section"]),
            key="attendance_saved_eva_course",
        )
        st.write("Attached activity: %s" % (config.get("title") or "Not selected"))
        if config.get("activity_url"):
            st.link_button("Open saved activity", config["activity_url"])
            st.caption("Activity type: %s" % (config.get("activity_type") or "unknown"))
        st.caption("Due: %s · EVA cutoff: %s" % (
            config.get("confirmed_due_date") or "Not confirmed", config["eva_date"]))
        st.caption("Last EVA check: %s" % (config.get("check_status") or "Not checked"))
        from cqc_cpcc.eva_check import eva_scan_closed

        # Past the cutoff no run scans the EVA activity again, so a change or reset
        # could never be followed by the fresh scan it relies on.
        past_cutoff = eva_scan_closed(DT.date.fromisoformat(config["eva_date"]),
                                      DT.datetime.now(ZoneInfo("America/New_York")).date())
        closed_help = "The EVA date has passed; runs no longer check the EVA activity."
        st.caption("The EVA date has passed, so runs skip the EVA activity; ordinary attendance "
                   "and the no-attendance check still run." if past_cutoff else
                   "Every run reads fresh activity through the EVA date. From the second day "
                   "after the EVA date, runs skip the EVA activity. Select this course above "
                   "before continuing.")
        change, detach, rerun, reset = st.columns(4)
        change_clicked = change.button("Change assignment", key="attendance_eva_change",
                                       disabled=past_cutoff, help=closed_help if past_cutoff else None)
        detach_clicked = detach.button("Detach assignment", key="attendance_eva_detach",
                                       disabled=past_cutoff, help=closed_help if past_cutoff else None)
        matching_url = _eva_course_url(config, job.course_information)
        rerun_clicked = rerun.button(
            "Re-run EVA", key="attendance_eva_rerun", disabled=matching_url is None or past_cutoff,
            help=closed_help if past_cutoff
            else "Select this course for a fresh run using the options below." if matching_url
            else "This saved course could not be uniquely matched to the signed-in course list.",
        )
        reset_clicked = reset.button("Reset EVA results", key="attendance_eva_reset",
                                     disabled=past_cutoff, help=closed_help if past_cutoff else None)
        if change_clicked or detach_clicked or reset_clicked:
            ledger.reset_eva_activity(
                config["term"], config["course_section"], config["brightspace_course_id"],
                detach=change_clicked or detach_clicked,
            )
            st.session_state["attendance_eva_management_message"] = (
                "%s: %s. Select the course and continue to collect fresh EVA results." % (
                    config["course_section"],
                    "assignment detached; choose its replacement during setup" if change_clicked
                    else "assignment detached" if detach_clicked else "EVA results reset"))
            st.rerun()
        if rerun_clicked:
            st.session_state["attendance_eva_queued_courses"] = list(dict.fromkeys(
                [*selected_courses, matching_url]))
            st.session_state["attendance_eva_management_message"] = (
                "%s was selected for a fresh EVA run. Review the options below and press Continue. "
                "The full EVA window is checked every run, so a full-course recheck is optional."
                % config["course_section"])
            st.rerun()
        message = st.session_state.get("attendance_eva_management_message")
        if message:
            st.info(message)
        rows = ledger.eva_reconciliation(config["term"], config["course_section"])
        if rows:
            st.warning("Prior EVA evidence affected the attendance records below. Review them "
                       "against MyColleges; detaching or resetting does not remove recorded attendance.")
            st.dataframe(rows, hide_index=True, width="stretch")
    except Exception as error:  # noqa: BLE001 - optional management must not block regular attendance
        logger.warning("Saved EVA management failed (%s).", type(error).__name__)
        st.error("Saved EVA activities could not be updated (%s). Retry before continuing." % type(error).__name__)
    finally:
        if ledger is not None:
            ledger.close()

def _placeholder_image() -> str | None:
    """A stock landscape shown until the first screenshot arrives (one per session)."""
    if "attendance_placeholder_image" not in st.session_state:
        url = None
        try:
            from cqc_streamlit_app.pexels_helper import get_photo

            url = get_photo("landscape").original
        except Exception as error:  # noqa: BLE001 - the placeholder is decoration
            logger.debug("No placeholder image: %s", type(error).__name__)
        st.session_state["attendance_placeholder_image"] = url
    return st.session_state["attendance_placeholder_image"]


def _screenshot_src(screenshot_b64: str) -> str:
    """A data URL, so the image travels with the page instead of as a media file.

    A media-file URL is dropped when the next refresh draws a newer screenshot;
    refreshing every second or so, the browser often asked for a URL already gone
    and never painted the picture.
    """
    return "data:image/png;base64," + screenshot_b64


def view_picker() -> str:
    """Which view of the run to show. Drawn on the full page (not in a polled fragment),
    so the choice is a keyed widget the timer never redraws; it survives every refresh.

    Tab snapshots is the default: the live view costs the browser and the Docker
    container extra work, so the instructor opens it when they want it.
    """
    st.segmented_control("Browser view", VIEWS, key=VIEW_KEY, default=DEFAULT_VIEW,
                         label_visibility="collapsed")
    # Clicking the selected option again clears it; fall back to the default then.
    return st.session_state.get(VIEW_KEY) or DEFAULT_VIEW


def viewer_frame(viewer_url: str) -> None:
    """The Docker browser's screen, live. Drawn outside the polled fragments, so the
    refresh timer never reloads it. The instructor never types the URL or signs in.

    The URL asks the noVNC client to be view-only (``view_only=true``) but that is a
    client setting: it also carries the container's VNC password, so anyone who has it
    can connect with full control of the signed-in browser. Keep it on the page.
    """
    st.caption("Live view of the browser. It shows the tab the run is using; open Tab "
               "snapshots for the others. Do not share this page or its link: it shows student records.")
    iframe = getattr(st, "iframe", None)
    if iframe is not None:
        iframe(viewer_url, height=VIEWER_HEIGHT, alt="Live view of the Docker browser the run is using")
    else:  # Streamlit before st.iframe
        from streamlit.components.v1 import iframe as components_iframe

        components_iframe(viewer_url, height=VIEWER_HEIGHT)


def screenshot_section() -> None:
    """The newest browser screenshot (or a placeholder before the first one).

    This is the live view when the browser cannot be shown live (no Docker browser,
    or its viewer port is not reachable).
    """
    job: AttendanceJob | None = st.session_state.get(JOB_KEY)
    screenshot = job.latest_screenshot() if job is not None else None
    if screenshot:
        st.image(_screenshot_src(screenshot), width="stretch")
        return
    placeholder = _placeholder_image()
    if placeholder:
        st.image(placeholder, width="stretch")
    else:
        st.caption("Screenshots of the browser appear here once the run starts.")


def tab_snapshots_section() -> None:
    """The last screenshot of each open browser tab.

    Tabs are named by number and the title goes in a caption: a title changes as a
    page loads, and a changing label would reset the picker to its first tab.
    """
    job: AttendanceJob | None = st.session_state.get(JOB_KEY)
    browser_tabs = job.tab_screenshots() if job is not None else []
    if not browser_tabs:
        st.caption("Tab snapshots appear here once the run has opened a browser tab.")
        return
    labels = ["Tab %d" % number for number in range(1, len(browser_tabs) + 1)]
    if st.session_state.get(TAB_KEY) not in labels:
        st.session_state.pop(TAB_KEY, None)
    st.segmented_control("Browser tab", labels, key=TAB_KEY, default=labels[0],
                         label_visibility="collapsed")
    chosen = st.session_state.get(TAB_KEY) or labels[0]
    shot = browser_tabs[labels.index(chosen)]
    caption = (shot.title or "Loading...").strip()
    if shot.active:
        caption += " · the run is using this tab"
    st.caption(caption)
    st.image(_screenshot_src(shot.screenshot_b64), width="stretch")


EVA_COLUMNS_HELP = {
    "Course": "MyColleges course section.",
    "Student": "Name from the live MyColleges roster (shown here only, never stored).",
    "Student id": "MyColleges student id.",
    "EVA date": "Census date: the last day to drop without a grade. A student needs "
                "at least one Present mark by then to stay in the course.",
    "When": "Days left before EVA, or days since it passed.",
    "Owed": "Entries BrightSpace shows activity for on or before EVA that are not "
            "recorded in MyColleges yet. Above 0: re-run attendance first.",
    "Action": "What to do next.",
}
SEEN_EVA_TOASTS_KEY = "attendance_eva_toasts"


def _eva_rows(flags) -> list[dict]:
    return [{"Course": f.course_section, "Student": f.student_name, "Student id": f.student_id,
             "EVA date": f.eva_date.isoformat(), "When": f.when, "Owed": f.owed,
             "Action": f.action} for f in flags]


def eva_section(job: AttendanceJob) -> None:
    """Students without verified attendance through EVA: red after, yellow before."""
    flags = job.eva_flags()
    if not flags:
        return
    past = [f for f in flags if f.past_eva]
    before = [f for f in flags if not f.past_eva]
    column_config = {name: st.column_config.Column(help=text)
                     for name, text in EVA_COLUMNS_HELP.items()}
    if past:
        with st.container(border=True):
            st.error("**Past EVA: no attendance recorded** through the cutoff for %d student(s). "
                     "Review qualifying activity and the suggested action before deciding next steps."
                     % len(past), icon=":material/error:")
            st.dataframe(_eva_rows(past), hide_index=True, width="stretch",
                         column_config=column_config)
        seen = st.session_state.setdefault(SEEN_EVA_TOASTS_KEY, set())
        for section in sorted({f.course_section for f in past} - seen):
            st.toast("%s: students past EVA with no attendance" % section, icon=":material/error:")
            seen.add(section)
    if before:
        with st.container(border=True):
            st.warning("**At risk before EVA**: %d student(s) have no Present mark yet."
                       % len(before), icon=":material/warning:")
            st.dataframe(_eva_rows(before), hide_index=True, width="stretch",
                         column_config=column_config)


def warnings_section(job: AttendanceJob) -> None:
    """Problems to act on, such as a course MyColleges would not update; kept all run."""
    for message in job.warnings():
        st.warning(message, icon=":material/warning:")


def _needs_full_page(phase: str) -> bool:
    """The form and the finish screen hold page-level widgets, so the page draws them."""
    return phase in (PHASE_AWAITING_PLAN, PHASE_AWAITING_EVA_SETUP) or phase in FINISHED_PHASES


def eva_setup_form(job: AttendanceJob) -> None:
    """Confirm an activity and the course census date without touching Brightspace."""
    request = job.current_eva_setup_request()
    if not request:
        st.info("Waiting for EVA activity details...")
        return
    st.subheader("Confirm the EVA activity")
    st.caption(request.get("course_name", "Selected course"))
    st.write("The chosen activity and dates are stored locally for later runs.")
    st.caption("Setup and re-runs remain available after the EVA date; qualifying completion "
               "dates must still fall on or before the confirmed cutoff.")
    if request.get("date_only"):
        suggested = request.get("eva_date")
        cutoff = st.date_input(
            "Confirm the course EVA/census date",
            value=DT.date.fromisoformat(suggested) if suggested else DT.datetime.now(ZoneInfo("America/New_York")).date(),
            key="eva_date_only_%s" % request["request_id"],
        )
        verified_date = st.checkbox(
            "I verified this course EVA/census date",
            key="eva_date_only_verified_%s" % request["request_id"],
        )
        confirm_date, skip_date = st.columns(2)
        if confirm_date.button("Confirm date", type="primary", key="eva_date_confirm_%s" % request["request_id"]):
            if not verified_date:
                st.error("Verify the course date before continuing.")
            else:
                job.submit_eva_setup({
                    "request_id": request["request_id"], "date_only": True,
                    "eva_date": cutoff.isoformat(),
                    "eva_date_source": request.get("eva_date_source", "user_confirmed"),
                })
                st.rerun()
        if skip_date.button("Skip EVA setup for this run", key="eva_date_skip_%s" % request["request_id"]):
            job.submit_eva_setup({"request_id": request["request_id"], "skip": True})
            st.rerun()
        if st.button("Cancel attendance run", key="eva_date_cancel_%s" % request["request_id"]):
            job.cancel()
            st.rerun()
        return
    candidates = request.get("candidates", [])
    if not candidates:
        st.warning("No assignment or quiz activities could be listed. Skip EVA setup "
                   "and regular attendance will continue.")
        if st.button("Skip EVA setup for this run", key="eva_setup_empty_skip"):
            job.submit_eva_setup({"request_id": request["request_id"], "skip": True})
            st.rerun()
        if st.button("Cancel attendance run", key="eva_setup_empty_cancel"):
            job.cancel()
            st.rerun()
        return

    ordered = sorted(candidates, key=lambda item: (not item.get("suggested", False), item["title"].casefold()))
    saved_id = request.get("saved_activity_id")
    default = next((item for item in ordered if item["activity_id"] == saved_id), ordered[0])
    selected = st.selectbox(
        "EVA assignment or quiz",
        options=ordered,
        index=ordered.index(default),
        format_func=lambda item: "%s · %s · due %s%s" % (
            item["activity_type"].title(), item["title"],
            item.get("observed_due_date") or "date unavailable",
            " · suggested" if item.get("suggested") else "",
        ),
        key="eva_activity_choice_%s" % request["request_id"],
    )
    if selected.get("activity_url"):
        st.link_button("Open selected activity", selected["activity_url"])
    choice_key = "%s_%s" % (request["request_id"], selected["activity_id"])
    prior_eva = request.get("eva_date")
    eva_default = DT.date.fromisoformat(prior_eva) if prior_eva else DT.datetime.now(ZoneInfo("America/New_York")).date()
    due_default = DT.date.fromisoformat(selected["observed_due_iso"]) \
        if selected.get("observed_due_iso") else DT.datetime.now(ZoneInfo("America/New_York")).date()
    with st.form("eva_confirmation_%s" % request["request_id"]):
        due = st.date_input("Verify the activity due date", value=due_default,
                            key="eva_due_%s" % choice_key)
        eva_date = st.date_input("Verify the course EVA/census date", value=eva_default,
                                 key="eva_cutoff_%s" % choice_key)
        verified = st.checkbox("I verified the selected activity and both dates",
                                key="eva_verify_%s" % choice_key)
        confirm, skip = st.columns(2)
        confirm_clicked = confirm.form_submit_button("Confirm and continue", type="primary")
        skip_clicked = skip.form_submit_button("Skip EVA setup for this run")
    if confirm_clicked:
        if not verified:
            st.error("Verify the activity and dates before continuing.")
        else:
            response = {
                "request_id": request["request_id"], "activity": selected,
                "confirmed_due_date": due.isoformat(), "eva_date": eva_date.isoformat(),
                "eva_date_source": request.get("eva_date_source", "user_confirmed"),
            }
            job.submit_eva_setup(response)
            st.rerun()
    if skip_clicked:
        job.submit_eva_setup({"request_id": request["request_id"], "skip": True})
        st.rerun()
    if st.button("Cancel attendance run", key="eva_activity_cancel_%s" % request["request_id"]):
        job.cancel()
        st.rerun()


def eva_status_section(job: AttendanceJob) -> None:
    statuses = job.eva_statuses()
    if statuses:
        st.caption("EVA attendance status")
        st.dataframe(statuses, hide_index=True, width="stretch", column_config={
            "activity_url": st.column_config.LinkColumn("Selected activity", display_text="Open activity"),
        })


def attendance_activity_section(job: AttendanceJob) -> None:
    diagnostics = job.attendance_activities()
    if not diagnostics:
        return
    st.subheader("Activity collection details")
    st.caption("Each row shows the activity link, results view, page and row counts, and any collection error.")
    st.dataframe(
        diagnostics, hide_index=True, width="stretch",
        column_config={
            "source_url": st.column_config.LinkColumn("Selected activity", display_text="Open source"),
            "final_url": st.column_config.LinkColumn("Results page", display_text="Open results"),
        },
    )


def job_section(job: AttendanceJob) -> None:
    """The form or the finish screen; drawn by the full page run."""
    phase = job.phase
    if job.cancelled and phase not in FINISHED_PHASES:
        return

    if phase == PHASE_AWAITING_PLAN:
        plan_form(job)
        return
    if phase == PHASE_AWAITING_EVA_SETUP:
        eva_setup_form(job)
        return

    if phase in FINISHED_PHASES:
        if phase == PHASE_SUCCEEDED:
            plan = job.plan
            if plan is None or not plan.course_urls:
                st.info("Nothing was processed: no courses were selected.")
            else:
                incomplete_eva = sum(
                    row.get("result") == "incomplete" for row in job.eva_statuses()
                )
                if incomplete_eva:
                    st.warning(
                        "Attendance run finished for %d course(s); EVA collection is incomplete "
                        "for %d course(s). Review the EVA status and retry attendance."
                        % (len(plan.course_urls), incomplete_eva),
                        icon=":material/warning:",
                    )
                else:
                    st.success("Attendance finished for %d course(s)." % len(plan.course_urls),
                               icon=":material/check_circle:")
        elif phase == PHASE_FAILED:
            st.error("Attendance failed: %s" % job.error, icon=":material/error:")
        elif phase == PHASE_CANCELLED:
            st.warning("Attendance was cancelled.")
        warnings_section(job)
        if st.button("Start a new run", key="attendance_reset", icon=":material/refresh:"):
            st.session_state.pop(JOB_KEY, None)
            st.rerun()


def _paused_since_text(since: float) -> str:
    started = DT.datetime.fromtimestamp(since, ZoneInfo("America/New_York"))
    return started.strftime("%I:%M %p").lstrip("0") + " ET"


def pause_controls(job: AttendanceJob) -> None:
    """Pause freezes the run before its next browser command so the instructor can look
    closer; Resume carries on. Offered only while the browser works on its own."""
    if job.paused:
        since = job.paused_since
        st.warning("Paused%s. The browser is frozen as you see it." % (
            " since " + _paused_since_text(since) if since else ""), icon=":material/pause_circle:")
        if since is not None and time.time() - since >= PAUSE_WARN_SECONDS:
            st.warning("Paused for over %d minutes. MyColleges may sign you out while "
                       "idle; if the run fails after resuming, start it again. A pause "
                       "resumes by itself after %d minutes."
                       % (PAUSE_WARN_SECONDS // 60, MAX_PAUSE_SECONDS // 60),
                       icon=":material/schedule:")
        st.button("Resume", key="attendance_resume", type="primary",
                  icon=":material/play_arrow:", on_click=job.resume)
    elif job.pausable:
        st.button("Pause", key="attendance_pause", icon=":material/pause:", on_click=job.pause)
        st.caption("Pause freezes the run so you can look closer. Other pages cannot "
                   "use the browser while it is paused.")


def progress_section(job: AttendanceJob) -> None:
    """Progress, the MFA number and Cancel while the run works; part of the live view."""
    phase = job.phase
    if job.cancelled and phase not in FINISHED_PHASES:
        st.info("Cancelling...", icon=":material/hourglass_top:")
        return
    if _needs_full_page(phase):
        return

    st.info(job.latest_progress() or "Starting...", icon=":material/progress_activity:")
    warnings_section(job)
    render_mfa_prompt(job.bridge)
    pause_controls(job)
    # Cancel is offered until attendance marking starts; after that the run finishes
    # so no course is left half-recorded.
    if phase == PHASE_STARTING and st.button("Cancel", key="attendance_cancel", icon=":material/close:"):
        job.cancel()
        st.rerun()


def _needs_polling(job: AttendanceJob, phase: str) -> bool:
    if phase in FINISHED_PHASES:
        return False
    return job.cancelled or phase != PHASE_AWAITING_PLAN


def logging_section() -> None:
    # Not a text_area: a keyed widget keeps its first value, so the box stayed empty.
    st.code(streamlit_handler.get_logs() or "No log lines yet.", language=None,
            height=400, wrap_lines=True)


def status_view() -> None:
    """Progress, the MFA number and Pause; refreshed on a timer while the run works."""
    job: AttendanceJob | None = st.session_state.get(JOB_KEY)
    if job is not None:
        # Redraw the whole page once when the form or finish screen is due, or when
        # the live viewer became available (the full page draws it).
        if job.phase != st.session_state.get(RENDERED_PHASE_KEY) and _needs_full_page(job.phase):
            st.rerun(scope="app")
        if job.viewer_url != st.session_state.get(RENDERED_VIEWER_KEY):
            st.rerun(scope="app")
        eva_status_section(job)
        attendance_activity_section(job)
        eva_section(job)
        progress_section(job)


def content_view(view: str) -> None:
    """The chosen view of the run (screenshot, tab snapshots or log); refreshed on a timer."""
    if view == VIEW_LOG:
        logging_section()
    elif view == VIEW_TABS:
        tab_snapshots_section()
    else:
        screenshot_section()


def _file_facts(path: str) -> str:
    stat = os.stat(path)
    modified = DT.datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M")
    return "%.1f KB, updated %s" % (stat.st_size / 1024, modified)


def reports_section() -> None:
    """Dry-run CSVs of entries still owed (ids and dates only), to view or download."""
    from cqc_cpcc.my_colleges import default_report_dir

    directory = default_report_dir()
    with st.expander("Missing-entry reports (saved by dry runs)"):
        st.caption("Folder: `%s`" % directory)
        names = sorted((name for name in os.listdir(directory) if name.endswith(".csv")),
                       reverse=True) if os.path.isdir(directory) else []
        if not names:
            st.caption("No reports yet. A dry run saves one per course with entries owed.")
            return
        for name in names:
            path = os.path.join(directory, name)
            name_col, button_col = st.columns([3, 1])
            name_col.markdown("`%s` · %s" % (name, _file_facts(path)))
            with open(path, "rb") as handle:
                button_col.download_button("Download", handle.read(), file_name=name,
                                           mime="text/csv", key="report_%s" % name)


# Hover help for the ledger tables: shown on each column header and in the ⓘ glossary.
LEDGER_GLOSSARY = {
    "term": "Semester and year the course belongs to.",
    "course_section": "MyColleges course section, e.g. CSC-134-N801.",
    "verified_through": "Latest date up to which every owed entry is verified. A normal "
                        "run looks back from about a week before this date.",
    "last_run_status": "complete = every owed entry verified; incomplete = something is "
                       "still owed or a check failed (the next run re-checks); dry_run = "
                       "checked only, nothing written.",
    "needs_full_recheck": "1 = MyColleges showed fewer dates than the ledger, so the next "
                          "run re-checks from the course start.",
    "updated_at": "When this row last changed.",
    "attend_date": "Class date the entries are for.",
    "expected": "Students BrightSpace showed activity for on this date (entries owed).",
    "verified": "Entries read back as Present after MyColleges reloaded the date.",
    "recorded": "Written this run but not yet confirmed by a reload.",
    "pending": "Owed but not written yet (for example, after a dry run).",
    "failed": "A write or the reload check did not show Present. Retried on the next run.",
    "not_selectable": "MyColleges did not offer this date; carried to the next date or "
                      "not recordable.",
    "student_id": "MyColleges student id (no names are stored).",
    "mycolleges_count": "Days present according to MyColleges' own per-student total.",
    "ledger_count": "Days the ledger has verified for the student.",
    "eva_date": "Census date: the last day to drop without a grade.",
    "phase": "before_eva = EVA not reached yet (at risk); past_eva = EVA passed with no "
             "verified Present mark through the cutoff (review qualifying activity).",
    "owed": "Entries on or before EVA that BrightSpace shows but MyColleges does not "
            "have yet. Above 0: re-run attendance first.",
    "checked_at": "When the check ran.",
    "outcome": "mycolleges_higher = MyColleges counts more days (it has entries the "
               "ledger has not verified yet); mycolleges_lower = entries went missing in "
               "MyColleges, so the next run re-checks from the course start.",
}


def _glossary_help() -> str:
    return "\n".join("- **%s**: %s" % (name, text) for name, text in LEDGER_GLOSSARY.items())


def _ledger_table(rows: list[dict]) -> None:
    """A ledger table whose column headers explain themselves on hover."""
    columns = rows[0].keys() if rows else []
    st.dataframe(
        rows, hide_index=True, width="stretch",
        column_config={name: st.column_config.Column(help=LEDGER_GLOSSARY[name])
                       for name in columns if name in LEDGER_GLOSSARY},
    )


def ledger_section() -> None:
    """What the local attendance ledger knows: per course, per date, by status.

    Ids and counts only; names are never stored. The ledger lives on this machine
    (``~/.cqc_cpcc/attendance.sqlite3``). Hosted deployments need a persistent volume
    mounted there or configured with ``CQC_ATTENDANCE_DB`` to preserve it on restart.
    """
    from cqc_cpcc.attendance_ledger import AttendanceLedger, default_db_path

    path = default_db_path()
    # Lazy: the database is opened only while this section is open (UX goals H-4).
    ledger_box = st.expander("Attendance ledger (what has been recorded and verified)",
                             on_change="rerun", key="attendance_ledger_open")
    with ledger_box:
        if not ledger_box.open:
            st.caption("Open to load the ledger.")
            return
        st.caption("Database: `%s`%s" % (
            path, " · " + _file_facts(path) if os.path.exists(path) else ""))
        st.markdown("**Glossary** ⓘ", help=_glossary_help())
        st.caption("Hover a column header for what it means.")
        try:
            if not os.path.exists(path):
                st.caption("No ledger yet. It is created by the first attendance run.")
                return
            ledger = AttendanceLedger()
        except Exception as error:  # noqa: BLE001 - the ledger view is optional
            st.caption("The ledger could not be opened (%s)." % type(error).__name__)
            return
        try:
            states = ledger.course_states()
            if states:
                st.markdown("**Courses**")
                _ledger_table(states)
            rows = ledger.report()
            if rows:
                st.markdown("**Entries per date** (expected = BrightSpace showed activity)")
                outstanding_only = st.checkbox("Only dates with entries still owed",
                                               value=False, key="ledger_outstanding_only")
                if outstanding_only:
                    rows = [r for r in rows if r["verified"] + r["not_selectable"] < r["expected"]]
                _ledger_table(rows)
            for state in states:
                eva_flags = ledger.latest_eva_flags(state["term"], state["course_section"])
                if eva_flags:
                    st.markdown("**No Present attendance (latest EVA check): %s**"
                                % state["course_section"])
                    _ledger_table(eva_flags)
                mismatches = ledger.latest_count_mismatches(state["term"], state["course_section"])
                if mismatches:
                    st.markdown("**Count cross-check differences: %s**" % state["course_section"])
                    _ledger_table(mismatches)
        finally:
            ledger.close()


def main():
    page_header("Take attendance", ":material/how_to_reg:",
                "Record attendance from BrightSpace activity in MyColleges and your tracker.")

    required_vars = [st.session_state.instructor_user_id, st.session_state.instructor_password]
    if not all(required_vars):
        st.write("Please visit the Settings page and enter the Instructor User ID and "
                 "Instructor Password to proceed.")
        return

    job: AttendanceJob | None = st.session_state.get(JOB_KEY)
    # Read once: the run moves on its own thread, and the live view compares against
    # this to know when the page must redraw.
    phase = job.phase if job is not None else None

    tracker_url = st.session_state.attendance_tracker_url or ""
    st.caption(("Attendance tracker: %s" % tracker_url if tracker_url else "No attendance tracker set")
               + " (change it in Settings).")

    if job is None:
        if st.button("Start attendance", type="primary", icon=":material/play_arrow:"):
            job = AttendanceJob(tracker_url=tracker_url or None)
            job.start()
            st.session_state[JOB_KEY] = job
            st.rerun()
    else:
        job_section(job)

    # Only the live view refreshes while the run works (signing in, or recording
    # attendance), so progress, screenshots, the MFA number and the log stay current
    # without redrawing the page. Waiting on the form needs no refresh.
    st.session_state[RENDERED_PHASE_KEY] = phase
    viewer_url = job.viewer_url if job is not None else None
    st.session_state[RENDERED_VIEWER_KEY] = viewer_url
    polling = job is not None and _needs_polling(job, phase)
    run_every = POLL_SECONDS if polling else None
    st.fragment(status_view, run_every=run_every)()

    # The picker and the live viewer sit on the full page, between the two polled
    # fragments, so the timer never redraws or reloads them.
    view = view_picker()
    if job is not None:
        # While the live view is open the run only snapshots on tab changes (it is cheaper);
        # in any other view every event keeps the screenshots fresh.
        job.live_view_open = view == VIEW_LIVE and bool(viewer_url)
    if view == VIEW_LIVE and viewer_url:
        viewer_frame(viewer_url)
    else:
        st.fragment(content_view, run_every=run_every)(view)

    st.subheader("Local attendance data (view only)", anchor=False)
    ledger_section()
    reports_section()
    if os.path.exists(LOGGING_FILENAME):
        on_download_click(st.empty(), LOGGING_FILENAME, "Download log",
                          os.path.basename(LOGGING_FILENAME))


if __name__ == '__main__':
    main()
