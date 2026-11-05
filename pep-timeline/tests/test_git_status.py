from peptime.git_status import collapse, normalize_status, parse_log

SHA1, SHA2, SHA3 = "a" * 40, "b" * 40, "c" * 40

LOG = f"""@@@{SHA1}|2018-02-28T09:18:52+11:00

diff --git a/pep-0572.rst b/pep-0572.rst
new file mode 100644
--- /dev/null
+++ b/pep-0572.rst
@@ -0,0 +1,5 @@
+PEP: 572
+Title: Assignment Expressions
+Status: Draft
+Type: Standards Track
+Python-Version: 3.8
@@@{SHA2}|2018-07-11T17:54:47-07:00

diff --git a/pep-0572.rst b/pep-0572.rst
--- a/pep-0572.rst
+++ b/pep-0572.rst
@@ -3 +3 @@
-Status: Draft
+Status: Approved
@@ -900 +900 @@
-Status: something in the body
+Status: Rejected
@@@{SHA3}|2018-07-12T10:00:00+00:00

diff --git a/pep-0572.rst b/pep-0572.rst
--- a/pep-0572.rst
+++ b/pep-0572.rst
@@ -3 +3 @@
-Status: Draft
+Status: Accepted
""".splitlines()


def test_header_only_and_alias_normalisation():
    ev = parse_log(LOG)[572]
    # the body line at 900 must be ignored; "Approved" is the historical alias of Accepted
    assert [v for _, v, _ in ev["Status"]] == ["Draft", "Accepted", "Accepted"]
    assert [v for _, v, _ in ev["Python-Version"]] == ["3.8"]


def test_dates_are_normalised_to_utc():
    ev = parse_log(LOG)[572]
    assert ev["Status"][0][0] == "2018-02-27T22:18:52+00:00"
    assert ev["Status"][1][0] == "2018-07-12T00:54:47+00:00"


def test_collapse_keeps_earliest_of_a_repeated_run():
    # the same edit seen on a branch and again in the merge's first-parent diff
    out = collapse(parse_log(LOG)[572]["Status"])
    assert [(e["value"], e["date"][:10]) for e in out] == [("Draft", "2018-02-27"), ("Accepted", "2018-07-12")]
    assert out[1]["sha"] == SHA2


def test_normalize_status():
    assert normalize_status("Acepted") == "Accepted"
    assert normalize_status("April Fool!") == "Rejected"
    assert normalize_status("  ") is None
    assert normalize_status("Final") == "Final"
