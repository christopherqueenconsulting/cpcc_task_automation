"""Ledger-driven attendance marking in MyColleges.

The page is faked at the level of the small helpers (select a date, read the
roster, write/read a student's selects) so these tests pin the decisions: who is
owed an entry, what counts as verified, and when a course's run is complete.
"""

import datetime as DT
from unittest.mock import MagicMock, patch

import pytest
from selenium.common import TimeoutException

from cqc_cpcc.attendance_ledger import (
    RUN_COMPLETE,
    RUN_INCOMPLETE,
    STATUS_CARRIED,
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_VERIFIED,
    AttendanceLedger,
)
from cqc_cpcc.brightspace import EVACompletionResult
from cqc_cpcc.my_colleges import CourseContext, MyColleges
from cqc_cpcc.run_plan import RunPlan

TERM = "Fall 2026"
SECTION = "CSC-134-N801"
COURSE_START = DT.datetime(2026, 8, 17)
ROSTER = [
    {"id": "1000001", "text": "Adams, Ann 1000001 P P"},
    {"id": "1000002", "text": "Brown, Bob 1000002"},
    {"id": "1000003", "text": "Clark, Cid 1000003"},
]


class FakeAttendancePage:
    """Minimal MyColleges attendance page: a date selector and P values that
    may or may not survive a reload."""

    def __init__(self, unselectable=(), drops=(), already=(), refused=()):
        self.current = None
        # (date, id) whose save MyColleges refuses with its "Unable to update" alert.
        self.refused = set(refused)
        self.alert = False
        self.saved = set(already)  # (date, id) persisted on the server
        self.unselectable = set(unselectable)
        self.drops = set(drops)  # (date, id) whose write never saves
        self.writes = []

    def select(self, record_date, datepicker_avail):
        if record_date in self.unselectable:
            raise TimeoutException()
        self.current = record_date
        return datepicker_avail

    def mark(self, student_id):
        self.writes.append((self.current, student_id))
        if (self.current, student_id) in self.refused:
            self.alert = True
            return True  # the select still reads Present on the open page
        if (self.current, student_id) not in self.drops:
            self.saved.add((self.current, student_id))
        return True  # the open page always looks right; only a reload tells

    def read(self, student_id):
        return (self.current, student_id) in self.saved

    def take_alert(self):
        shown, self.alert = self.alert, False
        return shown


def _context(**kwargs):
    defaults = dict(
        course_url="https://course",
        course_name="%s: C++ Programming" % SECTION,
        course_start_date=COURSE_START,
        course_end_date=DT.datetime(2026, 12, 12),
        term_semester="Fall",
        term_year="2026",
        last_selectable_attendance_date=DT.date(2026, 12, 12),
        selectable_attendance_dates=[],
    )
    defaults.update(kwargs)
    return CourseContext(**defaults)


def _course(records, problems=(), window_end=DT.date(2026, 8, 30)):
    course = MagicMock()
    course.attendance_records = records
    course.eva_activity = None
    course.eva_activity_id = None
    course.eva_collection_result = None
    course.scrape_problems = list(problems)
    course.date_range_end = window_end
    course.collection_date = window_end + DT.timedelta(days=1)
    return course


@pytest.fixture
def ledger():
    led = AttendanceLedger(":memory:")
    yield led
    led.close()


def _my_colleges(page, ledger, totals=None):
    with patch("cqc_cpcc.my_colleges.get_driver_wait"):
        mc = MyColleges(MagicMock(), MagicMock(), ledger=ledger)
    mc._select_attendance_date = page.select
    mc._mark_present_by_id = page.mark
    mc._read_present_by_id = page.read
    mc._update_error_shown = page.take_alert
    mc._read_attendance_roster = lambda: ROSTER
    mc._read_attendance_totals = lambda: (dict(totals) if totals is not None else {
        row["id"]: sum(sid == row["id"] for _day, sid in page.saved) for row in ROSTER
    })
    return mc


@pytest.mark.unit
class TestMatchStudentId:
    """The roster is matched by Org Defined ID only; a name never picks a student."""

    def test_an_id_on_the_roster_matches(self):
        assert MyColleges._match_student_id("1000001", ROSTER) == "1000001"
        assert MyColleges._match_student_id(" 1000002 ", ROSTER) == "1000002"

    def test_an_id_not_on_the_roster_is_unmatched(self):
        assert MyColleges._match_student_id("9999999", ROSTER) is None

    def test_a_name_never_matches_even_when_its_words_are_on_the_roster(self):
        assert MyColleges._match_student_id("Ann Adams", ROSTER) is None
        assert MyColleges._match_student_id("Adams, Ann", ROSTER) is None

    def test_only_a_whole_id_matches_never_a_part_of_one(self):
        assert MyColleges._match_student_id("10000", ROSTER) is None
        assert MyColleges._match_student_id("100000100", ROSTER) is None
        assert MyColleges._match_student_id("", ROSTER) is None
        assert MyColleges._match_student_id(None, ROSTER) is None


@pytest.mark.unit
class TestMarkAttendanceForCourse:
    def _run(self, mc, ledger, records, write=True):
        return mc._mark_attendance_for_course(
            _context(), _course(records), ledger=ledger, term=TERM, section=SECTION,
            write=write,
        )

    def test_everything_written_is_verified_after_reload(self, ledger):
        page = FakeAttendancePage()
        mc = _my_colleges(page, ledger)
        outcome = self._run(mc, ledger, {
            "08-19-2026": ["1000001", "1000002"], "08-20-2026": ["1000003"],
        })
        assert (outcome.expected, outcome.verified, outcome.failed) == (3, 3, 0)
        assert ledger.outstanding(TERM, SECTION) == []

    def test_bounded_range_leaves_outside_records_and_ledger_debt_untouched(self, ledger):
        old_day, selected_day = DT.date(2026, 10, 19), DT.date(2026, 10, 25)
        ledger.upsert_expected(TERM, SECTION, "1000001", old_day)
        course = _course({"10-19-2026": ["1000001"], "10-25-2026": ["1000002"]},
                         window_end=DT.date(2026, 10, 27))
        course.attendance_start_bound = DT.date(2026, 10, 20)
        page = FakeAttendancePage()
        mc = _my_colleges(page, ledger)

        outcome = mc._mark_attendance_for_course(
            _context(), course, ledger=ledger, term=TERM, section=SECTION,
        )

        assert page.writes == [(selected_day, "1000002")]
        assert ledger.get_status(TERM, SECTION, "1000001", old_day) == STATUS_PENDING
        assert outcome.expected == 1

    def test_bounded_range_does_not_carry_unselectable_date_past_its_end(self, ledger):
        day, outside_day = DT.date(2026, 10, 25), DT.date(2026, 10, 26)
        course = _course({"10-25-2026": ["1000001"]}, window_end=day)
        course.attendance_start_bound = DT.date(2026, 10, 20)
        page = FakeAttendancePage(unselectable={day})
        mc = _my_colleges(page, ledger)

        mc._mark_attendance_for_course(
            _context(last_selectable_attendance_date=outside_day), course,
            ledger=ledger, term=TERM, section=SECTION,
        )

        assert page.writes == []
        assert ledger.get_status(TERM, SECTION, "1000001", day) == STATUS_PENDING
        assert ledger.get_status(TERM, SECTION, "1000001", outside_day) is None

    def test_automatic_run_does_not_carry_attendance_past_course_collection_end(self, ledger):
        day, outside_day = DT.date(2026, 10, 25), DT.date(2026, 10, 26)
        course = _course({"10-25-2026": ["1000001"]}, window_end=day)
        page = FakeAttendancePage(unselectable={day})
        mc = _my_colleges(page, ledger)

        mc._mark_attendance_for_course(
            _context(last_selectable_attendance_date=outside_day), course,
            ledger=ledger, term=TERM, section=SECTION,
        )

        assert page.writes == []
        assert ledger.get_status(TERM, SECTION, "1000001", day) == STATUS_PENDING
        assert ledger.get_status(TERM, SECTION, "1000001", outside_day) is None

    def test_automatic_run_leaves_existing_future_ledger_debt_pending(self, ledger):
        collection_end = DT.date(2026, 10, 25)
        future_day = collection_end + DT.timedelta(days=1)
        ledger.upsert_expected(TERM, SECTION, "1000001", future_day)
        course = _course({}, window_end=collection_end)
        page = FakeAttendancePage()
        mc = _my_colleges(page, ledger)

        mc._mark_attendance_for_course(
            _context(last_selectable_attendance_date=future_day), course,
            ledger=ledger, term=TERM, section=SECTION,
        )

        assert page.writes == []
        assert ledger.get_status(TERM, SECTION, "1000001", future_day) == STATUS_PENDING

    def test_complete_eva_batch_is_exact_date_and_unmatched_scan_writes_no_eva(self, ledger):
        page = FakeAttendancePage()
        mc = _my_colleges(page, ledger)
        course = _course({"08-20-2026": ["1000001"]})
        course.eva_activity_id = "eva-1"
        course.eva_collection_result = EVACompletionResult(
            "complete", {"08-19-2026": ["1000001"]}, pages_read=2, rows_read=1,
        )
        course.eva_attendance_records = course.eva_collection_result.records
        outcome = mc._mark_attendance_for_course(
            _context(), course, ledger=ledger, term=TERM, section=SECTION, write=False,
        )
        exact = next(entry for entry in ledger.outstanding(TERM, SECTION)
                     if entry.attend_date == DT.date(2026, 8, 19))
        assert exact.exact_date is True
        assert outcome.eva_unmatched == 0

        unmatched = _course({"08-21-2026": ["1000002"]})
        unmatched.eva_activity_id = "eva-1"
        unmatched.eva_collection_result = EVACompletionResult(
            "complete", {"08-18-2026": ["1000001", "9999999"]}, pages_read=1, rows_read=2,
        )
        unmatched.eva_attendance_records = unmatched.eva_collection_result.records
        outcome = mc._mark_attendance_for_course(
            _context(), unmatched, ledger=ledger, term=TERM, section=SECTION, write=False,
        )
        assert outcome.eva_unmatched == 1
        assert ledger._conn.execute(
            "SELECT COUNT(*) FROM attendance_evidence WHERE attend_date='2026-08-18'"
        ).fetchone()[0] == 0
        assert ledger.get_status(TERM, SECTION, "1000002", DT.date(2026, 8, 21)) == STATUS_PENDING

    def test_incomplete_eva_is_ignored_while_regular_attendance_continues(self, ledger):
        page = FakeAttendancePage()
        mc = _my_colleges(page, ledger)
        course = _course({"08-20-2026": ["1000001"]})
        course.eva_activity_id = "eva-1"
        course.eva_collection_result = EVACompletionResult(
            "incomplete", {}, pages_read=1, rows_read=2, error_code="pagination_transition_unverified",
        )
        # Guard against a future reader accidentally exposing staged partial rows.
        course.eva_attendance_records = {"08-19-2026": ["1000002"]}
        outcome = mc._mark_attendance_for_course(
            _context(), course, ledger=ledger, term=TERM, section=SECTION, write=True,
        )
        assert outcome.verified == 1
        assert page.writes == [(DT.date(2026, 8, 20), "1000001")]
        assert ledger._conn.execute(
            "SELECT COUNT(*) FROM attendance_evidence WHERE source_type='eva'"
        ).fetchone()[0] == 0

    def test_eva_persistence_failure_stops_before_any_sis_write(self, ledger):
        page = FakeAttendancePage()
        mc = _my_colleges(page, ledger)
        course = _course({})
        course.eva_activity_id = "eva-1"
        course.eva_collection_result = EVACompletionResult(
            "complete", {"08-19-2026": ["1000001"]}, pages_read=1, rows_read=1,
        )
        course.eva_attendance_records = course.eva_collection_result.records
        ledger.record_eva_expected_batch = MagicMock(side_effect=OSError("disk full"))
        with pytest.raises(RuntimeError, match="refusing SIS writes"):
            mc._mark_attendance_for_course(
                _context(), course, ledger=ledger, term=TERM, section=SECTION, write=True,
            )
        assert page.writes == []

    def test_complete_eva_rows_without_activity_identity_stop_before_sis_write(self, ledger):
        page = FakeAttendancePage()
        mc = _my_colleges(page, ledger)
        course = _course({})
        course.eva_activity_id = None
        course.eva_collection_result = EVACompletionResult(
            "complete", {"08-19-2026": ["1000001"]}, pages_read=1, rows_read=1,
        )
        course.eva_attendance_records = course.eva_collection_result.records

        with pytest.raises(RuntimeError, match="no confirmed activity identity"):
            mc._mark_attendance_for_course(
                _context(), course, ledger=ledger, term=TERM, section=SECTION, write=True,
            )

        assert page.writes == []
        assert ledger.outstanding(TERM, SECTION) == []

    def test_a_write_that_does_not_survive_reload_is_failed(self, ledger):
        """The census bug: the page showed Present, MyColleges never kept it."""
        page = FakeAttendancePage(drops={(DT.date(2026, 8, 19), "1000002")})
        mc = _my_colleges(page, ledger)
        outcome = self._run(mc, ledger, {"08-19-2026": ["1000001", "1000002"]})
        assert outcome.failed == 1
        assert ledger.get_status(TERM, SECTION, "1000002", "2026-08-19") == STATUS_FAILED

    def test_failed_entries_from_earlier_runs_are_retried(self, ledger):
        ledger.set_status(TERM, SECTION, "1000003", DT.date(2026, 8, 19), STATUS_FAILED)
        page = FakeAttendancePage()
        mc = _my_colleges(page, ledger)
        # This run's BrightSpace window no longer contains 08-19 at all.
        self._run(mc, ledger, {"08-29-2026": ["1000001"]})
        assert (DT.date(2026, 8, 19), "1000003") in page.writes
        assert ledger.get_status(TERM, SECTION, "1000003", "2026-08-19") == STATUS_VERIFIED

    def test_verified_entries_are_not_rewritten(self, ledger):
        ledger.set_status(TERM, SECTION, "1000001", DT.date(2026, 8, 19), STATUS_VERIFIED)
        page = FakeAttendancePage()
        mc = _my_colleges(page, ledger)
        self._run(mc, ledger, {"08-19-2026": ["1000001"]})
        assert page.writes == []

    def test_dates_are_written_oldest_first(self, ledger):
        page = FakeAttendancePage()
        mc = _my_colleges(page, ledger)
        self._run(mc, ledger, {"08-21-2026": ["1000001"], "08-19-2026": ["1000002"]})
        assert [d for d, _ in page.writes] == [DT.date(2026, 8, 19), DT.date(2026, 8, 21)]

    def test_unmatched_entries_are_reported_not_written(self, ledger, caplog):
        page = FakeAttendancePage()
        mc = _my_colleges(page, ledger)
        with caplog.at_level("INFO"):
            outcome = self._run(mc, ledger, {"08-19-2026": ["9999999"]})
        assert len(outcome.unmatched) == 1
        assert "9999999" not in str(outcome.unmatched)  # an app alias, never the id
        assert "9999999" not in caplog.text
        assert page.writes == []

    def test_a_name_in_the_records_is_never_matched_to_a_roster_row(self, ledger):
        page = FakeAttendancePage()
        mc = _my_colleges(page, ledger)
        outcome = self._run(mc, ledger, {"08-19-2026": ["Ann Adams"]})  # roster row: "Adams, Ann 1000001"
        assert len(outcome.unmatched) == 1 and page.writes == []

    def test_unselectable_date_carries_to_next_day(self, ledger):
        page = FakeAttendancePage(unselectable={DT.date(2026, 8, 22)})
        mc = _my_colleges(page, ledger)
        self._run(mc, ledger, {"08-22-2026": ["1000001"]})
        assert ledger.get_status(TERM, SECTION, "1000001", "2026-08-22") == STATUS_CARRIED
        assert ledger.get_status(TERM, SECTION, "1000001", "2026-08-23") == STATUS_VERIFIED

    def test_dry_run_writes_nothing_and_reports_missing(self, ledger):
        page = FakeAttendancePage(already={(DT.date(2026, 8, 19), "1000001")})
        mc = _my_colleges(page, ledger)
        outcome = self._run(mc, ledger, {"08-19-2026": ["1000001", "1000002"]},
                            write=False)
        assert page.writes == []
        assert outcome.missing == [(DT.date(2026, 8, 19), "1000002")]
        # What is already in MyColleges is recorded as verified; the rest waits.
        assert ledger.get_status(TERM, SECTION, "1000001", "2026-08-19") == STATUS_VERIFIED
        assert ledger.get_status(TERM, SECTION, "1000002", "2026-08-19") == STATUS_PENDING


@pytest.mark.unit
class TestRecordCourseAttendance:
    RECORDS = {"08-19-2026": ["1000001"], "08-20-2026": ["1000001", "1000002"]}

    def _record(self, mc, ledger, course, plan=None):
        plan = plan or RunPlan()
        return mc._record_course_attendance(
            _context(), course, plan, ledger, TERM, SECTION, COURSE_START.date(),
        )

    def _state(self, ledger):
        states = ledger.course_states()
        return states[0] if states else None

    def test_clean_run_is_complete_and_advances_the_lookback(self, ledger):
        mc = _my_colleges(FakeAttendancePage(), ledger, totals={"1000001": 2, "1000002": 1})
        self._record(mc, ledger, _course(self.RECORDS))
        state = self._state(ledger)
        assert state["last_run_status"] == RUN_COMPLETE
        assert state["verified_through"] == "2026-08-30"
        assert ledger.lookback_start(TERM, SECTION, COURSE_START)[0] == DT.date(2026, 8, 24)

    def test_bounded_run_does_not_clear_an_existing_full_recheck_requirement(self, ledger):
        ledger.update_course_state(TERM, SECTION, run_status=RUN_INCOMPLETE,
                                   needs_full_recheck=True)
        course = _course(self.RECORDS)
        course.attendance_start_bound = DT.date(2026, 8, 19)
        mc = _my_colleges(FakeAttendancePage(), ledger, totals={"1000001": 2, "1000002": 1})

        mc._record_course_attendance(
            _context(), course, RunPlan(attendance_start=DT.date(2026, 8, 19),
                                       attendance_end=DT.date(2026, 8, 27)),
            ledger, TERM, SECTION, DT.date(2026, 8, 19),
        )

        assert ledger.course_states()[0]["needs_full_recheck"] == 1

    def test_scrape_problem_keeps_the_run_incomplete(self, ledger):
        mc = _my_colleges(FakeAttendancePage(), ledger)
        self._record(mc, ledger, _course(self.RECORDS, problems=["quiz links timed out"]))
        assert self._state(ledger)["last_run_status"] == RUN_INCOMPLETE
        assert ledger.lookback_start(TERM, SECTION, COURSE_START)[0] == COURSE_START.date()

    def test_mycolleges_count_lower_than_ledger_forces_full_recheck(self, ledger):
        mc = _my_colleges(FakeAttendancePage(), ledger, totals={"1000001": 1, "1000002": 1})
        self._record(mc, ledger, _course(self.RECORDS))
        state = self._state(ledger)
        assert state["needs_full_recheck"] == 1
        assert ledger.lookback_start(TERM, SECTION, COURSE_START)[0] == COURSE_START.date()

    def test_mycolleges_count_higher_is_informational(self, ledger):
        # e.g. an in-person day the instructor entered by hand.
        mc = _my_colleges(FakeAttendancePage(), ledger, totals={"1000001": 5, "1000002": 1})
        self._record(mc, ledger, _course(self.RECORDS))
        assert self._state(ledger)["last_run_status"] == RUN_COMPLETE
        assert [m["outcome"] for m in ledger.latest_count_mismatches(TERM, SECTION)] == [
            "mycolleges_higher"]

    def test_incomplete_eva_scan_does_not_hold_back_a_clean_run(self, ledger):
        # 2026-12-15: a fully verified course stayed incomplete only because the EVA
        # scan failed, so every run re-checked it from the course start.
        mc = _my_colleges(FakeAttendancePage(), ledger, totals={"1000001": 2, "1000002": 1})
        course = _course(self.RECORDS)
        course.eva_activity_id = "eva-1"
        course.eva_collection_result = EVACompletionResult(
            "incomplete", {}, pages_read=1, rows_read=2, error_code="pagination_transition_unverified",
        )
        outcome = self._record(mc, ledger, course)
        assert outcome.run_status == RUN_COMPLETE
        assert self._state(ledger)["last_run_status"] == RUN_COMPLETE
        assert ledger.lookback_start(TERM, SECTION, COURSE_START)[0] == DT.date(2026, 8, 24)
        notes = ledger._conn.execute("SELECT notes FROM runs ORDER BY rowid DESC LIMIT 1").fetchone()[0]
        assert "EVA collection incomplete" in notes

    def test_unmatched_eva_completions_do_not_hold_back_a_clean_run(self, ledger):
        mc = _my_colleges(FakeAttendancePage(), ledger, totals={"1000001": 2, "1000002": 1})
        course = _course(self.RECORDS)
        course.eva_activity_id = "eva-1"
        course.eva_collection_result = EVACompletionResult(
            "complete", {"08-18-2026": ["9999999"]}, pages_read=1, rows_read=1,
        )
        course.eva_attendance_records = course.eva_collection_result.records
        outcome = self._record(mc, ledger, course)
        assert outcome.eva_unmatched == 1
        assert outcome.activity_unmatched == 0
        assert self._state(ledger)["last_run_status"] == RUN_COMPLETE

    def test_unmatched_ordinary_activity_keeps_the_run_incomplete(self, ledger):
        records = {**self.RECORDS, "08-21-2026": ["9999999"]}
        mc = _my_colleges(FakeAttendancePage(), ledger, totals={"1000001": 2, "1000002": 1})
        outcome = self._record(mc, ledger, _course(records))
        assert outcome.activity_unmatched == 1
        assert self._state(ledger)["last_run_status"] == RUN_INCOMPLETE
        assert ledger.lookback_start(TERM, SECTION, COURSE_START)[0] == COURSE_START.date()

    def test_ordinary_unmatched_identical_to_an_eva_one_still_counts(self, ledger):
        mc = _my_colleges(FakeAttendancePage(), ledger, totals={"1000001": 2, "1000002": 1})
        course = _course({**self.RECORDS, "08-18-2026": ["9999999"]})
        course.eva_activity_id = "eva-1"
        course.eva_collection_result = EVACompletionResult(
            "complete", {"08-18-2026": ["9999999"]}, pages_read=1, rows_read=1,
        )
        course.eva_attendance_records = course.eva_collection_result.records
        outcome = self._record(mc, ledger, course)
        assert outcome.activity_unmatched == 1
        assert self._state(ledger)["last_run_status"] == RUN_INCOMPLETE

    def test_a_crash_mid_run_leaves_the_course_incomplete(self, ledger):
        ledger.update_course_state(TERM, SECTION, run_status=RUN_COMPLETE,
                                   window_end=DT.date(2026, 8, 23))
        page = FakeAttendancePage()
        mc = _my_colleges(page, ledger)
        mc._mark_present_by_id = MagicMock(side_effect=RuntimeError("tab crashed"))
        with pytest.raises(RuntimeError):
            self._record(mc, ledger, _course(self.RECORDS))
        state = self._state(ledger)
        assert state["last_run_status"] == RUN_INCOMPLETE
        assert state["verified_through"] == "2026-08-23"
        assert ledger.lookback_start(TERM, SECTION, COURSE_START)[0] == COURSE_START.date()

    def test_dry_run_writes_a_private_ids_only_report(self, ledger, tmp_path, monkeypatch):
        monkeypatch.setenv("CQC_ATTENDANCE_REPORT_DIR", str(tmp_path))
        mc = _my_colleges(FakeAttendancePage(), ledger)
        outcome = self._record(mc, ledger, _course(self.RECORDS),
                               plan=RunPlan(write_attendance=False))
        assert len(outcome.missing) == 3
        (report,) = tmp_path.glob("missing_*.csv")
        lines = report.read_text().splitlines()
        assert lines[0] == "course_section,attend_date,student_id"
        assert "Adams" not in report.read_text()
        assert oct(report.stat().st_mode & 0o777) == "0o600"
        # A dry run never moves the look-back.
        assert ledger.lookback_start(TERM, SECTION, COURSE_START)[0] == COURSE_START.date()


@pytest.mark.unit
class TestSelectsById:
    def _mc(self, selects_per_call):
        with patch("cqc_cpcc.my_colleges.get_driver_wait"):
            mc = MyColleges(MagicMock(), MagicMock(), ledger=AttendanceLedger(":memory:"))
        mc.driver.find_elements.side_effect = selects_per_call
        return mc

    @staticmethod
    def _select(value):
        element = MagicMock()
        element.get_attribute.return_value = value
        return element

    def test_row_is_located_by_student_id(self):
        mc = self._mc([[self._select("P")]])
        assert mc._read_present_by_id("1000001") is True
        assert "1000001" in mc.driver.find_elements.call_args.args[1]

    def test_missing_row_reads_none(self):
        assert self._mc([[]])._read_present_by_id("1000001") is None

    @patch("cqc_cpcc.my_colleges.wait_for_ajax")
    @patch("cqc_cpcc.my_colleges.Select")
    def test_mark_reports_failure_when_value_does_not_read_back(self, select_cls, _w):
        absent = self._select("A")
        mc = self._mc(lambda *_: [absent])
        assert mc._mark_present_by_id("1000001") is False
        select_cls.return_value.select_by_value.assert_called_with("P")

    @patch("cqc_cpcc.my_colleges.wait_for_ajax")
    @patch("cqc_cpcc.my_colleges.Select")
    def test_mark_succeeds_when_value_reads_back_present(self, select_cls, _w):
        element = self._select("A")
        select_cls.return_value.select_by_value.side_effect = (
            lambda _v: setattr(element.get_attribute, "return_value", "P"))
        mc = self._mc(lambda *_: [element])
        assert mc._mark_present_by_id("1000001") is True

    @patch("cqc_cpcc.my_colleges.wait_for_ajax")
    @patch("cqc_cpcc.my_colleges.Select")
    def test_mark_never_opens_the_dropdown_or_types_into_it(self, select_cls, _w):
        """Opening the select then sending TAB picked "Select Attendance" and the
        save was deleted right after it was made (seen live 2026-10-05)."""
        element = self._select("A")
        select_cls.return_value.select_by_value.side_effect = (
            lambda _v: setattr(element.get_attribute, "return_value", "P"))
        mc = self._mc(lambda *_: [element])
        assert mc._mark_present_by_id("1000001") is True
        element.click.assert_not_called()
        element.send_keys.assert_not_called()


@pytest.mark.unit
class TestMyCollegesRefusesUpdates:
    """MyColleges' "Unable to update student attendance at this time" alert."""

    def _run(self, mc, ledger, records):
        return mc._mark_attendance_for_course(
            _context(), _course(records), ledger=ledger, term=TERM, section=SECTION,
        )

    def test_one_refusal_fails_that_student_warns_and_continues(self, ledger):
        day = DT.date(2026, 8, 19)
        page = FakeAttendancePage(refused={(day, "1000001")})
        mc = _my_colleges(page, ledger)
        with patch("cqc_cpcc.my_colleges.notify_warning") as warn:
            outcome = self._run(mc, ledger, {"08-19-2026": ["1000001", "1000002"]})
        assert (outcome.update_errors, outcome.updates_down) == (1, False)
        assert ledger.get_status(TERM, SECTION, "1000001", "2026-08-19") == STATUS_FAILED
        assert ledger.get_status(TERM, SECTION, "1000002", "2026-08-19") == STATUS_VERIFIED
        assert warn.call_count == 1 and SECTION in warn.call_args.args[0]
        assert mc.update_error_sections == [SECTION]

    def test_two_refusals_skip_the_rest_of_the_course(self, ledger):
        day = DT.date(2026, 8, 19)
        page = FakeAttendancePage(refused={(day, "1000001"), (day, "1000002")})
        mc = _my_colleges(page, ledger)
        with patch("cqc_cpcc.my_colleges.notify_warning") as warn:
            outcome = self._run(mc, ledger, {
                "08-19-2026": ["1000001", "1000002", "1000003"],
                "08-20-2026": ["1000001"],
            })
        assert outcome.updates_down is True
        # Nobody after the second refusal is touched, on any date.
        assert page.writes == [(day, "1000001"), (day, "1000002")]
        # Everything not written stays owed, so the next run retries it.
        assert len(ledger.outstanding(TERM, SECTION)) == 4
        last = warn.call_args.args[0]
        assert "not working" in last and SECTION in last and "again soon" in last

    def test_refusals_keep_the_course_run_incomplete(self, ledger):
        day = DT.date(2026, 8, 19)
        page = FakeAttendancePage(refused={(day, "1000001"), (day, "1000002")})
        mc = _my_colleges(page, ledger)
        plan = RunPlan(write_attendance=True)
        with patch("cqc_cpcc.my_colleges.notify_warning"):
            mc._record_course_attendance(
                _context(), _course({"08-19-2026": ["1000001", "1000002"]}), plan,
                ledger, TERM, SECTION, DT.date(2026, 8, 17),
            )
        assert ledger.course_states()[0]["last_run_status"] == RUN_INCOMPLETE

    def test_alert_check_reads_the_esg_alert_text(self):
        with patch("cqc_cpcc.my_colleges.get_driver_wait"):
            mc = MyColleges(MagicMock(), MagicMock())
        mc.driver.execute_script.return_value = True
        assert mc._update_error_shown() is True
        script, needle = mc.driver.execute_script.call_args.args
        assert ".esg-alert__message-text" in script
        assert needle == "Unable to update student attendance"

    def test_alert_check_failure_reads_as_no_alert(self):
        with patch("cqc_cpcc.my_colleges.get_driver_wait"):
            mc = MyColleges(MagicMock(), MagicMock())
        mc.driver.execute_script.side_effect = RuntimeError("gone")
        assert mc._update_error_shown() is False


@pytest.mark.unit
class TestLogLinesCarryAliasesNotIds:
    def _mc(self):
        mc = MyColleges.__new__(MyColleges)
        mc.driver = MagicMock()
        return mc

    def test_a_missing_attendance_row_is_logged_by_alias(self, caplog):
        mc = self._mc()
        mc._student_selects = lambda _student_id: []
        with caplog.at_level("ERROR"):
            assert mc._mark_present_by_id("1000001") is False
        assert "1000001" not in caplog.text and "student_" in caplog.text

    def test_a_row_save_that_never_finishes_is_logged_by_alias(self, caplog):
        mc = self._mc()
        select = MagicMock()
        select.get_attribute.return_value = "P"
        mc._student_selects = lambda _student_id: [select]
        mc._wait_for_row_save = lambda _student_id: False
        with caplog.at_level("WARNING"), patch("cqc_cpcc.my_colleges.wait_for_ajax"):
            assert mc._mark_present_by_id("1000001") is False
        assert "1000001" not in caplog.text and "student_" in caplog.text
