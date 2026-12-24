"""Osobny test integracyjny. Wymaga działającego kernela Jupyter."""
import json
import shutil
import tempfile
from pathlib import Path

import nbformat
import papermill

PROJECT = Path(__file__).resolve().parents[1]


def main():
    with tempfile.TemporaryDirectory() as temp:
        workspace = Path(temp)
        project = workspace / "f1-project"
        project.mkdir()
        for name in ("config", "src"):
            shutil.copytree(PROJECT / name, project / name, ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("run_pipeline.py", "requirements.txt", "requirements-ml.txt"):
            shutil.copy2(PROJECT / name, project)
        notebook = workspace / "run_pipeline.ipynb"
        shutil.copy2(PROJECT / "notebooks" / notebook.name, notebook)
        book = nbformat.read(notebook, as_version=4)
        nbformat.validate(book)
        assert not any(c.get("outputs") for c in book.cells)
        root = workspace / "data"
        outputs = root / "artifacts/demo-v1"
        summary = outputs / "summary/2025/demo/summary.json"

        def execute(source=notebook, **parameters):
            result = papermill.execute_notebook(
                str(source), str(workspace / "executed.ipynb"),
                parameters={"project_dir": str(project), "data_root": str(root), **parameters},
                cwd=str(workspace), kernel_name="python3", progress_bar=False,
            )
            logs = "".join(
                output.get("text", "")
                for cell in result.cells for output in cell.get("outputs", [])
            )
            return logs

        first = execute()
        report = json.loads(summary.read_text(encoding="utf-8"))
        assert "laps | wykonano" in first and "summary | wykonano" in first, first
        assert report["total_laps"] == 12
        assert report["drivers"][0] == {"DriverId": "AAA", "count": 2, "median_s": 90.351}
        assert report["drivers"][1] == {"DriverId": "BBB", "count": 4, "median_s": 90.2545}
        manifests = {p: p.read_bytes() for p in outputs.rglob("manifest.json")}
        assert len(manifests) == 2

        second = execute()
        reused = json.loads(summary.read_text(encoding="utf-8"))
        assert "laps | pominięto" in second and "summary | pominięto" in second, second
        assert reused == report and all(p.read_bytes() == data for p, data in manifests.items())

        config = project / "config/demo.toml"
        config.write_text(config.read_text(encoding="utf-8").replace("min_laps = 2", "min_laps = 3"),
                          encoding="utf-8")
        third = execute()
        changed = json.loads(summary.read_text(encoding="utf-8"))
        assert "laps | pominięto" in third and "summary | wykonano" in third, third
        assert changed["drivers"][0]["median_s"] is None
        dataset = execute(config_file="config/synthetic.toml", stage="dataset")
        assert "Podziały walidacyjne 3" in dataset, dataset
        splits = root / "artifacts/synthetic-v1/splits/splits.json"
        groups = json.loads(splits.read_text(encoding="utf-8"))
        assert len(groups["folds"]) == 3 and not groups["test"]
        trained = execute(config_file="config/synthetic.toml", stage="train")
        assert "Model do demonstracji" in trained, trained
        directory = root / "artifacts/synthetic-v1"
        # Osobny kernel predykcji nie ma dostępu do zbioru uczącego.
        shutil.move(directory / "dataset", workspace / "saved_dataset")
        model = directory / "train/model.joblib"
        before = model.stat().st_mtime_ns
        demo = execute(PROJECT / "notebooks/predict.ipynb")
        assert "Liczba prognoz 2" in demo, demo
        assert model.stat().st_mtime_ns == before
        print("OK • sześć kerneli, wznowienie, zbiór rozwojowy, ML i predykcja bez treningu")


if __name__ == "__main__":
    main()
