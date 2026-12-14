from .blueprint import learner_bp

# Import các module để đăng ký endpoint lên learner_bp.
# Không gọi register_blueprint() trong các module này.
from . import dashboard as _dashboard_routes  # noqa: F401
from . import courses as _course_routes  # noqa: F401
from . import vocabulary as _vocabulary_routes  # noqa: F401
from . import flashcards as _flashcard_routes  # noqa: F401
from . import languages as _language_routes  # noqa: F401

from . import practice as _practice_routes  # noqa: F401
from . import placement as _placement_routes  # noqa: F401
from . import ai_vocabulary as _ai_vocabulary_routes  # noqa: F401
from . import review as _review_routes  # noqa: F401

__all__ = ["learner_bp"]
