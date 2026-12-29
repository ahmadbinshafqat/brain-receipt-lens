import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import List


@dataclass
class ParsedLineItem:
    name: str
    quantity: Decimal
    unit_price: Decimal
    amount: Decimal
    category: str


@dataclass
class ParsedReceipt:
    merchant: str
    total: Decimal
    tax: Decimal
    currency: str
    items: List[ParsedLineItem]


MONEY_RE = re.compile(r"-?\$?\d{1,5}(?:,\d{3})*(?:\.\d{2})")
SKIP_WORDS = {
    "subtotal", "sub total", "total", "tax", "sales tax", "amount due", "balance", "change",
    "cash", "visa", "mastercard", "amex", "discover", "debit", "credit", "card", "tender",
    "payment", "approved", "auth", "invoice", "receipt", "thank", "server", "table"
}
CATEGORY_KEYWORDS = {
    "Groceries": ["milk", "bread", "egg", "banana", "apple", "lettuce", "chicken", "beef", "pork", "rice", "beans", "cheese", "yogurt", "coffee", "tea", "orange", "tomato", "potato", "market", "grocery"],
    "Dining": ["burger", "pizza", "taco", "sandwich", "salad", "fries", "restaurant", "cafe", "latte", "espresso", "meal", "soup", "sushi"],
    "Household": ["paper", "towel", "detergent", "soap", "cleaner", "trash", "battery", "foil", "tissue", "napkin"],
    "Health & Personal Care": ["shampoo", "conditioner", "toothpaste", "medicine", "vitamin", "lotion", "pharmacy", "deodorant", "razor"],
    "Transportation": ["gas", "fuel", "diesel", "parking", "toll", "uber", "lyft", "taxi", "metro", "transit"],
    "Office": ["paperclips", "notebook", "pen", "printer", "staples", "folder", "envelope", "ink"],
    "Entertainment": ["movie", "ticket", "game", "book", "music", "streaming"],
}


def dec(value) -> Decimal:
    cleaned = str(value).replace("$", "").replace(",", "").strip()
    try:
        return Decimal(cleaned).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        return Decimal("0.00")


def parse_receipt_text(text: str) -> ParsedReceipt:
    lines = [clean_line(line) for line in text.splitlines()]
    lines = [line for line in lines if line]
    merchant = detect_merchant(lines)
    tax = detect_labeled_amount(lines, ["tax", "sales tax", "gst", "hst", "vat"])
    total = detect_labeled_amount(lines, ["grand total", "amount due", "total"])

    items: List[ParsedLineItem] = []
    for line in lines:
        if is_non_item_line(line):
            continue
        item = parse_item_line(line)
        if item:
            items.append(item)

    item_sum = sum((item.amount for item in items), Decimal("0.00"))
    if total == Decimal("0.00") and items:
        total = (item_sum + tax).quantize(Decimal("0.01"))
    if tax == Decimal("0.00") and total > item_sum:
        possible_tax = total - item_sum
        if possible_tax <= total * Decimal("0.25"):
            tax = possible_tax.quantize(Decimal("0.01"))

    return ParsedReceipt(merchant=merchant, total=total, tax=tax, currency="USD", items=items)


def clean_line(line: str) -> str:
    return re.sub(r"\s+", " ", line.strip())


def detect_merchant(lines: List[str]) -> str:
    for line in lines[:6]:
        lowered = line.lower()
        if MONEY_RE.search(line):
            continue
        if any(word in lowered for word in ["street", " st", " ave", "road", "phone", "tel", "www", ".com"]):
            continue
        if len(line) >= 2:
            return line.title() if line.isupper() else line
    return "Unknown Merchant"


def detect_labeled_amount(lines: List[str], labels: List[str]) -> Decimal:
    matches = []
    for line in lines:
        lowered = line.lower()
        if any(label in lowered for label in labels):
            amounts = MONEY_RE.findall(line)
            if amounts:
                matches.append(dec(amounts[-1]))
    return matches[-1] if matches else Decimal("0.00")


def is_non_item_line(line: str) -> bool:
    lowered = line.lower()
    if not MONEY_RE.search(line):
        return True
    if any(word in lowered for word in SKIP_WORDS):
        return True
    if re.search(r"\b\d{2,4}[-/]\d{1,2}[-/]\d{1,4}\b", lowered):
        return True
    if re.search(r"\b\d{1,2}:\d{2}\b", lowered):
        return True
    return False


def parse_item_line(line: str):
    amounts = MONEY_RE.findall(line)
    if not amounts:
        return None
    amount = dec(amounts[-1])
    prefix = line[: line.rfind(amounts[-1])].strip(" -:\t")
    if not prefix or amount == Decimal("0.00"):
        return None

    quantity = Decimal("1.00")
    unit_price = amount

    qty_at = re.search(r"(?P<qty>\d+(?:\.\d+)?)\s*(?:x|@)\s*\$?(?P<unit>\d+(?:\.\d{2})?)", prefix, re.IGNORECASE)
    if qty_at:
        quantity = dec(qty_at.group("qty"))
        unit_price = dec(qty_at.group("unit"))
        name = (prefix[: qty_at.start()] + prefix[qty_at.end():]).strip(" -:@")
    else:
        leading_qty = re.match(r"^(?P<qty>\d+(?:\.\d+)?)\s+(?P<name>.+)$", prefix)
        if leading_qty and not re.match(r"^\d{4,}$", leading_qty.group("qty")):
            quantity = dec(leading_qty.group("qty"))
            name = leading_qty.group("name").strip(" -:")
            unit_price = (amount / quantity).quantize(Decimal("0.01")) if quantity else amount
        else:
            name = prefix

    name = normalize_item_name(name)
    if len(name) < 2 or name.lower() in SKIP_WORDS:
        return None
    return ParsedLineItem(name=name, quantity=quantity, unit_price=unit_price, amount=amount, category=categorize(name))


def normalize_item_name(name: str) -> str:
    name = re.sub(r"\bSKU\s*\d+\b", "", name, flags=re.IGNORECASE)
    name = re.sub(r"\bITEM\s*#?\d+\b", "", name, flags=re.IGNORECASE)
    name = re.sub(r"\s+", " ", name).strip(" -*:")
    return name.title() if name.isupper() else name


def categorize(name: str) -> str:
    lowered = name.lower()
    for category, keywords in CATEGORY_KEYWORDS.items():
        if any(keyword in lowered for keyword in keywords):
            return category
    return "Other"
