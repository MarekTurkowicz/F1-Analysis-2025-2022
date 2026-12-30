"""Osobny test integracyjny. Wymaga działającego kernela Jupyter."""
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
        for name in ("run_pipeline.py", "requirements.txt"):
            shutil.copy2(PROJECT / name, project)
        notebook = workspace / "run_pipeline.ipynb"
        shutil.copy2(PROJECT / "notebooks" / notebook.name, notebook)
        book = nbformat.read(notebook, as_version=4)
        nbformat.validate(book)
        assert not any(c.get("outputs") for c in book.cells)
        root = workspace / "data"

        def execute(source=notebook, **parameters):
            result = papermill.execute_notebook(
                str(source), str(workspace / "executed.ipynb"), parameters=parameters,
                cwd=str(workspace), kernel_name="python3", progress_bar=False,
            )
            return "".join(output.get("text", "") for cell in result.cells for output in cell.get("outputs", []))

        shared = {"PROJECT_DIR": str(project), "DATA_ROOT": str(root), "CONFIG": "config/synthetic.toml"}
        first = execute(STAGES=["03_preprocessing"], **shared)
        assert "table | wykonano" in first and "Gotowe" in first, first
        second = execute(STAGES=["03_preprocessing"], **shared)
        assert "table | pominięto" in second and "wykonano" not in second, second
        trained = execute(STAGES=["07_inference"], **shared)
        assert "Model demonstracyjny" in trained, trained
        directory = root / "artifacts/synthetic-v1"
        # Osobny kernel predykcji nie ma dostępu do zbioru uczącego.
        shutil.move(directory / "dataset", workspace / "saved_dataset")
        model = directory / "train/model.joblib"
        before = model.stat().st_mtime_ns
        demo = execute(PROJECT / "notebooks/predict.ipynb", project_dir=str(project), data_root=str(root))
        assert "Liczba prognoz 2" in demo, demo
        assert model.stat().st_mtime_ns == before
        print("OK • wybór etapów, wznowienie, model i predykcja bez treningu")


if __name__ == "__main__":
    main()
