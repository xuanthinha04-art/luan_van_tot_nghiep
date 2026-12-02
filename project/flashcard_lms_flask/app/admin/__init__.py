# Nhận diện thư mục Admin là một package Python.
from .blueprint import admin_bp

# Nạp các module xử lý chức năng Admin.
from . import dashboard
from . import accounts
from . import requests
from . import languages
from . import topics
from . import vocabulary