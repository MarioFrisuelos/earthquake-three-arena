from .filters import apply_filters
from .models import Earthquake

# NOTE: Read queries shared by the HTTP layer and other callers

def earthquake_list(params):
    return apply_filters(Earthquake.objects.all(), params)
