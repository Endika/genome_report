import os
import subprocess
import sys

import pytest

from genome import GenomeReport
from genome.genome import BASE_DIR

DEMO = BASE_DIR / "demo" / "male01.txt"


@pytest.fixture
def genome_report():
    return GenomeReport.__new__(GenomeReport)


@pytest.fixture
def no_loading(monkeypatch):
    monkeypatch.setattr(GenomeReport, "load_files", lambda self: None)


def test_init_defaults_to_spanish_my_report(no_loading):
    genome_report = GenomeReport(str(DEMO))

    assert genome_report.conf == {
        "genome_file": str(DEMO),
        "lang": "es",
        "output_name": "my_report",
        "report": BASE_DIR / "data" / "es" / "report.yml",
        "snp": BASE_DIR / "data" / "es" / "snp.yml",
        "labels": BASE_DIR / "data" / "es" / "labels.yml",
    }


def test_init_uses_given_output_and_language(no_loading):
    genome_report = GenomeReport(str(DEMO), output="mine", lang="en")

    assert genome_report.conf["output_name"] == "mine"
    assert genome_report.conf["lang"] == "en"
    assert genome_report.conf["labels"] == BASE_DIR / "data" / "en" / "labels.yml"


def test_load_files_keeps_chromosome_and_genotype_of_each_snp(tmp_path):
    genome_file = tmp_path / "genome.txt"
    genome_file.write_text(
        "# comment line\n"
        "# rsid\tchromosome\tposition\tgenotype\n"
        "rs1\t1\t100\tAA\n"
        "rs2\tX\t200\t--\n"
        "broken\trow\n",
        encoding="utf-8",
    )

    genome_report = GenomeReport(str(genome_file))

    assert genome_report.genoma_data == {
        "rs1": ["1", "AA"],
        "rs2": ["X", "--"],
    }


def test_load_files_reads_the_language_data(tmp_path):
    genome_file = tmp_path / "genome.txt"
    genome_file.write_text("rsid\tchromosome\tposition\tgenotype\n", encoding="utf-8")

    genome_report = GenomeReport(str(genome_file), lang="en")

    assert genome_report.labels["no_results"] == "No results meet the criteria."
    assert genome_report.report["health"]["title"] == "Health"
    assert "rs1815739" in genome_report.snp


def test_render_writes_the_template_to_the_output_file(
    tmp_path, monkeypatch, genome_report
):
    monkeypatch.chdir(tmp_path)
    genome_report.conf = {"output_name": "mine"}

    genome_report.render({"result": {}, "labels": {}, "lang": "es"})

    assert '<html lang="es">' in (tmp_path / "mine.html").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "genotype, expected",
    [
        ("C", [None, True]),
        ("C-", [None, True]),
        ("-C", [None, True]),
        ("T", [None, False]),
        ("A", False),
        ("CC", False),
        ("--", False),
    ],
)
def test_search_alelo_matches_single_allele_genotypes(
    genome_report, genotype, expected
):
    genotype_results = {"-C": [None, True], "-T": [None, False], "AA": [None, None]}

    assert genome_report.search_alelo(genotype_results, genotype) == expected


def test_search_alelo_ignores_double_allele_genotypes_with_a_dash(genome_report):
    assert genome_report.search_alelo({"-CC": ["x", True]}, "CC") is False


@pytest.mark.parametrize(
    "result, expected",
    [(True, (3, 2)), (False, (2, 3)), (None, (2, 2)), ("other", (2, 2))],
)
def test_count_good_bad(genome_report, result, expected):
    assert genome_report._count_good_bad(2, 2, result) == expected


@pytest.mark.parametrize(
    "good, bad, expected",
    [(2, 1, True), (1, 2, False), (1, 1, None), (0, 0, None)],
)
def test_check_repute(genome_report, good, bad, expected):
    assert genome_report._check_repute(good, bad) is expected


def test_make_return_without_results_is_neutral_false(genome_report):
    assert genome_report._make_return([], 1, 2, 3) == {
        "snp": False,
        "repute": False,
        "good": 1,
        "bad": 2,
        "total": 3,
    }


def test_make_return_with_results_reports_the_repute(genome_report):
    assert genome_report._make_return(["x"], 2, 1, 3) == {
        "snp": ["x"],
        "repute": True,
        "good": 2,
        "bad": 1,
        "total": 3,
    }


@pytest.fixture
def genome_with_snps(genome_report):
    genome_report.conf = {"lang": "es"}
    genome_report.genoma_data = {
        "rs1": ["1", "AA"],
        "rs2": ["2", "C-"],
        "rs3": ["3", "GG"],
        "rs4": ["4", "TT"],
    }
    genome_report.snp = {
        "rs1": {"AA": ["first", True], "GG": ["other", False]},
        "rs2": {"-C": ["second", False]},
        "rs3": {"AA": ["nope", True]},
        "rs5": {"AA": ["unread", True]},
    }
    return genome_report


def test_check_snp_collects_matches_and_counts(genome_with_snps):
    result = genome_with_snps._check_snp(["rs1", "rs2", "rs3", "rs4", "rs5", "rs6"])

    assert result == {
        "snp": [
            {
                "snp": "rs1",
                "chromosome": "1",
                "genotype": "AA",
                "info": "first",
                "repute": True,
            },
            {
                "snp": "rs2",
                "chromosome": "2",
                "genotype": "C-",
                "info": "second",
                "repute": False,
            },
        ],
        "repute": None,
        "good": 1,
        "bad": 1,
        "total": 2,
    }


def test_check_snp_without_matches_is_empty(genome_with_snps):
    assert genome_with_snps._check_snp(["rs3", "rs4", "rs6"]) == {
        "snp": False,
        "repute": False,
        "good": 0,
        "bad": 0,
        "total": 0,
    }


def test_check_snp_does_not_count_neutral_results(genome_with_snps):
    genome_with_snps.snp["rs1"]["AA"] = ["neutral", None]

    result = genome_with_snps._check_snp(["rs1"])

    assert (result["good"], result["bad"], result["total"]) == (0, 0, 1)
    assert result["repute"] is None


@pytest.fixture
def rendered(genome_with_snps):
    genome_with_snps.labels = {"no_results": "nothing"}
    genome_with_snps.report = {
        "cat": {
            "title": "Category",
            "icon": "star",
            "data": [
                {
                    "title": "Found",
                    "snp": ["rs1", "rs3"],
                    "icon_result": {True: "up", False: "down"},
                },
                {"title": "Plain", "snp": ["rs1"]},
                {"title": "Defaulted", "snp": ["rs4"], "default": "fine"},
                {"title": "Empty", "snp": ["rs4", "rs6"]},
                {
                    "title": "Unmatched icon",
                    "snp": ["rs2"],
                    "icon_result": {True: "up"},
                },
            ],
        }
    }
    captured = []
    genome_with_snps.render = captured.append
    genome_with_snps.make_report()
    (context,) = captured
    return context


def test_make_report_passes_labels_and_language_to_render(rendered):
    assert rendered["labels"] == {"no_results": "nothing"}
    assert rendered["lang"] == "es"
    assert list(rendered["result"]) == ["cat"]
    assert rendered["result"]["cat"]["title"] == "Category"
    assert rendered["result"]["cat"]["icon"] == "star"


def test_make_report_adds_the_icon_of_the_repute(rendered):
    found, plain, _, _, unmatched = rendered["result"]["cat"]["data"]

    assert found["icon"] == "up"
    assert "icon" not in plain
    assert unmatched["icon"] is False


def test_make_report_keeps_the_totals_and_snp_results(rendered):
    found = rendered["result"]["cat"]["data"][0]

    assert found["title"] == "Found"
    assert found["total_snp"] == 2
    assert found["repute"] is True
    assert (found["good"], found["bad"], found["total"]) == (1, 0, 1)
    assert [r["snp"] for r in found["snp"]] == ["rs1"]


def test_make_report_uses_the_default_text_when_there_are_no_results(rendered):
    defaulted = rendered["result"]["cat"]["data"][2]

    assert defaulted["default"] == "fine"
    assert defaulted["repute"] is True
    assert defaulted["snp"] is False
    assert defaulted["total_snp"] == 1


def test_make_report_falls_back_to_the_no_results_label(rendered):
    empty = rendered["result"]["cat"]["data"][3]

    assert empty["default"] == "nothing"
    assert empty["repute"] is None
    assert empty["total_snp"] == 2
    assert "icon" not in empty


def test_load_files_keeps_line_breaks_inside_quoted_fields(tmp_path):
    genome_file = tmp_path / "genome.txt"
    genome_file.write_bytes(b'# header\trow\twith\tfour\nrs1\t1\t100\t"A\r\nB"\n')

    genome_report = GenomeReport(str(genome_file))

    assert genome_report.genoma_data == {"rs1": ["1", "A\r\nB"]}


def test_report_is_read_and_written_as_utf8_whatever_the_locale(tmp_path):
    genome_file = tmp_path / "genome.txt"
    genome_file.write_text(
        "# rsid\tchromosome\tposition\tgenotype\n# ñ\tá\tí\tó\n",
        encoding="utf-8",
    )
    script = (
        "import sys; from genome import GenomeReport;"
        "GenomeReport(sys.argv[1]).make_report()"
    )
    env = {
        **os.environ,
        "PYTHONPATH": str(BASE_DIR),
        "LC_ALL": "C",
        "PYTHONUTF8": "0",
        "PYTHONCOERCECLOCALE": "0",
    }

    subprocess.run(
        [sys.executable, "-c", script, str(genome_file)],
        cwd=tmp_path,
        env=env,
        check=True,
    )

    assert "Informe gen" in (tmp_path / "my_report.html").read_text(encoding="utf-8")
