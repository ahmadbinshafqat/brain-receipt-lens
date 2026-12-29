import os
from collections import defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, flash, redirect, render_template, request, url_for
from flask_sqlalchemy import SQLAlchemy

from parser import ParsedReceipt, parse_receipt_text

load_dotenv()

db = SQLAlchemy()


class Receipt(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    merchant = db.Column(db.String(160), nullable=False, default="Unknown Merchant")
    total = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    tax = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    currency = db.Column(db.String(8), nullable=False, default="USD")
    source_text = db.Column(db.Text, nullable=False)
    line_items = db.relationship("LineItem", backref="receipt", cascade="all, delete-orphan", lazy=True)


class LineItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    receipt_id = db.Column(db.Integer, db.ForeignKey("receipt.id"), nullable=False)
    name = db.Column(db.String(240), nullable=False)
    quantity = db.Column(db.Numeric(10, 2), nullable=False, default=1)
    unit_price = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    amount = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    category = db.Column(db.String(80), nullable=False, default="Other")


def money(value):
    try:
        d = Decimal(value)
    except (InvalidOperation, TypeError):
        d = Decimal("0")
    return d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def create_app():
    app = Flask(__name__, instance_relative_config=True)
    app.config["SECRET_KEY"] = os.getenv("FLASK_SECRET_KEY", "dev-secret-change-me")
    database_url = os.getenv("DATABASE_URL", "sqlite:///receipt_lens.sqlite3")
    app.config["SQLALCHEMY_DATABASE_URI"] = database_url
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["MAX_CONTENT_LENGTH"] = int(os.getenv("MAX_UPLOAD_MB", "2")) * 1024 * 1024

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    db.init_app(app)

    with app.app_context():
        db.create_all()

    @app.template_filter("currency")
    def currency_filter(value):
        return f"${money(value)}"

    @app.route("/", methods=["GET"])
    def index():
        recent_receipts = Receipt.query.order_by(Receipt.created_at.desc()).limit(5).all()
        sample_text = """FRESH MARKET
123 Main Street

Organic Bananas 2 @ 0.79 1.58
Whole Milk 1 gal 4.29
Chicken Breast 12.99
Paper Towels 8.49
Shampoo 6.99
Subtotal 34.34
Sales Tax 1.24
Total 35.58
Visa **** 4242"""
        return render_template("index.html", recent_receipts=recent_receipts, sample_text=sample_text)

    @app.route("/receipts", methods=["POST"])
    def create_receipt():
        pasted_text = request.form.get("receipt_text", "").strip()
        uploaded = request.files.get("receipt_file")
        uploaded_text = ""

        if uploaded and uploaded.filename:
            raw = uploaded.read()
            try:
                uploaded_text = raw.decode("utf-8").strip()
            except UnicodeDecodeError:
                uploaded_text = raw.decode("latin-1", errors="ignore").strip()

        source_text = uploaded_text or pasted_text
        if not source_text:
            flash("Paste receipt text or upload a text file first.", "error")
            return redirect(url_for("index"))

        parsed = parse_receipt_text(source_text)
        receipt = save_parsed_receipt(parsed, source_text)
        flash("Receipt parsed successfully.", "success")
        return redirect(url_for("show_receipt", receipt_id=receipt.id))

    @app.route("/receipts/<int:receipt_id>", methods=["GET"])
    def show_receipt(receipt_id):
        receipt = Receipt.query.get_or_404(receipt_id)
        category_totals = defaultdict(Decimal)
        for item in receipt.line_items:
            category_totals[item.category] += Decimal(item.amount)
        grouped = sorted(category_totals.items(), key=lambda pair: pair[1], reverse=True)
        item_sum = sum((Decimal(item.amount) for item in receipt.line_items), Decimal("0"))
        return render_template("receipt.html", receipt=receipt, grouped=grouped, item_sum=item_sum)

    @app.route("/health", methods=["GET"])
    def health():
        return {"status": "ok"}

    return app


def save_parsed_receipt(parsed: ParsedReceipt, source_text: str) -> Receipt:
    receipt = Receipt(
        merchant=parsed.merchant,
        total=money(parsed.total),
        tax=money(parsed.tax),
        currency=parsed.currency,
        source_text=source_text,
    )
    for item in parsed.items:
        receipt.line_items.append(
            LineItem(
                name=item.name,
                quantity=money(item.quantity),
                unit_price=money(item.unit_price),
                amount=money(item.amount),
                category=item.category,
            )
        )
    db.session.add(receipt)
    db.session.commit()
    return receipt


app = create_app()


if __name__ == "__main__":
    app.run(debug=True)
