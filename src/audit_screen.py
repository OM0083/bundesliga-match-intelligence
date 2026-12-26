"""Optional audit console. Install textual and run python -m src.audit_screen."""

import asyncio
from textual.app import App, ComposeResult
from textual.widgets import DataTable, Static
from .db import execute


class Audit(App):
    CSS = """
    Screen {background: #0d2130;}
    Static {background: #046356; color: white; padding: 1 2; text-style: bold;}
    DataTable {height: 1fr; margin: 1 2;}
    """

    def compose(self) -> ComposeResult:
        yield Static("MATCHDAY   /   PostgreSQL   /   " + self.caption_text)
        yield DataTable(zebra_stripes=True)

    def on_mount(self):
        data = execute(self.statement, True)
        table = self.query_one(DataTable)
        table.add_columns(*data[0].keys())
        table.add_rows([[str(x) for x in row.values()] for row in data])
        table.show_cursor = False


async def capture():
    for name, sql, height in [
        (
            "etl_run_log",
            "select run_id,pipeline_step,started_at::time(0),finished_at::time(0),status,rows_loaded from etl_run_log order by run_id desc limit 16",
            23,
        ),
        (
            "dq_results",
            "select run_id,rule_name,table_name,severity,passed,failed_rows from dq_results where run_id=(select max(run_id) from dq_results) order by check_id",
            25,
        ),
    ]:
        app = Audit()
        app.caption_text = name
        app.statement = sql
        async with app.run_test(size=(100, height)) as pilot:
            await pilot.pause()
            app.save_screenshot(name + ".svg", "docs")


if __name__ == "__main__":
    asyncio.run(capture())
