# UNet 加载器（图库）

ComfyUI 插件。用带预览图的模型库挑选、搜索和下载 `diffusion_models` 里的 UNet / 扩散模型，加载方式和原生 UNet 加载器相同。

把本目录放到 `ComfyUI/custom_nodes/`，重启 ComfyUI。

节点：**UNet 加载器（图库）**（类名 `UNetGalleryLoader`，分类 `loaders`）。输出 MODEL，加载时直接调用原生 UNet 加载器（Load Diffusion Model），weight_dtype 选项也一样。

节点上的「🖼 打开模型库」按钮打开全屏窗口，四个页面：

- **本地**：diffusion_models 文件夹树（Anima / Krea2 / MOSS / Z-Image …）、预览图卡片、搜索排序、详情（文件头精度/参数量、Civitai 信息、触发词）、「应用到节点」。预览可以拖入、Ctrl+V、上传或「用最新生成图」；「刷新 Civitai 信息」按需算 SHA256 再按哈希查询。
- **发现**：直接搜 Civitai（红站 civitai.red 或 C站 civitai.com，可切换）的 Checkpoint / UNet 扩散模型，按底模筛选（Anima、Krea 2 / Krea 2 Turbo、MOSS Image、ZImageTurbo / ZImageBase，或不限），排序（评分最高 / 下载最多 / 最新）、时间范围、NSFW 开关、无限滚动。详情里选版本、选文件（显示类型、精度、格式、大小、是否已下载）、选保存的子文件夹，点「下载」。
- **下载任务**：进度、速度、剩余时间、取消、重试、移除；先写 .part，完成后校验 SHA256（Civitai 提供时）再改名；完成后自动保存 Civitai 信息和预览图，本地页直接有卡片。需要登录的模型会提示去设置 API Key。
- **⚙ 设置**：Civitai API Key（只存在 user/unet_gallery_loader/config.json，界面不回显；没填时会沿用 Anima Tools 保存的 Key）、站点、NSFW、是否自动保存预览。AI 来源可选：自动、API、llama、Ollama、本地 GGUF。可从当前接口获取可用模型再选择。填了 OpenAI 兼容接口就走 API；llama 默认 `127.0.0.1:9931` / `8080`，Ollama 默认 `127.0.0.1:11434`；都没有时用 `models/LLM` 里的 GGUF。当前 API 模型返回 503 时，自动模式会改试同一接口的其它模型，再试本机 llama / Ollama / 本地 GGUF。详情页可让 AI 按当前模型页面提取推荐参数，插件接收输出并保存字段；界面用「显示推荐参数」选择是否展示。

不会改名、移动或删除已有模型；只往你选的 diffusion_models 子文件夹里新增下载的文件。
