import ast
import unittest
from pathlib import Path


MAIN_PATH = Path(__file__).resolve().parents[1] / "main.py"


class AppMetadataTests(unittest.TestCase):
    def test_fastapi_public_metadata_uses_savannaz_lion(self):
        tree = ast.parse(MAIN_PATH.read_text(encoding="utf-8"), filename=str(MAIN_PATH))
        app_calls = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "FastAPI"
        ]
        self.assertEqual(len(app_calls), 1)

        metadata = {
            keyword.arg: ast.literal_eval(keyword.value)
            for keyword in app_calls[0].keywords
            if keyword.arg in {"title", "description", "version"}
        }
        self.assertEqual(metadata["title"], "SAVANNAZ Lion API")
        self.assertEqual(
            metadata["description"],
            "API do centro de governo e orquestração de automações SAVANNAZ.",
        )
        self.assertEqual(metadata["version"], "1.0.0")


if __name__ == "__main__":
    unittest.main()
