"""UNet 加载器（图库）: a diffusion-model loader with a preview-gallery manager.

Standalone plugin. Frontend/back-end patterns follow the Anima Tools LoRA manager, but routes, node class names,
JS extension names and the data folder (user/unet_gallery_loader) are all its own so nothing collides.
"""
from .nodes import NODE_CLASS_MAPPINGS, NODE_DISPLAY_NAME_MAPPINGS
from . import gallery_api

gallery_api.register_routes()

WEB_DIRECTORY = "./js"

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]
