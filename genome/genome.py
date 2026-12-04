import csv
from pathlib import Path
from typing import Any

import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape

BASE_DIR = Path(__file__).resolve().parent.parent
ENCODING = "utf-8"


def _load_yaml(path):
    with open(path, encoding=ENCODING) as yaml_file:
        return yaml.safe_load(yaml_file)


class GenomeReport:
    """Genome report."""

    conf: dict[Any, Any]
    report: dict[Any, Any]
    snp: dict[Any, Any]
    labels: dict[Any, Any]
    genoma_data: dict[Any, Any]

    def __init__(self, genome_file, output="my_report", lang="es"):
        """Init."""
        self.conf = {
            "genome_file": genome_file,
            "lang": lang,
            "output_name": output,
            "report": BASE_DIR / "data" / lang / "report.yml",
            "snp": BASE_DIR / "data" / lang / "snp.yml",
            "labels": BASE_DIR / "data" / lang / "labels.yml",
        }
        self.load_files()

    def render(self, context, template="report.html"):
        """Make report to html."""
        result = (
            Environment(
                loader=FileSystemLoader(BASE_DIR / "template"),
                autoescape=select_autoescape(),
            )
            .get_template(template)
            .render(context)
        )
        with open(
            "{}.html".format(self.conf["output_name"]), "w", encoding=ENCODING
        ) as output_file:
            output_file.write(result)

    def load_files(self):
        """Load all files YAML and CSV."""
        self.report = _load_yaml(self.conf["report"])
        self.snp = _load_yaml(self.conf["snp"])
        self.labels = _load_yaml(self.conf["labels"])
        with open(
            self.conf["genome_file"], encoding=ENCODING, newline=""
        ) as genome_file:
            self.genoma_data = list(csv.reader(genome_file, delimiter="\t"))
        self.genoma_data = [x for x in self.genoma_data if len(x) == 4][1:]
        data_tmp = {}
        for data in self.genoma_data:
            data_tmp[data[0]] = [data[1], data[3]]
        self.genoma_data = data_tmp

    def search_alelo(self, genotype_results, g):
        """Detect alelo for example -C."""
        g = g.replace("-", "")
        for genotype in genotype_results:
            if "-" in genotype:
                alelo = genotype.replace("-", "")
                if len(alelo) == 1 and alelo == g:
                    return genotype_results[genotype]
        return False

    def _count_good_bad(self, good, bad, result):
        if result is True:
            good += 1
        elif result is False:
            bad += 1
        return good, bad

    def _check_repute(self, good, bad) -> bool | None:
        if good > bad:
            return True
        if bad > good:
            return False
        return None

    def _make_return(self, result, good, bad, total):
        if len(result) <= 0:
            return {
                "snp": False,
                "repute": False,
                "good": good,
                "bad": bad,
                "total": total,
            }
        repute = self._check_repute(good, bad)
        return {
            "snp": result,
            "repute": repute,
            "good": good,
            "bad": bad,
            "total": total,
        }

    def _check_snp(self, snp_list):
        result = []
        good = bad = total = 0
        for snp in snp_list:
            genotype_info = self.genoma_data.get(snp)
            if genotype_info:
                genotype_results = self.snp.get(snp)
                if genotype_results:
                    result_info = genotype_results.get(genotype_info[1])
                    if not result_info:
                        result_info = self.search_alelo(
                            genotype_results, genotype_info[1]
                        )
                    if result_info:
                        result.append(
                            {
                                "snp": snp,
                                "chromosome": genotype_info[0],
                                "genotype": genotype_info[1],
                                "info": result_info[0],
                                "repute": result_info[1],
                            }
                        )
                        good, bad = self._count_good_bad(good, bad, result_info[1])
                        total += 1
        return self._make_return(result, good, bad, total)

    def make_report(self):
        """Create custom report."""
        result = {}
        for category in self.report:
            category_data = self.report[category]
            result[category] = {
                "title": category_data["title"],
                "icon": category_data["icon"],
                "data": [],
            }
            for test_data in category_data["data"]:
                test_result = {"title": test_data["title"]}
                test_result["total_snp"] = len(test_data["snp"])
                test_result.update(self._check_snp(test_data["snp"]))
                if test_result["snp"] and test_data.get("icon_result"):
                    test_result["icon"] = test_data["icon_result"].get(
                        test_result["repute"], False
                    )
                if test_result["snp"]:
                    result[category]["data"].append(test_result)
                elif test_data.get("default"):
                    test_result["default"] = test_data["default"]
                    test_result["repute"] = True
                    result[category]["data"].append(test_result)
                else:
                    test_result["default"] = self.labels["no_results"]
                    test_result["repute"] = None
                    result[category]["data"].append(test_result)
        self.render(
            {"result": result, "labels": self.labels, "lang": self.conf["lang"]}
        )
