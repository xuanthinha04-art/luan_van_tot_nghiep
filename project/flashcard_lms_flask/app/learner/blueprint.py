from flask import Blueprint

learner_bp = Blueprint(
    "learner",
    __name__,
    url_prefix="/learner",
)
