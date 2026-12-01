from flask import Blueprint, render_template

from ..models import RFQ

pages_bp = Blueprint("pages", __name__)


@pages_bp.route("/")
def index():
    return render_template("index.html")


@pages_bp.route("/rfqs/new")
def create_rfq():
    return render_template("create.html")


@pages_bp.route("/rfqs/<int:rfq_id>")
def rfq_detail(rfq_id):
    RFQ.query.get_or_404(rfq_id)
    return render_template("detail.html", rfq_id=rfq_id)


@pages_bp.route("/rfqs/<int:rfq_id>/bid")
def bid_page(rfq_id):
    RFQ.query.get_or_404(rfq_id)
    return render_template("bid.html", rfq_id=rfq_id)
