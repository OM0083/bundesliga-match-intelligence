from pathlib import Path
from streamlit.testing.v1 import AppTest


def test_all_pages():
    app = AppTest.from_file(str(Path("app.py").resolve()), default_timeout=40).run()
    for page in app.radio[0].options:
        app.radio[0].set_value(page).run()
        assert not app.exception, page
