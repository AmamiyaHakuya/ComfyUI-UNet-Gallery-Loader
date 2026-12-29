import folder_paths

WEIGHT_DTYPES = ["default", "fp8_e4m3fn", "fp8_e4m3fn_fast", "fp8_e5m2"]


class UNetGalleryLoader:
    """Same loading path as the core Load Diffusion Model (UNETLoader); only the picker UI is different."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "unet_name": (folder_paths.get_filename_list("diffusion_models"), {
                    "tooltip": "models/diffusion_models 里的模型。点节点上的「打开模型库」按钮可以按文件夹、预览图挑选。"}),
                "weight_dtype": (WEIGHT_DTYPES, {
                    "advanced": True,
                    "tooltip": "和原生 UNet 加载器一样；default 保持文件自身精度（int8 / nvfp4 / fp8 量化文件请保持 default）。"}),
            }
        }

    RETURN_TYPES = ("MODEL",)
    RETURN_NAMES = ("MODEL",)
    FUNCTION = "load_unet"
    CATEGORY = "loaders"
    DESCRIPTION = "加载扩散模型（UNet），用法与原生「UNet 加载器 / Load Diffusion Model」完全相同，额外提供带预览图的模型库窗口。"

    def load_unet(self, unet_name, weight_dtype="default"):
        import nodes as comfy_nodes  # ComfyUI's top-level nodes.py; imported lazily to avoid import-order issues
        return comfy_nodes.UNETLoader().load_unet(unet_name, weight_dtype)


NODE_CLASS_MAPPINGS = {"UNetGalleryLoader": UNetGalleryLoader}
NODE_DISPLAY_NAME_MAPPINGS = {"UNetGalleryLoader": "UNet 加载器（图库）"}
