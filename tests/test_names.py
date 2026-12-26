"""This demo has its own solution and connections: nothing may point at another demo."""
from pathlib import Path

from tools import dataverse, flowrun

ROOT = Path(__file__).resolve().parents[1]


def test_solution_is_this_demos_own():
    assert dataverse.SOLUTION == "CustomerEnquiryTracker"


def test_connection_references_are_this_demos_own():
    assert flowrun.REFERENCES == {
        "shared_office365": "zhisong_ceoutlook", "shared_sharepointonline": "zhisong_cesharepoint",
        "shared_teams": "zhisong_ceteams", "shared_commondataserviceforapps": "zhisong_cedataverse", "shared_conversionservice": "zhisong_ceconversion"}


def test_push_hook_uses_this_demos_python():
    assert "/customer-enquiry-demo/" in (ROOT / "tools/hooks/pre-push").read_text(encoding="utf-8")
