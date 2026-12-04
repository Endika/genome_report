import html
import sys
from pathlib import Path

import pytest
import yaml

import report
from genome import GenomeReport

DEMO = Path(__file__).resolve().parent.parent / "demo" / "male01.txt"
DEMOS = sorted(DEMO.parent.glob("*.txt"))


@pytest.mark.parametrize(
    "lang, categories, snp_result",
    [
        (
            "es",
            ["Salud", "Enfermedades", "Social", "Rasgos", "Dieta"],
            "Alteraci&oacute;n del rendimiento muscular, posible corredor.",
        ),
        (
            "en",
            ["Health", "Diseases", "Social", "Features", "Diet"],
            "Alteration of muscle performance, possible runner.",
        ),
    ],
)
def test_report_over_demo_genome(tmp_path, monkeypatch, lang, categories, snp_result):
    monkeypatch.chdir(tmp_path)

    GenomeReport(str(DEMO), output="report", lang=lang).make_report()

    html = (tmp_path / "report.html").read_text(encoding="utf-8")
    for category in categories:
        assert f"{category} <span" in html
    assert "rs1815739" in html
    assert snp_result in html


SPANISH_LABELS = [
    "Informe",
    "analizadas",
    "Malas",
    "Buenas",
    "encontradas",
    "Cromosoma",
    "Tu genotipo",
    "No hay resultados",
]


def test_english_report_has_no_spanish_labels(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    GenomeReport(str(DEMO), output="report", lang="en").make_report()

    html = (tmp_path / "report.html").read_text(encoding="utf-8")
    assert '<html lang="en">' in html
    for label in [
        "Genetic report",
        "analysed",
        "Bad:",
        "Good:",
        "found:",
        "Chromosome",
        "Your genotype",
    ]:
        assert label in html
    for label in SPANISH_LABELS:
        assert label not in html


@pytest.mark.parametrize("genome", DEMOS, ids=lambda p: p.stem)
def test_english_report_has_no_spanish_characters(tmp_path, monkeypatch, genome):
    monkeypatch.chdir(tmp_path)

    GenomeReport(str(genome), output="report", lang="en").make_report()

    text = html.unescape((tmp_path / "report.html").read_text(encoding="utf-8"))
    assert not set(text) & set("áéíóúñÁÉÍÓÚÑ¿¡´")


@pytest.mark.parametrize("lang", ["es", "en"])
def test_every_snp_result_is_good_bad_or_neutral(lang):
    snp_file = DEMO.parent.parent / "data" / lang / "snp.yml"
    snps = yaml.safe_load(snp_file.read_text(encoding="utf-8"))

    invalid = [
        (rsid, genotype, result[1])
        for rsid, genotypes in snps.items()
        for genotype, result in genotypes.items()
        if result[1] not in (True, False, None)
    ]
    assert invalid == []


def test_help_prints_the_usage_and_exits(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["report.py"])

    with pytest.raises(SystemExit) as exit_info:
        report._print_help()

    assert exit_info.value.code == 2
    assert capsys.readouterr().out == (
        "report.py -g <genome_file.txt> [-o my_report_name] [-l es]\n"
    )


@pytest.mark.parametrize(
    "argv, expected",
    [
        (
            ["-g", "a.txt"],
            {"genome_file": "a.txt", "output": "my_report", "lang": "es"},
        ),
        (
            ["--genome", "a.txt"],
            {"genome_file": "a.txt", "output": "my_report", "lang": "es"},
        ),
        (
            ["-g", "a", "-o", "out", "-l", "en"],
            {"genome_file": "a", "output": "out", "lang": "en"},
        ),
        (
            ["-g", "a", "--output", "out", "--lang", "en"],
            {"genome_file": "a", "output": "out", "lang": "en"},
        ),
    ],
)
def test_get_opt_fills_the_configuration(argv, expected):
    conf = {"genome_file": False, "output": "my_report", "lang": "es"}

    report.get_opt(argv, conf)

    assert conf == expected


@pytest.mark.parametrize(
    "argv", [[], ["-o", "out"], ["-h"], ["-x"], ["-X", "-g", "a.txt"], ["-g"]]
)
def test_get_opt_prints_help_without_a_valid_genome_option(argv):
    with pytest.raises(SystemExit) as exit_info:
        report.get_opt(
            argv, {"genome_file": False, "output": "my_report", "lang": "es"}
        )

    assert exit_info.value.code == 2


@pytest.fixture
def made_reports(monkeypatch):
    calls = []

    class FakeGenomeReport:
        def __init__(self, genome_file, output, lang):
            self.args = (genome_file, output, lang)

        def make_report(self):
            calls.append(self.args)

    monkeypatch.setattr(report, "GenomeReport", FakeGenomeReport)
    return calls


@pytest.mark.parametrize(
    "argv, expected",
    [
        (["-g", "a.txt"], ("a.txt", "my_report", "es")),
        (["-g", "a.txt", "-o", "out", "-l", "en"], ("a.txt", "out", "en")),
    ],
)
def test_main_makes_the_report(made_reports, argv, expected):
    report.main(argv)

    assert made_reports == [expected]


def test_main_without_a_genome_prints_help(made_reports):
    with pytest.raises(SystemExit) as exit_info:
        report.main([])

    assert exit_info.value.code == 2
    assert made_reports == []
