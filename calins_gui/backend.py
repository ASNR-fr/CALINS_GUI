"""Application-facing wrapper around CALINS objects."""

from __future__ import annotations

import json
import os
from pathlib import Path

import calins as cl


class CalinsBackend:
    """Manage loaded CALINS objects and calculation results for the GUI."""

    def __init__(self) -> None:
        self.cases: list[cl.Case] = []
        self.covariances: list[cl.NDCovariances] = []
        self.case_paths: list[str] = []
        self.case_options: dict[str, dict] = {}
        self.cov_paths: list[str] = []
        self.application_indices: list[int] = []
        self.benchmark_indices: list[int] = []
        self.last_result: dict[str, object] = {}
        self.last_export_path: str | None = None
        self.uncertainty_results: list[dict] = []
        self.assimilation_results: list[dict] = []

    def add_sdf(self, path: str, **options) -> cl.Case:
        """Load an SDF file; ``options`` are the keyword arguments of ``cl.Case`` (reloaded if they changed)."""
        path = str(Path(path).resolve())
        if not os.path.exists(path):
            raise FileNotFoundError(path)
        existing = self.case_index_for_path(path)
        if existing is not None and options == self.case_options.get(path, {}):
            return self.cases[existing]
        case = cl.Case(sdf_path=path, **options)
        self.case_options[path] = options
        if existing is not None:
            self.cases[existing] = case
            return case
        self.cases.append(case)
        self.case_paths.append(path)
        return case

    def add_cov(self, path: str, fmt: str = "auto") -> cl.NDCovariances:
        path = str(Path(path).resolve())
        if not os.path.exists(path):
            raise FileNotFoundError(path)
        existing = self.cov_index_for_path(path)
        if existing is not None:
            return self.covariances[existing]
        covariance = cl.NDCovariances(input_path=path, format=fmt)
        self.covariances.append(covariance)
        self.cov_paths.append(path)
        return covariance

    def case_index_for_path(self, path: str) -> int | None:
        target = str(Path(path).resolve())
        return next(
            (i for i, value in enumerate(self.case_paths) if value == target), None
        )

    def cov_index_for_path(self, path: str) -> int | None:
        target = str(Path(path).resolve())
        return next(
            (i for i, value in enumerate(self.cov_paths) if value == target), None
        )

    def set_application_cases(self, indices: list[int]) -> None:
        self.application_indices = list(dict.fromkeys(indices))

    def set_benchmark_cases(self, indices: list[int]) -> None:
        self.benchmark_indices = list(dict.fromkeys(indices))

    def update_benchmark_response(
        self, index: int, response: float, uncertainty: float
    ) -> None:
        if uncertainty < 0:
            raise ValueError("Experimental uncertainty must be positive or zero.")
        case = self.cases[index]
        case.resp_expe = response
        case.sigma_resp_expe = uncertainty

    def get_iso_reac_lists(
        self, case_index: int
    ) -> tuple[list[tuple[int, int]], list[int], list[int]]:
        case = self.cases[case_index]
        return list(case.iso_reac_list), list(case.iso_list), list(case.reac_list)

    def get_selection_pairs(
        self, case_indices: list[int], cov_index: int | None = None
    ) -> list[tuple[int, int]]:
        pairs: set[tuple[int, int]] = set()
        for index in case_indices:
            pairs.update(self.cases[index].iso_reac_list)
        if cov_index is not None:
            pairs.update(self.covariances[cov_index].iso_reac_list)
        return sorted(pairs)

    def compute_comparison(
        self, first_index: int, second_index: int, cov_index: int, **filters
    ) -> dict[str, object]:
        first, second, covariance = (
            self.cases[first_index],
            self.cases[second_index],
            self.covariances[cov_index],
        )
        e = cl.calcul_E(first, second, return_partial=True, **filters)
        ck = cl.calcul_Ck(first, second, covariance, return_partial=True, **filters)
        ssr = cl.calcul_SSR(first, second, return_decomposition=True, **filters)
        g = cl.calcul_G(first, second, return_partial=True, **filters)
        result = {
            "first_index": first_index,
            "second_index": second_index,
            "E": e,
            "Ck": ck,
            "SSR": ssr,
            "G": g,
        }
        self.last_result["comparison"] = result
        return result

    def compute_uncertainty(self, appl_index: int, cov_index: int, **filters):
        result = cl.calcul_uncertainty(
            appl_case=self.cases[appl_index],
            cov_data=self.covariances[cov_index],
            **filters,
        )
        result_entry = {
            "result": result,
            "application_index": appl_index,
            "covariance_index": cov_index,
            "filters": filters,
        }
        self.uncertainty_results.append(result_entry)
        self.last_result["uncertainty"] = result
        return result

    def compute_assimilation(
        self, appl_index: int, bench_indices: list[int], cov_index: int, **filters
    ):
        result = cl.Assimilation(
            appl_case=self.cases[appl_index],
            benchmarks_list=[self.cases[index] for index in bench_indices],
            cov_data=self.covariances[cov_index],
            **filters,
        )
        result_entry = {
            "result": result,
            "application_index": appl_index,
            "benchmark_indices": bench_indices,
            "covariance_index": cov_index,
            "filters": filters,
        }
        self.assimilation_results.append(result_entry)
        self.last_result["assimilation"] = result
        return result

    def export_html(self, result: object, output_path: str, **kwargs) -> str:
        if not hasattr(result, "export_to_html"):
            raise ValueError("This result cannot be exported to HTML.")
        result.export_to_html(output_html_path=output_path, **kwargs)
        self.last_export_path = (
            output_path if output_path.endswith(".html") else f"{output_path}.html"
        )
        return self.last_export_path

    def export_assimilation_delta_mu(
        self, assimilation_index: int, output_path: str
    ) -> str:
        """Export delta_mu vector to CSV."""
        import numpy as np

        assimilation = self.assimilation_results[assimilation_index]["result"]
        delta_mu = assimilation.delta_mu
        np.savetxt(output_path, delta_mu, delimiter=",", header="delta_mu", comments="")
        self.last_export_path = output_path
        return output_path

    def export_assimilation_cov_mat_delta(
        self, assimilation_index: int, output_path: str
    ) -> str:
        """Export cov_mat_delta (sparse matrix) to CSV."""
        import numpy as np

        assimilation = self.assimilation_results[assimilation_index]["result"]
        cov_mat_delta = (
            assimilation.cov_mat_delta.toarray()
            if hasattr(assimilation.cov_mat_delta, "toarray")
            else assimilation.cov_mat_delta
        )
        np.savetxt(output_path, cov_mat_delta, delimiter=",", header="cov_mat_delta")
        self.last_export_path = output_path
        return output_path

    def export_assimilation_bench_list(
        self, assimilation_index: int, output_path: str
    ) -> str:
        """Export bench_list DataFrame to CSV."""
        assimilation = self.assimilation_results[assimilation_index]["result"]
        assimilation.bench_list.to_csv(output_path, index=False)
        self.last_export_path = output_path
        return output_path

    def export_assimilation_iso_reac_list(
        self, assimilation_index: int, output_path: str
    ) -> str:
        """Export iso_reac_list to JSON."""
        import json

        assimilation = self.assimilation_results[assimilation_index]["result"]
        iso_reac_list = [
            (int(iso), int(reac)) for iso, reac in assimilation.iso_reac_list
        ]
        with open(output_path, "w") as f:
            json.dump(iso_reac_list, f, indent=2)
        self.last_export_path = output_path
        return output_path

    def save_state(self, path: str) -> str:
        state = {
            "case_paths": self.case_paths,
            "cov_paths": self.cov_paths,
            "cov_formats": [covariance.format for covariance in self.covariances],
            "case_options": self.case_options,
            "application_indices": self.application_indices,
            "benchmark_indices": self.benchmark_indices,
            "benchmark_responses": {
                str(index): [
                    self.cases[index].resp_expe,
                    self.cases[index].sigma_resp_expe,
                ]
                for index in self.benchmark_indices
            },
        }
        with open(path, "w", encoding="utf-8") as project_file:
            json.dump(state, project_file, indent=2)
        return path

    def load_state(self, path: str) -> dict:
        with open(path, "r", encoding="utf-8") as project_file:
            state = json.load(project_file)
        self.__init__()
        for case_path in state.get("case_paths", []):
            self.add_sdf(case_path, **state.get("case_options", {}).get(case_path, {}))
        cov_formats = state.get("cov_formats", [])
        for position, covariance_path in enumerate(state.get("cov_paths", [])):
            self.add_cov(
                covariance_path,
                cov_formats[position] if position < len(cov_formats) else "auto",
            )
        self.application_indices = state.get("application_indices", [])
        self.benchmark_indices = state.get("benchmark_indices", [])
        for raw_index, values in state.get("benchmark_responses", {}).items():
            index = int(raw_index)
            if (
                index < len(self.cases)
                and len(values) == 2
                and all(value is not None for value in values)
            ):
                self.update_benchmark_response(
                    index, float(values[0]), float(values[1])
                )
        return state
