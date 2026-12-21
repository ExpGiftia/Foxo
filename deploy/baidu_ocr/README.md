# 百度智能云 OCR 中转（可选）

Foxo 的自动识别仍使用本地模型。用户启用在线复核并手动按 F8 或使用托盘强制刷新时，当前捕获范围的一张 JPEG 将经运营者的中转发往百度智能云。全屏模式会发送整屏；需要缩小范围时选择窗口或选区模式。客户端只使用中转令牌。

## 服务端

1. 在百度智能云为自己的应用开通通用文字识别（高精度含位置版），确认额度和计费。在服务端设置 BAIDU_OCR_APP_KEY 和 BAIDU_OCR_SECRET_KEY，它们分别是百度 OCR 应用的 API Key 和 Secret Key。勿混用百度翻译 APP ID、翻译密钥或 MCP 凭据。
2. 将本目录放入网站根目录之外，用独立虚拟环境执行以下命令。通过服务账户的受限环境文件传入上述凭据及 FOXO_BAIDU_RELAY_TOKEN（单独生成的高强度 ASCII 随机令牌）。此示例适合私有部署；面向多个公开用户时应由网关签发独立凭据并按用户限额，避免把共享令牌编入发行包。

~~~bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python server.py
~~~

3. 后端仅监听 127.0.0.1:8702。在宝塔或已有 HTTPS 站点中为此路径配置反向代理并启用证书。保持 Authorization 请求头，禁用缓存和正文日志。在网关配置调用频率限制，在百度控制台设置额度告警。如果 8702 已被其他服务占用，调整本服务的监听端口并同步更新反向代理。

~~~nginx
location = /ocr/baidu {
    client_max_body_size 4m;
    proxy_cache off;
    proxy_pass http://127.0.0.1:8702;
}
~~~

4. Windows 端在启动 Foxo 前设置 FOXO_BAIDU_RELAY_URL 为该站点完整 HTTPS 地址（含 /ocr/baidu）。在「设置 → 性能」启用 F8 在线复核，选择「百度智能云（自有中转）」，输入中转访问令牌，或使用环境变量 FOXO_BAIDU_RELAY_TOKEN。界面输入的令牌仅保存在本次进程内。

## 接口约定与测试范围

中转用 HTTPS 和 client_credentials 获取 access_token，在内存中按 expires_in 缓存。访问高精度含位置接口时使用 POST 表单，JPEG 先 Base64 再 URL 编码，language_type=JAP、probability=true。按保守限值检查图像边长 15–4096 像素、编码表单不超过 4 MiB。百度返回的每行矩形和置信度由 Foxo 转为选区内的四角坐标，后续复用窗口偏移与覆盖定位逻辑。只有百度明确返回 token 无效或过期才重新鉴权重试一次。网络超时和配额错误不自动重发图片。

离线测试使用模拟凭据、合成截图和模拟响应；尚未验证真实账户权限、计费、百度日文识别精度或公网性能。排查时 401 表示中转令牌不匹配；413 可缩小选区；502 可能来自上游鉴权、网络、配额或接口错误，有百度业务错误码时客户端会显示。

[百度高精度含位置 OCR](https://ai.baidu.com/ai-doc/OCR/tk3h7y2aq) · [官方鉴权说明](https://ai.baidu.com/ai-doc/REFERENCE/Ck3dwjhhu)
