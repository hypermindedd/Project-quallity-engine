"""Evidence completeness regression: a release GO must not hide unexecuted evidence."""
import pytest

from pqe.analysis.goals import evaluate_goal
from pqe.analysis.triage import decide
from pqe.config import Criterion, Goal
from pqe.model import CheckResult, Decision, Dimension, GoalStatus, Status
from pqe.model import TestCase as Case


def test_duplicate_receipts_do_not_satisfy_minimum():
    case = Case("suite.py::one", "suite.py", "one", Status.PASS)
    results = [CheckResult(f"functional.{i}", "suite", Dimension.FUNCTIONAL, Status.PASS, tests=[case])
               for i in range(2)]
    goal = Goal("required", "two unique tests", [Criterion("tests", select=["suite.py::*"], min_tests=2)], hard_gate=True)
    verdict = evaluate_goal(goal, results, {})
    assert verdict.status != GoalStatus.MET
    assert decide(results, [verdict]).decision != Decision.GO


@pytest.mark.parametrize("status", [Status.SKIPPED, Status.ERROR, Status.UNCALIBRATED])
def test_selected_nonpassing_cases_cannot_be_hidden(status):
    cases = [Case("suite.py::one", "suite.py", "one", Status.PASS),
             Case("suite.py::two", "suite.py", "two", status)]
    results = [CheckResult("functional.suite", "suite", Dimension.FUNCTIONAL, Status.PASS, tests=cases)]
    goal = Goal("required", "all selected tests", [Criterion("tests", select=["suite.py::*"])], hard_gate=True)
    verdict = evaluate_goal(goal, results, {})
    assert verdict.status != GoalStatus.MET
    assert decide(results, [verdict]).decision != Decision.GO


def test_missing_selector_is_not_covered_by_other_selector():
    cases = [Case("suite.py::one", "suite.py", "one", Status.PASS)]
    results = [CheckResult("functional.suite", "suite", Dimension.FUNCTIONAL, Status.PASS, tests=cases)]
    goal = Goal("required", "both paths", [Criterion("tests", select=["suite.py::one", "suite.py::two"])], hard_gate=True)
    verdict = evaluate_goal(goal, results, {})
    assert verdict.status != GoalStatus.MET
    assert decide(results, [verdict]).decision != Decision.GO


@pytest.mark.parametrize("status", [Status.UNCALIBRATED, Status.FAIL])
def test_unmeasured_filtered_check_is_not_a_clean_result(status):
    results = [CheckResult("functional.probe", "example", Dimension.FUNCTIONAL, status)]
    goal = Goal("required", "known finding rule", [Criterion("check", check="functional.probe", findings=["critical"])], hard_gate=True)
    verdict = evaluate_goal(goal, results, {})
    assert verdict.status != GoalStatus.MET
    assert decide(results, [verdict]).decision != Decision.GO


def test_failed_check_without_finding_cannot_generate_go():
    results = [CheckResult("functional.probe", "example", Dimension.FUNCTIONAL, Status.FAIL)]
    assert decide(results, []).decision != Decision.GO


def test_missing_attestation_is_not_an_acceptance():
    results = [CheckResult("functional.probe", "example", Dimension.FUNCTIONAL, Status.PASS)]
    goal = Goal("required", "local and independent", [Criterion("check", check="functional.probe"),
       Criterion("attestation", attestation="independent-review")], hard_gate=True)
    verdict = evaluate_goal(goal, results, {})
    assert verdict.status == GoalStatus.PARTIAL
    assert decide(results, [verdict]).decision != Decision.GO


def test_nonexecuted_parent_cannot_supply_pass_receipt():
    cases = [Case("suite.py::one", "suite.py", "one", Status.PASS)]
    results = [CheckResult("functional.suite", "suite", Dimension.FUNCTIONAL, Status.SKIPPED, tests=cases)]
    goal = Goal("required", "executed evidence", [Criterion("tests", select=["suite.py::*"])], hard_gate=True)
    verdict = evaluate_goal(goal, results, {})
    assert verdict.status != GoalStatus.MET


def test_zero_test_minimum_is_rejected_by_configuration(tmp_path):
    from pqe.config import ConfigError, parse_config
    with pytest.raises(ConfigError):
        parse_config({"project":{"name":"sample"}, "goals":[{"id":"G", "title":"critical",
            "hard_gate":True, "criteria":[{"kind":"tests","select":["missing::*"],"min_tests":0}]}]}, tmp_path)


def test_stale_junit_cannot_be_used_as_current_execution(tmp_path):
    import sys

    from pqe.config import parse_config
    from pqe.orchestrator import RunOptions, run_pipeline
    (tmp_path / "tests").mkdir()
    out = tmp_path / "out"
    out.mkdir()
    (out/"pytest-junit.xml").write_text('<testsuite><testcase classname="tests.test_stale" name="test_old_pass"/></testsuite>')
    config = parse_config({"project":{"name":"sample"}, "pytest":{"enabled":True, "argv":[sys.executable,"-c","pass"]},
        "goals":[{"id":"G","title":"actual run","hard_gate":True,
            "criteria":[{"kind":"check","check":"functional.pytest"}]}]}, tmp_path)
    result = run_pipeline(config, RunOptions(only=["functional.pytest"], out_dir=out))
    assert result["checks"][0]["status"] != "PASS"
    assert result["decision"]["decision"] != "GO"


class _ProbeNavigationError(Exception):
    pass


class _ProbePage:
    def __init__(self, unexpected=False):
        self.url = "https://fixture.test/"
        self.unexpected = unexpected

    def query_selector_all(self, _selector):
        return [self]

    def is_visible(self):
        return True

    def evaluate(self, _script):
        return "button next"

    def get_attribute(self, _attribute):
        return ""

    def click(self, **_kwargs):
        self.url = "https://fixture.test/next"
        if self.unexpected:
            raise ValueError("unexpected probe failure")

    def wait_for_timeout(self, _ms):
        pass

    def goto(self, *_args, **_kwargs):
        raise _ProbeNavigationError("recovery failed")


def test_probe_navigation_recovery_failure_is_not_hidden():
    from types import SimpleNamespace

    from pqe.runners.ui import UiRunner

    result = CheckResult("ui.interaction", "click", Dimension.UI_INTERACTION, Status.PASS)
    collector = SimpleNamespace(snapshot=lambda: (0, 0, 0), errors=[], console=[], failed=[])
    UiRunner()._click_everything(result, _ProbePage(), collector, "https://fixture.test/", 1, _ProbeNavigationError)
    assert any(f.severity.value in ("SEV0", "SEV1") for f in result.findings)
    assert any(t.status == Status.FAIL for t in result.tests)


def test_probe_recovery_does_not_swallow_unexpected_exception():
    from types import SimpleNamespace

    from pqe.runners.ui import UiRunner

    result = CheckResult("ui.interaction", "click", Dimension.UI_INTERACTION, Status.PASS)
    collector = SimpleNamespace(snapshot=lambda: (0, 0, 0), errors=[], console=[], failed=[])
    with pytest.raises(ValueError, match="unexpected probe failure"):
        UiRunner()._click_everything(result, _ProbePage(unexpected=True), collector, "https://fixture.test/", 1, _ProbeNavigationError)
