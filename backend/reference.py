"""Three bounded application contracts. Workers fill two independently tested expressions."""

from dataclasses import dataclass
from html import escape
from pathlib import Path

from .provider import Specification

TEMPLATE = Path(__file__).resolve().parents[1] / "templates" / "reference"
MARKERS = {"backend": "SUMMARY_EXPRESSION", "frontend": "FILTER_EXPRESSION"}
PROMPTS = {
    "backend": 'Return JSON with only one key "expression" containing a valid Python expression. The only variable is rows, a list of dicts. Use a generator expression inside sum().',
    "frontend": 'Return JSON with only one key "expression" containing a JavaScript boolean expression for an array filter. Available variables: item and query. No function wrapper.',
}


@dataclass(frozen=True)
class Blueprint:
    entity: str
    fields: str
    inputs: str
    label: str
    search: str
    instruction: str
    fixture: str

    def task(self, role):
        if role == "backend":
            return self.instruction
        return f"Return true if item.{self.search}.toLowerCase() includes query."

    def example(self, role):
        if role == "backend":
            return self.fixture
        return f"item.{self.search}.toLowerCase().includes(query)"


BLUEPRINTS = {
    "todo": Blueprint(
        "Task(id:int,title:str,done:bool)",
        """title: str = Field(min_length=1, max_length=120)
    done: bool = False""",
        """<label>Task<input name="title" required maxlength="120"></label>
<label>Done<input name="done" type="checkbox"></label>""",
        "Open tasks",
        "title",
        "Count one for each item in rows if not item['done'].",
        "sum(1 for item in rows if not item['done'])",
    ),
    "expense": Blueprint(
        "Expense(id:int,title:str,category:str,amount_cents:int)",
        """title: str = Field(min_length=1, max_length=120)
    category: str = Field(min_length=1, max_length=60)
    amount_cents: int = Field(gt=0, le=999999999)""",
        """<label>Description<input name="title" required maxlength="120"></label>
<label>Category<input name="category" required maxlength="60"></label>
<label>Amount<input name="amount_cents" type="number" required min="0.01" max="9999999.99" step="0.01"></label>""",
        "Total spent",
        "category",
        "Compute sum of item['amount_cents'] for each item in rows.",
        "sum(item['amount_cents'] for item in rows)",
    ),
    "inventory": Blueprint(
        "Product(id:int,name:str,quantity:int,threshold:int)",
        """name: str = Field(min_length=1, max_length=120)
    quantity: int = Field(ge=0, le=999999999)
    threshold: int = Field(ge=0, le=999999999)""",
        """<label>Product<input name="name" required maxlength="120"></label>
<label>Quantity<input name="quantity" type="number" min="0" max="999999999" required></label>
<label>Low at<input name="threshold" type="number" min="0" max="999999999" required></label>""",
        "Low stock",
        "name",
        "Count one for each item in rows if item['quantity'] <= item['threshold'].",
        "sum(1 for item in rows if item['quantity'] <= item['threshold'])",
    ),
}


def reference_starter(spec: Specification):
    blueprint = BLUEPRINTS[spec.template]
    api = (TEMPLATE / "app.py.in").read_text(encoding="utf-8")
    page = (TEMPLATE / "index.html").read_text(encoding="utf-8")
    return {
        "app.py": api.replace("ITEM_FIELDS", blueprint.fields),
        "index.html": page.replace("PROJECT_KIND", spec.template)
        .replace("INPUT_FIELDS", blueprint.inputs)
        .replace("SEARCH_LABEL", "Search by " + blueprint.search)
        .replace("SUMMARY_LABEL", blueprint.label)
        .replace("PROJECT_TITLE", escape(spec.title)),
    }
