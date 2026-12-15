#  Copyright (c) 2026. Christopher Queen Consulting LLC (http://www.ChristopherQueenConsulting.com/)
"""The Take Attendance page asks the console's questions and shows the MFA number."""

import datetime as DT
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from cqc_cpcc.attendance_job import (
    PHASE_AWAITING_PLAN,
    PHASE_RUNNING,
    PHASE_STARTING,
    PHASE_SUCCEEDED,
    AttendanceJob,
)
from cqc_cpcc.run_plan import RunPlan
from cqc_cpcc.utilities.selenium_util import MfaChallenge

AppTest = pytest.importorskip("streamlit.testing.v1").AppTest

PAGE = str(
    Path(__file__).resolve().parents[2] / "src" / "cqc_streamlit_app" / "app_pages" / "take_attendance.py"
)

# The course timezone is America/New_York; a UTC runner's date is a day ahead of it
# from 00:00 UTC until 04:00 UTC (daylight time) or 05:00 UTC (standard time), i.e. the
# evening in Eastern time, so anchor on Eastern time like the code under test.
TODAY = DT.datetime.now(ZoneInfo("America/New_York")).replace(tzinfo=None)
COURSES = {
    "url-now": {"name": "CSC-151-N855: JAVA", "start_date": TODAY - DT.timedelta(days=10),
                "end_date": TODAY + DT.timedelta(days=60)},
    "url-old": {"name": "CSC-134-N801: C++", "start_date": TODAY - DT.timedelta(days=800),
                "end_date": TODAY - DT.timedelta(days=700)},
}


class FakeJob(AttendanceJob):
    """A job that never starts a thread; the test sets its phase."""

    def __init__(self, phase, tracker_url="https://tracker"):
        super().__init__(tracker_url=tracker_url)
        self._phase = phase
        self.course_information = dict(COURSES)

    def submit_plan(self, plan):
        self.plan = plan
        self._set_phase(PHASE_SUCCEEDED)


def _app(job=None):
    app = AppTest.from_file(PAGE, default_timeout=30)
    app.session_state["instructor_user_id"] = "instructor"
    app.session_state["instructor_password"] = "pw"
    app.session_state["attendance_tracker_url"] = "https://tracker"
    if job is not None:
        app.session_state["attendance_job"] = job
    return app


def _open_live(app):
    """Choose the Live browser view (the page opens on Tab snapshots)."""
    app.segmented_control(key="attendance_view").set_value("Live browser").run()


def _button(app, label):
    return next(button for button in app.button if button.label == label)


@pytest.mark.unit
class TestTakeAttendancePage:
    def test_idle_page_offers_three_views_and_a_start_button(self):
        app = _app()
        app.run()
        assert not app.exception, app.exception
        picker = app.segmented_control(key="attendance_view")
        assert picker.options == ["Live browser", "Tab snapshots", "Log"]
        assert picker.value == "Tab snapshots"  # the live view is the instructor's choice
        assert not app.tabs
        assert not app.text_area
        assert not app.code  # the log shows only in its own view
        assert _button(app, "Start attendance")

    def test_log_output_shows_new_lines_on_each_run(self):
        from cqc_streamlit_app.streamlit_logger import streamlit_handler

        app = _app()
        app.run()
        app.segmented_control(key="attendance_view").set_value("Log").run()
        streamlit_handler.logs.append("Opened CSC-151-N855 roster")
        app.run()
        assert not app.exception, app.exception
        assert len(app.code) == 1
        assert "Opened CSC-151-N855 roster" in app.code[0].value

    def test_running_job_refreshes_only_the_live_view(self):
        job = FakeJob(PHASE_STARTING)
        app = _app(job)
        app.run()
        assert not app.exception, app.exception
        assert app.session_state["attendance_rendered_phase"] == PHASE_STARTING
        assert any("Starting" in block.value for block in app.info)

    def test_eva_attendance_status_is_rendered_once(self):
        job = FakeJob(PHASE_SUCCEEDED)
        job.on_eva_status({
            "course_section": "CSC-134-N851",
            "activity": "Course Acceptance Agreement (EVA)",
            "due_date": "2026-10-26",
            "eva_cutoff": "2026-10-26",
            "result": "verified",
            "detail": "EVA collection and attendance write completed",
        })
        app = _app(job)

        app.run()

        assert not app.exception, app.exception
        assert [caption.value for caption in app.caption].count("EVA attendance status") == 1
        assert len(app.dataframe) == 1
        assert app.dataframe[0].value.iloc[0]["course_section"] == "CSC-134-N851"

    def test_incomplete_eva_is_visible_in_final_run_summary(self):
        job = FakeJob(PHASE_SUCCEEDED)
        job.plan = RunPlan(course_urls=["url-now"])
        job.on_eva_status({
            "course_section": "CSC-134-N851", "activity": "EVA assignment",
            "due_date": "2026-10-26", "eva_cutoff": "2026-10-26",
            "result": "incomplete", "detail": "EVA scan incomplete (stale_completion_rows)",
        })
        app = _app(job)
        app.run()
        assert not app.exception, app.exception
        assert any("EVA collection is incomplete" in item.value for item in app.warning)
        assert [caption.value for caption in app.caption].count("EVA attendance status") == 1

    def test_eva_confirmation_page_shows_date_verification_skip_and_cancel(self):
        job = FakeJob("awaiting_eva_setup")
        job._eva_setup_request = {
            "request_id": "r1", "course_name": "CSC-151-N855",
            "date_only": True, "eva_date": "2026-11-01",
            "eva_date_source": "estimated",
        }
        app = _app(job)
        app.run()
        assert not app.exception, app.exception
        assert any("Confirm the course EVA/census date" in item.label for item in app.date_input)
        assert any("I verified this course EVA/census date" == item.label for item in app.checkbox)
        assert _button(app, "Skip EVA setup for this run")
        assert _button(app, "Cancel attendance run")

    def test_warnings_stay_on_the_page_while_running_and_after(self):
        job = FakeJob(PHASE_STARTING)
        job.on_warning("Attendance is not working in MyColleges for CSC-134-N801")
        app = _app(job)
        app.run()
        assert any("CSC-134-N801" in w.value for w in app.warning)
        job._set_phase(PHASE_SUCCEEDED)
        app.run()
        assert not app.exception, app.exception
        assert any("CSC-134-N801" in w.value for w in app.warning)

    def test_students_without_attendance_pop_out_red_after_eva_and_yellow_before(self):
        from cqc_cpcc.eva_check import flag_no_attendance

        roster = [{"id": "4340773", "text": "Marr, Tyler R. 4340773"},
                  {"id": "4396124", "text": "Pulido, Ethan 4396124"}]
        eva = DT.date(2026, 8, 26)
        job = FakeJob(PHASE_STARTING)
        job.on_eva_flags("CSC-134-N801", flag_no_attendance(
            "CSC-134-N801", {"4340773": 0}, roster, eva, DT.date(2026, 10, 6)))
        job.on_eva_flags("CSC-151-N805", flag_no_attendance(
            "CSC-151-N805", {"4396124": 0}, roster, eva, DT.date(2026, 8, 20)))
        app = _app(job)
        app.run()
        assert not app.exception, app.exception
        assert any("Past EVA: no attendance recorded" in e.value for e in app.error)
        assert any("At risk before EVA" in w.value for w in app.warning)
        assert any("CSC-134-N801" in t.value for t in app.toast)
        assert any("Marr, Tyler R." in str(table.value.to_dict()) for table in app.dataframe)
        # The toast for a course pops once, not on every refresh.
        app.run()
        assert not any("CSC-134-N801" in t.value for t in app.toast)

    def test_local_data_shows_the_ledger_path_and_reports(self, tmp_path, monkeypatch):
        from cqc_cpcc.attendance_ledger import default_db_path

        report_dir = tmp_path / "reports"
        report_dir.mkdir()
        (report_dir / "missing_CSC-134-N801_20261005_102944.csv").write_text(
            "course_section,attend_date,student_id\n")
        monkeypatch.setenv("CQC_ATTENDANCE_REPORT_DIR", str(report_dir))
        app = _app()
        app.session_state["attendance_ledger_open"] = True  # the ledger loads only when open
        app.run()
        assert not app.exception, app.exception
        assert "Local attendance data (view only)" in [h.value for h in app.subheader]
        captions = [c.value for c in app.caption]
        assert any(default_db_path() in c for c in captions)
        assert any(str(report_dir) in c for c in captions)
        assert any("missing_CSC-134-N801" in block.value for block in app.markdown)

    def test_form_builds_the_plan_from_the_selections(self):
        job = FakeJob(PHASE_AWAITING_PLAN)
        app = _app(job)
        app.run()
        assert not app.exception, app.exception

        courses = app.multiselect[0]
        assert courses.label == "Courses to process"
        assert courses.value == ["url-now"]  # active course pre-selected
        # No start-date question any more: the ledger decides per course.
        assert not app.radio
        recheck = next(c for c in app.checkbox if c.key == "attendance_full_recheck")
        recheck.check().run()
        _button(app, "Continue").click().run()
        assert not app.exception, app.exception

        plan = job.plan
        assert plan.course_urls == ["url-now"]
        assert plan.full_recheck is True
        assert plan.write_attendance is True
        assert plan.process_withdrawals is True
        assert "Attendance finished for 1 course(s)" in app.success[0].value

    def test_removing_reenrolled_students_needs_a_real_tracker_write(self):
        job = FakeJob(PHASE_AWAITING_PLAN)
        app = _app(job)
        app.run()

        def box(key):
            return next(c for c in app.checkbox if c.key == key)

        remove = box("attendance_remove_reenrolled")
        assert remove.value is False
        if not box("attendance_write_tracker").value:
            assert remove.disabled
            box("attendance_write_tracker").check().run()
        assert not box("attendance_remove_reenrolled").disabled

        box("attendance_remove_reenrolled").check().run()
        _button(app, "Continue").click().run()
        assert not app.exception, app.exception
        assert job.plan.dry_run is False
        assert job.plan.remove_reenrolled is True

    def test_ledger_section_shows_counts_without_names(self):
        from cqc_cpcc.attendance_ledger import STATUS_VERIFIED, AttendanceLedger

        ledger = AttendanceLedger()  # conftest points this at a temp file
        ledger.set_status("Fall 2026", "CSC-134-N801", "1000001", DT.date(2026, 8, 19),
                          STATUS_VERIFIED)
        ledger.close()

        app = _app()
        app.session_state["attendance_ledger_open"] = True
        app.run()
        assert not app.exception, app.exception
        assert any("Attendance ledger" in e.label for e in app.expander)
        assert len(app.dataframe) >= 1

    def test_ledger_tables_explain_their_columns(self):
        from cqc_cpcc.attendance_ledger import STATUS_FAILED, AttendanceLedger

        ledger = AttendanceLedger()
        ledger.set_status("Fall 2026", "CSC-134-N801", "1000001", DT.date(2026, 8, 17),
                          STATUS_FAILED, "not Present after reload")
        ledger.close()
        app = _app()
        app.session_state["attendance_ledger_open"] = True
        app.run()
        assert not app.exception, app.exception
        assert any(block.value == "**Glossary** ⓘ" and "failed" in (block.help or "")
                   for block in app.markdown)
        # Hover help on the "failed" column header of the per-date table.
        assert any('"failed": {"help"' in table.proto.columns for table in app.dataframe)

    def test_mfa_number_is_shown_while_signing_in(self):
        job = FakeJob(PHASE_STARTING)
        job.bridge.on_challenge(MfaChallenge(context="microsoft", number="47"))
        # The page polls while signing in; finish the job during the first
        # render so the test sees one frame instead of looping.
        app = _app(job)
        original = job.latest_progress

        def progress_then_finish():
            job._set_phase(PHASE_SUCCEEDED)
            return original()

        job.latest_progress = progress_then_finish
        app.run()
        assert not app.exception, app.exception
        assert any("47" in block.value for block in app.markdown)
        assert any("Two-factor approval needed" in h.value for h in app.subheader)


@pytest.mark.unit
class TestScreenshotSection:
    """A stock photo holds the spot until browser screenshots replace it."""

    def test_placeholder_until_the_first_screenshot(self, monkeypatch):
        from cqc_streamlit_app import pexels_helper

        photo = type("Photo", (), {"original": "https://images.example/landscape.jpg"})()
        monkeypatch.setattr(pexels_helper, "get_photo", lambda query: photo)
        app = _app()
        app.run()
        _open_live(app)
        assert not app.exception, app.exception
        assert app.get("image")[0].proto.imgs[0].url == photo.original

    def test_screenshot_replaces_the_placeholder(self, monkeypatch):
        import base64

        from cqc_streamlit_app import pexels_helper

        monkeypatch.setattr(pexels_helper, "get_photo",
                            lambda query: pytest.fail("placeholder not needed"))
        job = FakeJob(PHASE_AWAITING_PLAN)
        png = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
        )
        job._store_screenshot(base64.b64encode(png).decode())
        app = _app(job)
        app.run()
        _open_live(app)
        assert not app.exception, app.exception
        url = app.get("image")[0].proto.imgs[0].url
        assert "landscape" not in url
        # Inline, so no media-file URL can expire before the browser fetches it.
        assert url.startswith("data:image/png;base64,")

    def test_each_open_browser_tab_gets_its_own_view(self, monkeypatch):
        import base64

        from cqc_streamlit_app import pexels_helper

        monkeypatch.setattr(pexels_helper, "get_photo",
                            lambda query: pytest.fail("placeholder not needed"))
        png = base64.b64encode(base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
        )).decode()
        job = FakeJob(PHASE_AWAITING_PLAN)
        job._store_screenshot(png, "faculty", "Faculty", ["faculty"])
        job._store_screenshot(png, "course", "Section Details for a long course title here",
                              ["faculty", "course"])
        app = _app(job)
        app.run()
        app.segmented_control(key="attendance_view").set_value("Tab snapshots").run()
        assert not app.exception, app.exception
        picker = app.segmented_control(key="attendance_snapshot_tab")
        # The title is a caption, never part of the label: a title changes as a page
        # loads, and a changing label would reset the picked tab.
        assert picker.options == ["Tab 1", "Tab 2"]
        assert picker.value == "Tab 1"
        assert len(app.get("image")) == 1
        assert any(c.value == "Faculty" for c in app.caption)
        picker.set_value("Tab 2").run()
        assert any(c.value == "Section Details for a long course title here · the run is using this tab"
                   for c in app.caption)

    def test_no_pexels_key_shows_a_caption_instead(self, monkeypatch):
        from cqc_streamlit_app import pexels_helper

        monkeypatch.delenv("PEXELS_API_KEY", raising=False)
        monkeypatch.setattr(pexels_helper, "_api", None)
        app = _app()
        app.run()
        _open_live(app)
        assert not app.exception, app.exception
        assert any("Screenshots of the browser appear here" in c.value for c in app.caption)



@pytest.mark.unit
class TestDesignPieceU5:
    """UX goals for Take attendance: lazy ledger, tracker URL from Settings, remembered courses."""

    def test_collapsed_ledger_does_not_open_the_database(self, monkeypatch):
        from cqc_cpcc import attendance_ledger

        opened = []
        monkeypatch.setattr(attendance_ledger.AttendanceLedger, "__init__",
                            lambda self, *a, **k: opened.append(1) or None)
        open(attendance_ledger.default_db_path(), "w").close()
        app = _app()
        app.run()
        assert not app.exception, app.exception
        assert opened == []

    def test_tracker_url_comes_from_settings_not_a_page_input(self):
        app = _app()
        app.run()
        assert not app.text_input
        assert any("https://tracker" in c.value and "Settings" in c.value for c in app.caption)

    def test_last_run_courses_are_remembered(self):
        from cqc_streamlit_app import app_settings

        job = FakeJob(PHASE_AWAITING_PLAN)
        app = _app(job)
        app.run()
        app.multiselect[0].set_value(["url-now", "url-old"])
        app.toggle[0].set_value(True).run()  # show other terms so url-old is offered
        app.multiselect[0].set_value(["url-now", "url-old"]).run()
        _button(app, "Continue").click().run()
        assert app_settings.load_settings().last_attendance_courses == ["url-now", "url-old"]


@pytest.mark.unit
class TestAttendanceRecoveryControls:
    def test_custom_start_date_reaches_run_plan(self):
        job = FakeJob(PHASE_AWAITING_PLAN)
        app = _app(job).run()
        next(box for box in app.checkbox if box.key == "attendance_custom_start").check().run()
        start = (TODAY - DT.timedelta(days=5)).date()
        next(field for field in app.date_input if field.key == "attendance_start_date").set_value(start).run()
        _button(app, "Continue").click().run()
        assert not app.exception, app.exception
        assert job.plan.attendance_start == start
        assert job.plan.attendance_end == TODAY.date()

    def test_custom_range_end_reaches_run_plan(self):
        job = FakeJob(PHASE_AWAITING_PLAN)
        app = _app(job).run()
        next(box for box in app.checkbox if box.key == "attendance_custom_start").check().run()
        end = (TODAY - DT.timedelta(days=2)).date()
        next(field for field in app.date_input if field.key == "attendance_end_date").set_value(end).run()
        _button(app, "Continue").click().run()
        assert not app.exception, app.exception
        assert job.plan.attendance_end == end

    def test_management_does_not_open_storage_until_requested(self, monkeypatch):
        def forbidden_open(*args, **kwargs):
            raise AssertionError("Unopened management must not read attendance storage")

        monkeypatch.setattr("cqc_cpcc.attendance_ledger.AttendanceLedger", forbidden_open)
        app = _app(FakeJob(PHASE_AWAITING_PLAN)).run()
        assert not app.exception, app.exception
        assert not any("could not be updated" in error.value for error in app.error)

    def test_management_is_unavailable_while_attendance_runs(self):
        app = _app(FakeJob(PHASE_STARTING)).run()
        assert not app.exception, app.exception
        assert "attendance_manage_eva" not in [box.key for box in app.checkbox]
        assert not any(button.label == "Reset EVA results" for button in app.button)

    @pytest.mark.parametrize("label,detach", [
        ("Change assignment", True), ("Detach assignment", True), ("Reset EVA results", False),
    ])
    def test_management_resets_selected_config_and_preserves_review_across_sessions(self, label, detach):
        from cqc_cpcc.attendance_ledger import STATUS_VERIFIED, AttendanceLedger

        config = {
            "term": "Fall 2026", "course_section": "CSC-151-N855", "brightspace_course_id": "course-fixture",
            "activity_type": "assignment", "activity_id": "activity-fixture", "activity_url": "https://example.test/activity",
            # An EVA date still ahead: past it, these controls are disabled.
            "title": "Acceptance agreement", "confirmed_due_date": "2999-10-26", "observed_due_date": "2999-10-26",
            "eva_date": "2999-10-26", "observed_eva_date": "2999-10-26", "eva_date_source": "user_confirmed",
        }
        ledger = AttendanceLedger()
        ledger.save_eva_activity(config)
        ledger.record_eva_completion("Fall 2026", "CSC-151-N855", "student-fixture", "2026-10-25", "activity-fixture")
        ledger.set_status("Fall 2026", "CSC-151-N855", "student-fixture", "2026-10-25", STATUS_VERIFIED)
        ledger.close()

        app = _app(FakeJob(PHASE_AWAITING_PLAN)).run()
        next(box for box in app.checkbox if box.key == "attendance_manage_eva").check().run()
        assert not app.exception, app.exception
        assert any("Acceptance agreement" in text.value for text in app.markdown)
        _button(app, label).click().run()
        assert not app.exception, app.exception
        ledger = AttendanceLedger()
        try:
            saved = ledger.eva_activity("Fall 2026", "CSC-151-N855", "course-fixture")
            assert bool(saved["activity_id"]) is not detach
            assert saved["eva_date"] == "2999-10-26"
        finally:
            ledger.close()

        # A new browser session must still show the unresolved recorded attendance.
        new_app = _app(FakeJob(PHASE_AWAITING_PLAN)).run()
        next(box for box in new_app.checkbox if box.key == "attendance_manage_eva").check().run()
        assert not new_app.exception, new_app.exception
        assert any("does not remove recorded attendance" in warning.value for warning in new_app.warning)
        assert any("student-fixture" in str(table.value.to_dict()) for table in new_app.dataframe)

    def test_storage_failure_is_visible_without_crashing_the_plan(self, monkeypatch, tmp_path):
        path = tmp_path / "attendance.sqlite3"
        path.write_bytes(b"not a sqlite database")
        monkeypatch.setenv("CQC_ATTENDANCE_DB", str(path))
        app = _app(FakeJob(PHASE_AWAITING_PLAN)).run()
        next(box for box in app.checkbox if box.key == "attendance_manage_eva").check().run()
        assert not app.exception, app.exception
        assert any("could not be updated" in error.value for error in app.error)
        assert _button(app, "Continue")

    def test_rerun_selects_hidden_course_preserves_selection_and_write_options(self):
        from cqc_cpcc.attendance_ledger import AttendanceLedger
        from cqc_cpcc.utilities.date import term_for_date

        job = FakeJob(PHASE_AWAITING_PLAN)
        old = job.course_information["url-old"]
        ledger = AttendanceLedger()
        ledger.save_eva_activity({
            "term": " ".join(term_for_date(old["start_date"])), "course_section": "CSC-134-N801",
            "brightspace_course_id": "course-fixture", "activity_type": "assignment",
            "activity_id": "activity-fixture", "activity_url": "https://example.test/activity",
            # An EVA date still ahead: past it, Re-run EVA is disabled.
            "title": "Acceptance agreement", "confirmed_due_date": "2999-10-26",
            "eva_date": "2999-10-26", "eva_date_source": "user_confirmed",
        })
        ledger.close()
        app = _app(job).run()
        assert app.multiselect[0].value == ["url-now"]
        next(box for box in app.checkbox if box.key == "attendance_write").uncheck().run()
        next(box for box in app.checkbox if box.key == "attendance_manage_eva").check().run()
        _button(app, "Re-run EVA").click().run()
        assert not app.exception, app.exception
        assert set(app.multiselect[0].value) == {"url-now", "url-old"}
        assert app.toggle[0].value is True
        assert any("was selected for a fresh EVA run" in item.value for item in app.info)
        _button(app, "Continue").click().run()
        assert not app.exception, app.exception
        assert set(job.plan.course_urls) == {"url-now", "url-old"}
        assert job.plan.write_attendance is False

    def test_rerun_unavailable_for_saved_course_outside_signed_in_list(self):
        from cqc_cpcc.attendance_ledger import AttendanceLedger

        ledger = AttendanceLedger()
        ledger.save_eva_activity({
            "term": "Fall 2020", "course_section": "CSC-151-N855",
            "brightspace_course_id": "course-fixture", "activity_type": "assignment",
            "activity_id": "activity-fixture", "activity_url": "https://example.test/activity",
            "title": "Acceptance agreement", "confirmed_due_date": "2999-10-26",
            "eva_date": "2999-10-26", "eva_date_source": "user_confirmed",
        })
        ledger.close()
        app = _app(FakeJob(PHASE_AWAITING_PLAN)).run()
        next(box for box in app.checkbox if box.key == "attendance_manage_eva").check().run()
        assert not app.exception, app.exception
        assert _button(app, "Re-run EVA").disabled is True

    def test_rerun_disabled_once_the_eva_date_has_passed(self):
        from cqc_cpcc.attendance_ledger import AttendanceLedger
        from cqc_cpcc.utilities.date import term_for_date

        job = FakeJob(PHASE_AWAITING_PLAN)
        old = job.course_information["url-old"]
        ledger = AttendanceLedger()
        ledger.save_eva_activity({
            "term": " ".join(term_for_date(old["start_date"])), "course_section": "CSC-134-N801",
            "brightspace_course_id": "course-fixture", "activity_type": "assignment",
            "activity_id": "activity-fixture", "activity_url": "https://example.test/activity",
            "title": "Acceptance agreement", "confirmed_due_date": "2024-10-26",
            "eva_date": "2024-10-26", "eva_date_source": "user_confirmed",
        })
        ledger.close()
        app = _app(job).run()
        next(box for box in app.checkbox if box.key == "attendance_manage_eva").check().run()
        assert not app.exception, app.exception
        for label in ("Re-run EVA", "Change assignment", "Detach assignment", "Reset EVA results"):
            assert _button(app, label).disabled is True, label
        assert any("runs skip the EVA activity" in item.value for item in app.caption)


@pytest.mark.unit
class TestPauseControls:
    """Pause freezes the run so the instructor can look closer; Resume carries on."""

    def test_pause_is_offered_while_the_run_works(self):
        app = _app(FakeJob(PHASE_RUNNING))
        app.run()
        assert not app.exception, app.exception
        assert _button(app, "Pause")
        assert any("Other pages cannot use the browser while it is paused" in c.value
                   for c in app.caption)

    def test_pause_is_hidden_while_the_plan_form_waits(self):
        app = _app(FakeJob(PHASE_AWAITING_PLAN))
        app.run()
        assert not app.exception, app.exception
        assert not [b for b in app.button if b.label in ("Pause", "Resume")]

    def test_pause_is_hidden_while_the_mfa_number_waits(self):
        job = FakeJob(PHASE_RUNNING)
        job.bridge.on_challenge(MfaChallenge(context="microsoft", number="47"))
        app = _app(job)
        app.run()
        assert not app.exception, app.exception
        assert not [b for b in app.button if b.label in ("Pause", "Resume")]

    def test_pause_then_resume_through_the_page(self):
        job = FakeJob(PHASE_RUNNING)
        app = _app(job)
        app.run()

        _button(app, "Pause").click().run()
        assert not app.exception, app.exception
        assert job.paused
        assert not [b for b in app.button if b.label == "Pause"]
        assert any("Paused since" in w.value and " ET" in w.value for w in app.warning)

        _button(app, "Resume").click().run()
        assert not app.exception, app.exception
        assert not job.paused
        assert _button(app, "Pause")

    def test_a_long_pause_warns_that_mycolleges_may_sign_out(self):
        job = FakeJob(PHASE_RUNNING)
        job.pause()
        job._gate._paused_since -= 16 * 60
        app = _app(job)
        app.run()
        assert not app.exception, app.exception
        assert any("over 15 minutes" in w.value and "resumes by itself after 30 minutes" in w.value
                   for w in app.warning)

    def test_a_short_pause_does_not_warn(self):
        job = FakeJob(PHASE_RUNNING)
        job.pause()
        app = _app(job)
        app.run()
        assert not any("over 15 minutes" in w.value for w in app.warning)


@pytest.mark.unit
class TestViews:
    """The view choice is a keyed widget: refreshes and tab-title changes never reset it."""

    PNG = ("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")

    def _two_tabs(self, job, second_title="Section Details"):
        job._store_screenshot(self.PNG, "faculty", "Faculty", ["faculty"])
        job._store_screenshot(self.PNG, "course", second_title, ["faculty", "course"])

    def test_view_and_tab_choice_survive_reruns_and_title_changes(self, monkeypatch):
        from cqc_streamlit_app import pexels_helper

        monkeypatch.setattr(pexels_helper, "get_photo", lambda query: pytest.fail("not needed"))
        job = FakeJob(PHASE_RUNNING)
        self._two_tabs(job)
        app = _app(job)
        app.run()
        app.segmented_control(key="attendance_view").set_value("Tab snapshots").run()
        app.segmented_control(key="attendance_snapshot_tab").set_value("Tab 2").run()

        # Pages retitle as they load; the run keeps working.
        self._two_tabs(job, second_title="Section Details for CSC-151-N855: Introduction to Java")
        app.run()
        job._store_screenshot(self.PNG, "course", "Loading...", ["faculty", "course"])
        app.run()

        assert not app.exception, app.exception
        assert app.segmented_control(key="attendance_view").value == "Tab snapshots"
        assert app.segmented_control(key="attendance_snapshot_tab").value == "Tab 2"
        assert any(c.value.startswith("Loading...") for c in app.caption)

    def test_a_closed_tab_does_not_break_the_tab_picker(self, monkeypatch):
        job = FakeJob(PHASE_RUNNING)
        self._two_tabs(job)
        app = _app(job)
        app.run()
        app.segmented_control(key="attendance_view").set_value("Tab snapshots").run()
        app.segmented_control(key="attendance_snapshot_tab").set_value("Tab 2").run()

        job._store_screenshot(self.PNG, "faculty", "Faculty", ["faculty"])  # tab 2 closed
        app.run()

        assert not app.exception, app.exception
        assert app.segmented_control(key="attendance_snapshot_tab").options == ["Tab 1"]
        assert app.segmented_control(key="attendance_snapshot_tab").value == "Tab 1"

    def test_clearing_the_view_falls_back_to_the_live_view(self):
        app = _app()
        app.run()
        app.segmented_control(key="attendance_view").set_value(None).run()
        assert not app.exception, app.exception

    def test_live_viewer_is_embedded_with_the_view_only_url(self):
        url = "http://localhost:17900/?autoconnect=1&view_only=true&resize=scale&password=secret"
        job = FakeJob(PHASE_RUNNING)
        job.viewer_url = url
        app = _app(job)
        app.run()
        assert not app.get("iframe"), "the live view opens only when the instructor asks for it"
        _open_live(app)
        assert not app.exception, app.exception
        frames = app.get("iframe")
        assert len(frames) == 1
        assert frames[0].proto.src == url
        assert "view_only=true" in frames[0].proto.src

    def test_screenshots_stand_in_when_there_is_no_live_viewer(self, monkeypatch):
        from cqc_streamlit_app import pexels_helper

        monkeypatch.setattr(pexels_helper, "get_photo", lambda query: pytest.fail("not needed"))
        job = FakeJob(PHASE_RUNNING)
        job._store_screenshot(self.PNG)
        app = _app(job)
        app.run()
        _open_live(app)
        assert not app.exception, app.exception
        assert not app.get("iframe")
        assert len(app.get("image")) == 1

    def test_other_views_show_without_the_viewer_reloading_the_log(self):
        job = FakeJob(PHASE_RUNNING)
        job.viewer_url = "http://localhost:17900/?view_only=true"
        app = _app(job)
        app.run()
        app.segmented_control(key="attendance_view").set_value("Log").run()
        assert not app.exception, app.exception
        assert not app.get("iframe")
        assert len(app.code) == 1

    def test_the_status_view_asks_for_a_full_redraw_when_the_viewer_appears(self):
        job = FakeJob(PHASE_RUNNING)
        app = _app(job)
        app.run()
        _open_live(app)
        assert app.session_state["attendance_rendered_viewer"] is None
        job.viewer_url = "http://localhost:17900/?view_only=true"
        app.run()
        assert not app.exception, app.exception
        assert app.session_state["attendance_rendered_viewer"] == job.viewer_url
        assert len(app.get("iframe")) == 1


@pytest.mark.unit
class TestLiveViewOpenFlag:
    """The page tells the run whether the live viewer is on screen, so screenshots narrow
    to tab changes only then and keep the Tab snapshots view fresh otherwise."""

    URL = "http://localhost:17900/?view_only=true"

    def test_default_view_leaves_the_flag_off_even_with_a_viewer(self):
        job = FakeJob(PHASE_RUNNING)
        job.viewer_url = self.URL
        app = _app(job)
        app.run()
        assert not app.exception, app.exception
        assert job.live_view_open is False

    def test_opening_the_live_view_turns_the_flag_on_and_leaving_turns_it_off(self):
        job = FakeJob(PHASE_RUNNING)
        job.viewer_url = self.URL
        app = _app(job)
        app.run()

        _open_live(app)
        assert job.live_view_open is True

        app.segmented_control(key="attendance_view").set_value("Log").run()
        assert job.live_view_open is False

        app.segmented_control(key="attendance_view").set_value("Tab snapshots").run()
        assert job.live_view_open is False

    def test_without_a_viewer_the_flag_stays_off_in_the_live_view(self):
        job = FakeJob(PHASE_RUNNING)
        app = _app(job)
        app.run()
        _open_live(app)
        assert job.live_view_open is False

    def test_clearing_the_view_falls_back_to_tab_snapshots(self):
        app = _app()
        app.run()
        _open_live(app)
        app.segmented_control(key="attendance_view").set_value(None).run()
        assert not app.exception, app.exception
