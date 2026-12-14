"""PH7-EVAL-002: evaluator contracts with independently hand-computed expectations.

The predictor is stubbed so that metric arithmetic, denominators and exclusion
rules are verified independently of the heuristic rule catalogue. These are
synthetic tests of the evaluator, NOT a scientific acceptance result.
"""

import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "experiments/evaluate_classifier.py"
spec = importlib.util.spec_from_file_location("evaluate_classifier", SCRIPT)
ev = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = ev  # dataclasses resolve string annotations via sys.modules
spec.loader.exec_module(ev)


def cand(os_name, app, confidence=1.0, tier="HIGH"):
    return {
        "target_os": os_name,
        "application": app,
        "confidence": confidence,
        "weight_tier": tier,
        "matched_rules": [],
        "notes": [],
    }


def sample(data_dir, run_id, name, tool_id, payload=None, status="generated", sha=None, path=None):
    record = {"sample_id": f"{run_id}_{name}", "tool_id": tool_id, "variant": "root"}
    record["status"] = status
    record["tool"] = {"application": tool_id, "version": "1.0"}
    if status != "generated":
        return record
    rel = path or f"ground_truth/{run_id}/{name}/sample.zip"
    if payload is not None:
        target = data_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)
        record["size_bytes"] = len(payload)
    record["path"] = rel
    record["sha256"] = sha or hashlib.sha256(payload or b"absent").hexdigest()
    return record


def write_catalogue(data_dir, runs):
    path = data_dir / "metadata.json"
    path.write_text(json.dumps({"schema_version": 1, "runs": runs}), encoding="utf-8")
    return path


def run(run_id, samples, host="Windows"):
    return {"run_id": run_id, "environment": {"os": host}, "samples": samples}


def stub(mapping):
    def predictor(data):
        value = mapping[data]
        if isinstance(value, Exception):
            raise value
        return value

    return predictor


@pytest.fixture
def scenario(tmp_path):
    """Ten catalogue samples covering every outcome; expectations computed by hand."""
    d = tmp_path
    run_a = [
        sample(d, "run-a", "correct", "7zip", b"A"),
        sample(d, "run-a", "wrong", "winrar", b"B"),
        sample(d, "run-a", "unknown", "bandizip", b"C"),
        sample(d, "run-a", "tie", "winrar", b"D"),
        sample(d, "run-a", "badsum", "7zip", b"E", sha="0" * 64),
        sample(d, "run-a", "missing", "7zip", None, sha="1" * 64),
        sample(d, "run-a", "skipped", "bandizip", status="skipped"),
        sample(d, "run-a", "powershell", "powershell", b"F"),
        sample(d, "run-a", "error", "7zip", b"G"),
    ]
    run_b = [sample(d, "run-b", "dup", "7zip", b"A")]
    catalogue_path = write_catalogue(d, [run("run-a", run_a), run("run-b", run_b)])
    predictor = stub(
        {
            b"A": [cand("Windows", "7-Zip")],
            b"B": [cand("Windows", "7-Zip")],
            b"C": [],
            # WinRAR listed first on purpose: a tie must never pick the first element.
            b"D": [
                cand("Windows", "WinRAR", 0.7, "SUBSIDIARY"),
                cand("Windows", "7-Zip", 0.7, "SUBSIDIARY"),
                cand("Windows", "WinZip", 0.3, "SUBSIDIARY"),
            ],
            b"F": [cand("Windows", "Compressed folder")],
            b"G": RuntimeError("parser exploded"),
        }
    )
    catalogue = ev.load_catalogue(catalogue_path)
    results = ev.evaluate_samples(catalogue, d, predictor)
    return {r.sample_id.split("_", 1)[1]: r for r in results}, results, catalogue_path, d


def test_per_sample_outcomes(scenario):
    rows, _, _, _ = scenario
    assert rows["correct"].outcome == "correct"
    assert rows["wrong"].outcome == "wrong" and rows["wrong"].predicted == "Windows/7-Zip"
    assert rows["unknown"].outcome == ev.UNKNOWN and rows["unknown"].predicted is None
    assert rows["error"].outcome == ev.ERROR and "parser exploded" in rows["error"].error
    assert rows["dup"].outcome == "correct"


def test_tie_is_ambiguous_not_first_candidate(scenario):
    tie = scenario[0]["tie"]
    assert tie.outcome == ev.AMBIGUOUS
    assert tie.predicted is None
    assert sorted(tie.top_candidates) == ["Windows/7-Zip", "Windows/WinRAR"]
    assert tie.truth_in_candidates is True
    assert tie.os_outcome == "correct"  # both tied candidates share Windows
    assert len(tie.candidates) == 3  # every candidate and score is kept


@pytest.mark.parametrize(
    "name, reason",
    [
        ("badsum", "checksum_mismatch"),
        ("missing", "missing_artifact"),
        ("skipped", "status_skipped"),
    ],
)
def test_exclusions_are_recorded(scenario, name, reason):
    row = scenario[0][name]
    assert row.included is False
    assert row.exclusion_reason == reason
    assert row.outcome is None and row.denominators == []


def test_powershell_is_out_of_catalog_not_compressed_folder(scenario):
    row = scenario[0]["powershell"]
    assert row.truth.in_catalog is False
    assert row.truth.application == "powershell"  # fixture records the adapter id verbatim
    assert row.truth.label is None
    assert row.outcome == "false_attribution"
    assert "out_of_catalog" in row.denominators and "tool_accuracy" not in row.denominators


def test_truth_never_comes_from_prediction(scenario):
    for row in scenario[1]:
        if row.included and row.truth.in_catalog:
            assert row.truth.source == "invocation_provenance"
            assert row.truth.label == f"Windows/{ev.TOOL_LABELS[row.tool_id]}"


def test_raw_metrics_match_hand_computed(scenario):
    _, results, _, _ = scenario
    labels = ev.catalog_labels()
    m = ev.classification_metrics(results, labels)
    # In-catalog included: correct, wrong, unknown, tie, error, dup = 6; correct = 2.
    assert m["tool_accuracy"] == {"numerator": 2, "denominator": 6, "value": round(2 / 6, 6)}
    assert m["windows_tool_accuracy"]["numerator"] == 2
    assert m["windows_tool_accuracy"]["denominator"] == 6
    assert m["outcomes"] == {"correct": 2, "wrong": 1, "UNKNOWN": 1, "AMBIGUOUS": 1, "ERROR": 1}
    seven = m["per_class"]["Windows/7-Zip"]
    assert (seven["precision"]["numerator"], seven["precision"]["denominator"]) == (2, 3)
    assert (seven["recall"]["numerator"], seven["recall"]["denominator"]) == (2, 3)
    winrar = m["per_class"]["Windows/WinRAR"]
    assert (winrar["recall"]["numerator"], winrar["recall"]["denominator"]) == (0, 2)
    folder = m["per_class"]["Windows/Compressed folder"]
    assert folder["precision"]["value"] is None
    assert folder["precision_with_out_of_catalog"] == {
        "numerator": 0,
        "denominator": 1,
        "value": 0.0,
    }
    matrix = m["confusion_matrix"]["matrix"]
    assert matrix["Windows/7-Zip"]["Windows/7-Zip"] == 2
    assert matrix["Windows/7-Zip"]["ERROR"] == 1
    assert matrix["Windows/WinRAR"]["Windows/7-Zip"] == 1
    assert matrix["Windows/WinRAR"]["AMBIGUOUS"] == 1
    assert matrix["Windows/Bandizip"]["UNKNOWN"] == 1
    assert sum(sum(row.values()) for row in matrix.values()) == 6

    os_m = ev.os_metrics(results)
    # OS scope: 6 in-catalog + PowerShell = 7; correct: correct, wrong, tie, powershell, dup.
    assert (os_m["os_accuracy"]["numerator"], os_m["os_accuracy"]["denominator"]) == (5, 7)
    cov = ev.candidate_coverage(results)
    assert (cov["numerator"], cov["denominator"]) == (3, 6)


def test_unique_sha_set_counts_duplicates_once(scenario):
    _, results, _, _ = scenario
    unique, conflicts = ev.dedupe_by_sha(results)
    assert conflicts == []
    assert len(unique) == 6
    m = ev.classification_metrics(unique, ev.catalog_labels())
    assert (m["tool_accuracy"]["numerator"], m["tool_accuracy"]["denominator"]) == (1, 5)
    counts = ev.counts_report(results, unique)
    assert counts["catalogue_samples"] == 10
    assert counts["included"] == 7 and counts["excluded"] == 3
    assert counts["unique_sha256"] == 6
    assert counts["sha256_seen_in_multiple_runs"] == 1
    assert counts["exclusion_reasons"] == {
        "checksum_mismatch": 1,
        "missing_artifact": 1,
        "status_skipped": 1,
    }


def test_conflicting_truth_for_same_sha_is_excluded_from_unique(tmp_path):
    runs = [
        run("run-a", [sample(tmp_path, "run-a", "x", "7zip", b"Z")]),
        run("run-b", [sample(tmp_path, "run-b", "y", "winrar", b"Z")]),
    ]
    catalogue = ev.load_catalogue(write_catalogue(tmp_path, runs))
    results = ev.evaluate_samples(catalogue, tmp_path, stub({b"Z": []}))
    unique, conflicts = ev.dedupe_by_sha(results)
    assert unique == []
    assert len(conflicts) == 1 and len(conflicts[0]["sample_ids"]) == 2


def test_thresholds_not_met_are_reported(scenario):
    _, results, catalogue_path, data_dir = scenario
    report = ev.build_report(results, catalogue_path, data_dir, ["test"])
    thresholds = report["thresholds"]
    # Unique in-catalog set: OS 3/5 (dup removed, PowerShell out of catalog), Windows tool 1/5.
    assert thresholds["os_accuracy"]["observed"]["numerator"] == 3
    assert thresholds["os_accuracy"]["observed"]["denominator"] == 5
    assert thresholds["os_accuracy"]["status"] == "not_met"
    assert thresholds["windows_tool_accuracy"]["status"] == "not_met"
    assert report["metrics"]["raw"]["out_of_catalog"]["samples"] == 1
    assert len(report["samples"]) == 10
    json.dumps(report)  # serialisable


def test_os_threshold_is_scored_on_in_catalog_samples(scenario):
    # Pre-registration §5.3 (round 1) and §5 (round 2): "OS 100 % trên mọi mẫu trong catalog".
    _, results, catalogue_path, data_dir = scenario
    report = ev.build_report(results, catalogue_path, data_dir, ["test"])
    os_threshold = report["thresholds"]["os_accuracy"]
    # Unique in-catalog: correct, wrong, tie (OS correct); unknown, error (not) -> 3/5.
    assert os_threshold["observed"] == {"numerator": 3, "denominator": 5, "value": 0.6}
    assert os_threshold["scope"] == "in_catalog"
    # The former all-mapped figure stays in the metrics, for reference only.
    os_m = report["metrics"]["unique_sha256"]["os"]
    assert (os_m["os_accuracy"]["numerator"], os_m["os_accuracy"]["denominator"]) == (4, 6)
    assert os_m["os_accuracy_in_catalog"] == os_threshold["observed"]


def test_os_threshold_counts_observed_labels_and_leaves_out_of_catalog_tools_out(tmp_path):
    d = tmp_path
    runs = [
        heldout_run(
            "run-w",
            [
                heldout_sample(d, "run-w", "7zip", "7-Zip", b"S"),
                heldout_sample(d, "run-w", "powershell", "PowerShell Compress-Archive", b"P"),
            ],
            "Windows",
            "Windows",
        ),
        heldout_run(
            "run-m", [heldout_sample(d, "run-m", "ditto", "ditto", b"D")], "macOS", "macOS"
        ),
    ]
    catalogue = ev.load_catalogue(write_catalogue(d, runs))
    predictor = stub(
        {
            b"S": [cand("Windows", "7-Zip")],
            b"P": [cand("Windows", "PowerShell Compress-Archive")],
            b"D": [],
        }
    )
    observed = ev.observed_only_labels()
    results = ev.evaluate_samples(catalogue, d, predictor, observed_labels=observed)
    with_observed = ev.os_metrics(results, observed)
    assert with_observed["os_accuracy_in_catalog"]["denominator"] == 2  # 7-Zip + PowerShell
    assert with_observed["os_accuracy_in_catalog"]["numerator"] == 2
    assert with_observed["os_accuracy"]["denominator"] == 3  # ditto stays in the reference
    paper_only = ev.os_metrics(results)
    assert paper_only["os_accuracy_in_catalog"]["denominator"] == 1  # PowerShell out of paper


def test_perfect_but_incomplete_coverage_is_not_met(tmp_path):
    runs = [run("run-a", [sample(tmp_path, "run-a", "x", "7zip", b"A")])]
    catalogue_path = write_catalogue(tmp_path, runs)
    results = ev.evaluate_samples(
        ev.load_catalogue(catalogue_path), tmp_path, stub({b"A": [cand("Windows", "7-Zip")]})
    )
    report = ev.build_report(results, catalogue_path, tmp_path, ["test"])
    for key in ("os_accuracy", "windows_tool_accuracy"):
        assert report["thresholds"][key]["observed"]["value"] == 1.0
        assert report["thresholds"][key]["status"] == "insufficient_coverage"
    assert "macOS" in report["thresholds"]["os_accuracy"]["missing"]
    assert "Windows/WinZip" in report["thresholds"]["windows_tool_accuracy"]["missing"]


def test_no_data_threshold(tmp_path):
    report = ev.build_report([], tmp_path / "metadata.json", tmp_path, ["test"])
    assert report["thresholds"]["os_accuracy"]["status"] == "no_data"


@pytest.mark.parametrize("bad", ["../outside.zip", "/abs/sample.zip", "C:/x/sample.zip", ""])
def test_unsafe_catalogue_paths_are_refused(tmp_path, bad):
    (tmp_path.parent / "outside.zip").write_bytes(b"A")
    record = {
        "sample_id": "s",
        "tool_id": "7zip",
        "status": "generated",
        "path": bad,
        "sha256": hashlib.sha256(b"A").hexdigest(),
    }
    data, reason = ev.verify_artifact(tmp_path, record)
    assert data is None and reason in {"unsafe_path", "missing_path"}


def test_size_mismatch_is_excluded(tmp_path):
    record = sample(tmp_path, "run-a", "x", "7zip", b"A")
    record["size_bytes"] = 99
    assert ev.verify_artifact(tmp_path, record) == (None, "size_mismatch")


def test_linux_host_is_not_relabelled_ubuntu(tmp_path):
    runs = [run("run-a", [sample(tmp_path, "run-a", "x", "7zip", b"A")], host="Linux")]
    results = ev.evaluate_samples(
        ev.load_catalogue(write_catalogue(tmp_path, runs)),
        tmp_path,
        stub({b"A": [cand("Ubuntu", "7-Zip")]}),
    )
    row = results[0]
    assert row.truth.os is None and row.truth.in_catalog is False
    assert row.os_outcome == "truth_os_unmapped"


def heldout_run(run_id, samples, os_name, os_label, set_name="heldout"):
    """A run as scripts/generate_heldout.py records it (set, os and os_label)."""
    environment = {"os": os_name, "os_label": os_label}
    return {"run_id": run_id, "set": set_name, "environment": environment, "samples": samples}


def heldout_sample(data_dir, run_id, tool_id, application, payload):
    record = sample(data_dir, run_id, tool_id, tool_id, payload)
    record["tool"] = {"application": application, "version": "1.0"}
    return record


def test_heldout_truth_uses_the_recorded_os_label_and_application(tmp_path):
    d = tmp_path
    runs = [
        heldout_run(
            "run-w",
            [
                heldout_sample(d, "run-w", "winzip", "WinZip", b"WZ"),
                heldout_sample(d, "run-w", "compressed_folder", "Compressed folder", b"CF"),
                heldout_sample(d, "run-w", "powershell7", "PowerShell Compress-Archive", b"P7"),
            ],
            "Windows",
            "Windows",
        ),
        heldout_run(
            "run-u",
            [
                heldout_sample(d, "run-u", "zip", "zip", b"UZ"),
                heldout_sample(d, "run-u", "compress", "Compress", b"UC"),
            ],
            "Linux",
            "Ubuntu",
        ),
        heldout_run(
            "run-m",
            [
                heldout_sample(d, "run-m", "zip", "zip", b"MZ"),
                heldout_sample(d, "run-m", "ditto", "ditto", b"MD"),
            ],
            "Darwin",
            "macOS",
        ),
    ]
    predictor = stub({key: [] for key in (b"WZ", b"CF", b"P7", b"UZ", b"UC", b"MZ", b"MD")})
    results = ev.evaluate_samples(ev.load_catalogue(write_catalogue(d, runs)), d, predictor)
    truth = {(r.run_id, r.tool_id): r.truth for r in results}
    assert truth[("run-w", "winzip")].label == "Windows/WinZip"
    assert truth[("run-w", "compressed_folder")].label == "Windows/Compressed folder"
    assert truth[("run-u", "zip")].label == "Ubuntu/zip"
    assert truth[("run-u", "compress")].label == "Ubuntu/Compress"
    assert truth[("run-m", "zip")].label == "macOS/zip"
    for key in [("run-w", "winzip"), ("run-u", "compress"), ("run-m", "zip")]:
        assert truth[key].in_catalog is True and truth[key].source == "invocation_provenance"
    # PowerShell (paper catalog) and ditto (both catalogs) stay out of catalog, unrelabelled.
    assert truth[("run-w", "powershell7")].in_catalog is False
    assert truth[("run-w", "powershell7")].application == "PowerShell Compress-Archive"
    assert truth[("run-m", "ditto")].in_catalog is False
    assert truth[("run-m", "ditto")].os == "macOS"


def test_heldout_application_labels_follow_the_generator():
    spec_g = importlib.util.spec_from_file_location(
        "generate_heldout_for_labels", ROOT / "scripts/generate_heldout.py"
    )
    generator = importlib.util.module_from_spec(spec_g)
    spec_g.loader.exec_module(generator)
    assert ev.HELDOUT_TOOL_LABELS == generator.APPLICATIONS
    assert set(ev.HELDOUT_OS_LABELS) == {"Windows", "macOS", "Ubuntu"}


def test_heldout_truth_ignores_a_recorded_label_it_does_not_know(tmp_path):
    record = heldout_sample(tmp_path, "run-x", "zip", "zip", b"X")
    runs = [heldout_run("run-x", [record], "Linux", None)]
    row = ev.evaluate_samples(
        ev.load_catalogue(write_catalogue(tmp_path, runs)), tmp_path, stub({b"X": []})
    )[0]
    assert row.truth.os is None and row.truth.in_catalog is False
    assert row.os_outcome == "truth_os_unmapped"
    # The sample says what it is; the evaluator never trusts an unknown recorded tool id.
    record = heldout_sample(tmp_path, "run-y", "mystery", "WinZip", b"Y")
    runs = [heldout_run("run-y", [record], "Windows", "Windows")]
    row = ev.evaluate_samples(
        ev.load_catalogue(write_catalogue(tmp_path, runs)), tmp_path, stub({b"Y": []})
    )[0]
    assert row.truth.in_catalog is False


def test_non_heldout_runs_keep_the_development_labels(tmp_path):
    """Development catalogues ignore os_label and the held-out tool ids (#22 section 3.3)."""
    d = tmp_path
    record = sample(d, "run-a", "wz", "winzip", b"W")
    record["tool"] = {"application": "WinZip", "version": "1.0"}
    linux = run("run-b", [sample(d, "run-b", "x", "7zip", b"L")], host="Linux")
    linux["environment"]["os_label"] = "Ubuntu"
    runs = [run("run-a", [record]), linux]
    results = ev.evaluate_samples(
        ev.load_catalogue(write_catalogue(d, runs)), d, stub({b"W": [], b"L": []})
    )
    assert results[0].truth.in_catalog is False
    assert results[1].truth.os is None


def test_catalogue_schema_validation(tmp_path):
    path = tmp_path / "metadata.json"
    path.write_text("{}", encoding="utf-8")
    assert ev.load_catalogue(path) == {"schema_version": 1, "runs": []}
    path.write_text('{"schema_version": 2, "runs": []}', encoding="utf-8")
    with pytest.raises(ev.CatalogueError):
        ev.load_catalogue(path)
    path.write_text("not json", encoding="utf-8")
    with pytest.raises(ev.CatalogueError):
        ev.load_catalogue(path)


def test_run_filter(scenario):
    _, _, catalogue_path, data_dir = scenario
    catalogue = ev.load_catalogue(catalogue_path)
    results = ev.evaluate_samples(
        catalogue, data_dir, stub({b"A": [cand("Windows", "7-Zip")]}), run_ids=["run-b"]
    )
    assert [r.run_id for r in results] == ["run-b"]


def test_default_predictor_and_main_end_to_end(tmp_path):
    """Real parser/extractor/classifier on a zipfile-built archive (synthetic, not native)."""
    archive = tmp_path / "ground_truth/run-x/7zip-root/sample.zip"
    archive.parent.mkdir(parents=True)
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("set1/a.txt", b"payload")
    payload = archive.read_bytes()
    candidates = ev.default_predictor(payload)
    assert isinstance(candidates, list)
    assert all({"target_os", "application", "confidence"} <= set(c) for c in candidates)

    record = {
        "sample_id": "run-x_7zip_root",
        "tool_id": "7zip",
        "variant": "root",
        "status": "generated",
        "path": "ground_truth/run-x/7zip-root/sample.zip",
        "sha256": hashlib.sha256(payload).hexdigest(),
        "size_bytes": len(payload),
        "tool": {"application": "7-Zip", "version": "test"},
    }
    write_catalogue(tmp_path, [run("run-x", [record])])
    output = tmp_path / "out/report.json"
    code = ev.main(["--data-dir", str(tmp_path), "--output", str(output)])
    assert code == 0
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["counts"]["included"] == 1
    assert report["samples"][0]["outcome"] in {"correct", "wrong", "UNKNOWN", "AMBIGUOUS", "ERROR"}
    assert report["reproduction"]["catalogue_sha256"]


def test_main_exit_codes(tmp_path):
    (tmp_path / "metadata.json").write_text("broken", encoding="utf-8")
    assert ev.main(["--data-dir", str(tmp_path), "--output", str(tmp_path / "r.json")]) == 1
    write_catalogue(tmp_path, [])
    assert ev.main(["--data-dir", str(tmp_path), "--output", str(tmp_path / "r.json")]) == 2


# --------------------------------------------------------------------------- author reference set


def write_author_manifest(data_dir, entries):
    """entries: (id, rel_path, payload|None, os, app, verified, sha_override)."""
    root = data_dir / "reference/author_pkzip"
    samples = []
    for sample_id, rel, payload, os_name, app, verified, sha in entries:
        if payload is not None:
            target = root / "samples" / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(payload)
        samples.append(
            {
                "id": sample_id,
                "path": rel,
                "size": len(payload) if payload is not None else 1,
                "sha256": sha or hashlib.sha256(payload or b"absent").hexdigest(),
                "label": {"os": os_name, "application": app},
                "label_basis": "author_declared_filename",
                "label_verified": verified,
            }
        )
    root.mkdir(parents=True, exist_ok=True)
    manifest = root / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "schema": "author-reference-manifest/v1",
                "source": {"revision": "swh:1:rev:abc"},
                "samples": samples,
            }
        ),
        encoding="utf-8",
    )
    return manifest


@pytest.fixture
def author_set(tmp_path):
    manifest = write_author_manifest(
        tmp_path,
        [
            ("set1-WIN_7zip", "sample/set1/WIN_7zip.zip", b"W7", "Windows", "7-Zip", True, None),
            ("set3-UBUNTU_zip", "sample/set3/UBUNTU_zip.zip", b"UZ", "Ubuntu", "zip", True, None),
            ("set4-MAC_zip", "sample/set4/MAC_zip.zip", b"MZ", "macOS", "zip", True, None),
            ("set9-unverified", "sample/set9/x.zip", b"XX", "Windows", "WinRAR", False, None),
            ("set9-badsum", "sample/set9/y.zip", b"YY", "Windows", "WinRAR", True, "0" * 64),
            ("set9-missing", "sample/set9/z.zip", None, "Windows", "WinRAR", True, None),
        ],
    )
    predictor = stub(
        {
            b"W7": [cand("Windows", "7-Zip", 0.8), cand("Windows", "WinRAR", 0.8)],
            b"UZ": [cand("Ubuntu", "zip")],
            b"MZ": [cand("Ubuntu", "zip", 0.7)],
        }
    )
    catalogue = ev.load_author_manifest(manifest)
    results = ev.evaluate_samples(catalogue, manifest.parent / "samples", predictor)
    return {r.sample_id: r for r in results}, results, manifest


def test_author_truth_comes_from_declared_label(author_set):
    rows, _, _ = author_set
    ubuntu = rows["set3-UBUNTU_zip"]
    assert ubuntu.truth.source == "author_declared_filename"
    assert (ubuntu.truth.os, ubuntu.truth.application) == ("Ubuntu", "zip")
    assert ubuntu.truth.in_catalog and ubuntu.outcome == "correct"
    assert ubuntu.tool_id is None


def test_author_set_outcomes_and_os(author_set):
    rows, _, _ = author_set
    assert rows["set1-WIN_7zip"].outcome == "AMBIGUOUS"
    assert rows["set1-WIN_7zip"].os_outcome == "correct"
    mac = rows["set4-MAC_zip"]
    assert mac.outcome == "wrong" and mac.os_outcome == "wrong"


@pytest.mark.parametrize(
    "sample_id,reason",
    [
        ("set9-unverified", "label_unverified"),
        ("set9-badsum", "checksum_mismatch"),
        ("set9-missing", "missing_artifact"),
    ],
)
def test_author_exclusions(author_set, sample_id, reason):
    rows, _, _ = author_set
    assert rows[sample_id].included is False
    assert rows[sample_id].exclusion_reason == reason


def test_author_manifest_schema_validation(tmp_path):
    path = tmp_path / "manifest.json"
    path.write_text('{"schema": "other/v1", "samples": []}', encoding="utf-8")
    with pytest.raises(ev.CatalogueError):
        ev.load_author_manifest(path)


def test_main_reports_author_set_separately(tmp_path):
    record = sample(tmp_path, "run-a", "x", "7zip", b"not a zip")
    write_catalogue(tmp_path, [run("run-a", [record])])
    with zipfile.ZipFile(tmp_path / "author.zip", "w") as zf:
        zf.writestr("set1/a.txt", b"payload")
    payload = (tmp_path / "author.zip").read_bytes()
    write_author_manifest(
        tmp_path,
        [("set1-WIN_7zip", "sample/set1/WIN_7zip.zip", payload, "Windows", "7-Zip", True, None)],
    )
    output = tmp_path / "report.json"
    assert ev.main(["--data-dir", str(tmp_path), "--output", str(output)]) == 0
    report = json.loads(output.read_text(encoding="utf-8"))
    # Generated set stays top-level and is not mixed with author-declared labels.
    assert report["counts"]["included"] == 1
    assert all(s["truth"]["source"] == "invocation_provenance" for s in report["samples"])
    author = report["reference_sets"]["author_pkzip"]
    assert author["status"] == "evaluated"
    assert author["label_basis"] == "author_declared_filename"
    assert author["counts"]["included"] == 1
    assert author["samples"][0]["truth"]["source"] == "author_declared_filename"
    assert set(author["thresholds"]) == {"os_accuracy", "windows_tool_accuracy"}
    assert author["reproduction"]["manifest_sha256"]


def test_main_author_set_absent_is_reported(tmp_path):
    record = sample(tmp_path, "run-a", "x", "7zip", b"A")
    write_catalogue(tmp_path, [run("run-a", [record])])
    output = tmp_path / "report.json"
    assert ev.main(["--data-dir", str(tmp_path), "--output", str(output)]) == 0
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["reference_sets"]["author_pkzip"]["status"] == "not_available"


def test_main_author_only_counts_as_data(tmp_path):
    write_catalogue(tmp_path, [])
    write_author_manifest(
        tmp_path,
        [("set1-WIN_7zip", "sample/set1/WIN_7zip.zip", b"PK", "Windows", "7-Zip", True, None)],
    )
    output = tmp_path / "report.json"
    assert ev.main(["--data-dir", str(tmp_path), "--output", str(output)]) == 0


# --------------------------------------------------------------------------- CLI predictor


def test_cli_predictor_matches_api(tmp_path):
    archive = tmp_path / "a.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("set1/a.txt", b"payload")
        zf.writestr("set1/sub/", b"")
    payload = archive.read_bytes()
    assert ev.cli_predictor(payload) == ev.default_predictor(payload)


def test_cli_predictor_surfaces_cli_failure():
    with pytest.raises(RuntimeError, match="identify exited"):
        ev.cli_predictor(b"not a zip")


def test_main_records_cli_predictor(tmp_path):
    archive = tmp_path / "ground_truth/run-x/s/sample.zip"
    archive.parent.mkdir(parents=True)
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("set1/a.txt", b"payload")
    payload = archive.read_bytes()
    record = sample(tmp_path, "run-x", "s", "7zip", payload)
    write_catalogue(tmp_path, [run("run-x", [record])])
    output = tmp_path / "report.json"
    code = ev.main(["--data-dir", str(tmp_path), "--output", str(output), "--predictor", "cli"])
    assert code == 0
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["reproduction"]["predictor"].startswith("cli:")
    assert report["samples"][0]["outcome"] != "ERROR"


# --------------------------------------------------------------------------- observed catalog (#43)


def _ps_sample(data_dir, payload):
    record = sample(data_dir, "run-o", "ps", "powershell", payload)
    record["tool"] = {"application": "PowerShell Compress-Archive", "version": "1.0"}
    return record


def test_observed_predictors_use_the_observed_catalog(tmp_path):
    from zip_fingerprint.classifier import AutomatedClassifier
    from zip_fingerprint.extractor import StructuralFeatureExtractor
    from zip_fingerprint.observed_rules import get_observed_catalog
    from zip_fingerprint.parser import ZipBinaryParser

    archive = tmp_path / "a.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("set1/a.txt", b"payload")
    payload = archive.read_bytes()
    with ZipBinaryParser(payload) as parser:
        features = StructuralFeatureExtractor(parser.parse()).extract()
    expected = [
        {
            "target_os": c.target_os,
            "application": c.application,
            "confidence": c.confidence,
            "weight_tier": c.weight_tier,
            "matched_rules": c.matched_rules,
            "notes": c.notes,
        }
        for c in AutomatedClassifier(rules=get_observed_catalog()).classify(features)
    ]
    api, _ = ev.make_predictor("api", observed_profiles=True)
    cli, description = ev.make_predictor("cli", observed_profiles=True)
    assert api(payload) == expected
    assert cli(payload) == expected
    assert "--observed-profiles" in description
    assert ev.make_predictor("api", observed_profiles=False)[0](payload) == ev.default_predictor(
        payload
    )


def test_observed_only_label_is_scored_apart_from_the_paper_denominator(tmp_path):
    d = tmp_path
    samples = [sample(d, "run-o", "rar", "winrar", b"R"), _ps_sample(d, b"P")]
    catalogue = ev.load_catalogue(write_catalogue(d, [run("run-o", samples)]))
    predictor = stub(
        {
            b"R": [cand("Windows", "WinRAR", 0.9, "SUBSIDIARY")],
            b"P": [cand("Windows", "PowerShell Compress-Archive", 0.9, "SUBSIDIARY")],
        }
    )
    observed = ev.observed_only_labels()
    assert observed == ["Windows/PowerShell Compress-Archive"]
    rows = {
        r.tool_id: r for r in ev.evaluate_samples(catalogue, d, predictor, observed_labels=observed)
    }
    assert rows["powershell"].truth.in_catalog is False
    assert rows["powershell"].outcome == "observed_profile_correct"
    block = ev.metric_block(list(rows.values()), ev.catalog_labels(), observed_labels=observed)
    assert block["classification"]["windows_tool_accuracy"]["denominator"] == 1
    assert block["observed_extension"]["Windows/PowerShell Compress-Archive"] == {
        "numerator": 1,
        "denominator": 1,
        "value": 1.0,
    }
    # Without the observed catalog the same prediction stays a false attribution.
    plain = {r.tool_id: r for r in ev.evaluate_samples(catalogue, d, predictor)}
    assert plain["powershell"].outcome == "false_attribution"
    assert "observed_extension" not in ev.metric_block(list(plain.values()), ev.catalog_labels())


def test_main_records_the_catalog_only_when_observed(tmp_path):
    archive = tmp_path / "ground_truth/run-x/s/sample.zip"
    archive.parent.mkdir(parents=True)
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("set1/a.txt", b"payload")
    write_catalogue(
        tmp_path, [run("run-x", [sample(tmp_path, "run-x", "s", "7zip", archive.read_bytes())])]
    )
    plain, observed = tmp_path / "plain.json", tmp_path / "observed.json"
    assert ev.main(["--data-dir", str(tmp_path), "--output", str(plain)]) == 0
    assert (
        ev.main(["--data-dir", str(tmp_path), "--output", str(observed), "--observed-profiles"])
        == 0
    )
    plain_report = json.loads(plain.read_text(encoding="utf-8"))
    observed_report = json.loads(observed.read_text(encoding="utf-8"))
    assert "catalog" not in plain_report and "catalogs_used" not in plain_report
    assert "observed_extension" not in plain_report["metrics"]["unique_sha256"]
    # Same field and values as `identify --observed-profiles` (docs/project/cli-contract.md).
    assert observed_report["catalogs_used"] == ["paper", "observed"]
    assert observed_report["catalog"]["name"] == "paper+observed"
    assert observed_report["catalog"]["observed_only_labels"] == [
        "Windows/PowerShell Compress-Archive"
    ]
    assert observed_report["catalog"]["preregistration"].endswith(
        "eval-002-heldout-preregistration.md"
    )
    assert "observed_rules.py" in observed_report["reproduction"]["classifier_sources_sha256"]
    assert "observed_extension" in observed_report["metrics"]["unique_sha256"]


# --- #74 round 2: two profiles may share a label ---------------------------------------


def test_same_label_tie_is_not_ambiguous():
    tied = [
        cand("Windows", "Bandizip", 0.8, "SUBSIDIARY"),
        cand("Windows", "Bandizip", 0.8, "SUBSIDIARY"),
        cand("Windows", "7-Zip", 0.4, "SUBSIDIARY"),
    ]
    assert ev.top_candidates(tied) == (0.8, ["Windows/Bandizip"])
    assert ev.decide_top1(tied) == ("Windows/Bandizip", "predicted")
    assert ev.decide_os(tied) == ("Windows", "predicted")


def test_different_label_tie_stays_ambiguous():
    tied = [
        cand("Windows", "Bandizip", 0.8, "SUBSIDIARY"),
        cand("Windows", "Bandizip", 0.8, "SUBSIDIARY"),
        cand("Windows", "Compressed folder", 0.8, "SUBSIDIARY"),
    ]
    assert ev.decide_top1(tied) == (None, ev.AMBIGUOUS)
    assert sorted(ev.top_candidates(tied)[1]) == ["Windows/Bandizip", "Windows/Compressed folder"]


# --- #74 round 2: runs of tree set "heldout2" are held-out runs too (amendment 2) --------


def test_heldout2_runs_use_the_heldout_truth_labels(tmp_path):
    d = tmp_path
    runs = [
        heldout_run(
            "run-w2",
            [
                heldout_sample(d, "run-w2", "winzip", "WinZip", b"W2"),
                heldout_sample(d, "run-w2", "compressed_folder", "Compressed folder", b"C2"),
            ],
            "Windows",
            "Windows",
            set_name="heldout2",
        ),
        heldout_run(
            "run-u2",
            [
                heldout_sample(d, "run-u2", "7zip", "7-Zip", b"U7"),
                heldout_sample(d, "run-u2", "compress", "Compress", b"U2"),
            ],
            "Linux",
            "Ubuntu",
            set_name="heldout2",
        ),
    ]
    predictor = stub({key: [] for key in (b"W2", b"C2", b"U7", b"U2")})
    results = ev.evaluate_samples(ev.load_catalogue(write_catalogue(d, runs)), d, predictor)
    truth = {(r.run_id, r.tool_id): r.truth for r in results}
    assert truth[("run-w2", "winzip")].label == "Windows/WinZip"
    assert truth[("run-w2", "compressed_folder")].label == "Windows/Compressed folder"
    assert truth[("run-u2", "7zip")].label == "Ubuntu/7-Zip"
    assert truth[("run-u2", "compress")].label == "Ubuntu/Compress"
    assert all(t.in_catalog for t in truth.values())


def test_heldout_sets_follow_the_generator_tree_sets():
    spec = importlib.util.spec_from_file_location(
        "prepare_heldout_for_sets", ROOT / "scripts/prepare_heldout.py"
    )
    trees = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(trees)
    assert set(ev.HELDOUT_SETS) == set(trees.TREE_SETS)


def test_confusion_matrix_adds_column_for_observed_only_prediction():
    """A paper-catalog truth predicted as an observed-only label must not raise KeyError (#78)."""
    observed_only = "Windows/PowerShell Compress-Archive"
    truth = ev.Truth("Windows", "Compressed folder", True, None, "sendto")
    row = ev.SampleResult(
        "run", "s1", "sendto", None, None, None, None, None, "aa",
        included=True, truth=truth, predicted=observed_only, outcome="wrong",
    )
    labels = ev.catalog_labels()
    assert observed_only not in labels

    block = ev.metric_block([row], labels, [observed_only])

    matrix = block["classification"]["confusion_matrix"]
    assert matrix["matrix"]["Windows/Compressed folder"][observed_only] == 1
    assert matrix["columns"][-3:] == [ev.UNKNOWN, ev.AMBIGUOUS, ev.ERROR]
    assert block["classification"]["tool_accuracy"] == ev._ratio(0, 1)
    # Without such a prediction the columns are exactly as before.
    expected = labels + [ev.UNKNOWN, ev.AMBIGUOUS, ev.ERROR]
    assert ev.confusion_matrix([], labels)["columns"] == expected
