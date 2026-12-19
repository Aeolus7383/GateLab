# GateLab 网站下载与权限实验室

启动后在首页输入你的网站地址，或选择“文件直链”粘贴网站提供的下载链接。首页的“试用本机示例”可直接体验文件列表和下载。原有合成数据实验保留在右上角的“权限实验室”。

## 启动

Windows 双击 **`GateLab.cmd`**。脚本会在项目目录创建或复用 `.venv`，缺少依赖时使用 pip 安装，随后选择空闲端口并打开默认浏览器。用服务窗口中的 `Ctrl+C` 停止。此工作区已准备好虚拟环境。源码压缩包不含虚拟环境，首次使用需要本机 Python 和网络连接。

使用 Python 3.12 手工启动时，在项目根目录执行以下 PowerShell 命令。已安装依赖时只运行最后一行即可。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m gatelab
```

手工启动默认打开的地址为 [本地工作台](http://127.0.0.1:8765/)。端口占用时可追加 `--port 0`，以终端显示的地址为准。Linux 和 macOS 对应的解释器为 `.venv/bin/python`。

## 网站下载

**已有文件链接**　选择“文件直链”，粘贴原网站提供的完整 HTTPS 下载地址，点击“打开下载链接”。支持包含查询参数的有效临时链接。链接由浏览器直接打开，GateLab 的本地服务不会代理下载。原站决定返回文件、显示预览、要求登录或提示购买。若要触发下载，可由原站在授权成功的文件响应上设置 [Content-Disposition: attachment](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Disposition)。

**从网站首页列出文件**　按下面的步骤在你管理的网站上发布公开清单，之后在“网站地址”输入域名或 HTTPS 首页地址，点击“读取文件清单”，再点对应文件的“下载”。

1. 编辑 [gatelab-downloads.json 模板](gatelab/web/gatelab-downloads.json)。每个条目包含显示名称和同站下载路径，例如 `{"files":[{"name":"使用手册","url":"/downloads/manual"}]}`。只列出允许公开展示的条目。请勿把临时签名、密钥、用户信息或私有存储地址写入清单。
2. 把清单上传到网站根目录，确保 `https://你的网站域名/gatelab-downloads.json` 直接返回 JSON。仅为这份公开清单设置响应头 `Access-Control-Allow-Origin: *`。有关浏览器跨域读取的说明见 [MDN CORS 指南](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/CORS)。网站本身和受保护文件的权限保持不变。
3. 下载路径可指向原站自己的授权接口。由它验证当前用户、订单或站长权限，再交付文件或跳转到有效的临时下载地址。GateLab 不读取外站凭据，不扫描网页，不推测文件路径。没有清单时可以直接使用文件直链。

清单请求由浏览器发送，不携带登录凭据、不跟随重定向。限制为 256 KB、最多 500 项、10 秒超时。清单内的路径须同源，且不含查询参数和片段。清单读取失败时，请核对文件名、跨域设置和地址。浏览器直接打开下载链接时仍适用原网站的登录和权限规则。请妥善保管含签名的链接，浏览器或原网站可能保留访问记录。

## 本机权限实验

从首页右上角进入“权限实验室”（路径 `/lab`），保持“未付费”身份，选中一个资源，点击“免购买下载样本”。浏览器会直接下载 `ridge.zip` 或 `tide.csv`。公开演示接口按固定规则重新生成合成文件。普通付费接口仍返回 403。该功能只适用于内置样本。

**实验边界**　服务仅绑定 `127.0.0.1`。权限测试只针对本机合成数据，不使用下载页输入的网址、外部账号、Cookie 或真实订单。演示身份切换接口允许选择购买账号，严禁将实验服务部署到真实网站。

1. 默认请求展示未付费账号的判定。点击“免购买下载样本”并打开“请求详情”。可以看到普通签发返回 403，随后公开样本接口返回 200。点击“发起下载请求”只运行正常的授权流程。
2. 切换到“已购买”，选择山脊地形数据集，点击“发起下载请求”。成功后可用“保存文件”取得合成 ZIP。仅选择身份不会触发保存。
3. 保持“已购买”，改选沿海潮汐观测表。预期签发被拒绝。这个对照验证订单是否绑定到具体资源。
4. 点击“运行全部测试”，在下方展开任意一行查看判断依据。预期拒绝也算通过。“导出报告”保存 JSON，包含每项的预期与实际 HTTP 状态、文件字节数、错误原因和执行时间。
5. 点击“泄露演示”，查看三份虚构的 403 响应。样本分别夹带 16 字节文件数据、意外的 Location 响应头和共享缓存配置。检查器在内存中处理样本。演示不会改变服务权限，也不会发出这些异常响应。

| 身份和操作 | 山脊地形数据集 ZIP | 沿海潮汐观测表 CSV |
| --- | --- | --- |
| 游客 | 401，需要登录 | 401，需要登录 |
| 未付费，发起下载请求 | 403，无对应订单 | 403，无对应订单 |
| 未付费，免购买下载样本 | 200，合成 ZIP | 200，合成 CSV |
| 已购买 | 200，可领取并保存 | 403，无对应订单 |

拒绝时显示的 `0 B` 指文件数据。错误消息本身有字节数。回归检查无法确认拒绝内容时，报告中的 `fileBytes` 为 `null`，界面显示横线。通过签发并取得文件后，浏览器先把文件放在内存里，保存时无需第二次领取。已交付给用户的文件无法通过撤销链接收回。

## 授权模型

- `POST /api/lab/identity` 每次手动模拟都会重建演示身份。HttpOnly、SameSite=Strict 的 Cookie 携带有效期 15 分钟的 JWT。服务器固定使用 HS256，校验签发方、受众、时效和会话编号。订单保留在服务端。注销或切换身份会作废旧会话。同一浏览器的标签页共享 Cookie。
- `POST /api/resources/<key>/ticket` 在服务器检查每个资源的有效购买记录。通过后签发一次性 URL，用独立密钥对请求方法、会话、资源、到期时间和随机值做 HMAC-SHA256 签名。有效期最长 60 秒。新签发会替代同一会话和资源的旧链接。
- `GET /delivery/<key>` 再次核验购买权限、会话、签名和时效。进程内部用锁保证同一凭证只能消费一次。凭证在发送响应前消费，中途断开需重新申请。这个实验不支持断点续传。HEAD 返回 405，分段请求返回 416。
- `GET /api/catalog` 只返回公开元数据。测试文件处于进程内的私有存储，界面静态目录按文件名白名单提供服务。服务响应使用 `Cache-Control: private, no-store`。
- `POST /api/lab/samples/<key>` 只生成两份公开合成样本。它仅在演示工作台启用，拒绝额外请求参数或正文。响应头 `X-GateLab-Source: synthetic-sample` 标明来源。此操作不签发下载凭证，也不修改购买权限。
- `POST /api/lab/checks` 创建新的隔离 Flask 测试客户端来验证各项契约。退款及过期通过修改独立夹具中的订单或时钟来模拟，不会影响手动请求。`GET /api/lab/examples` 仅返回异常样本的检查结论。

身份切换、购买验证和交付分开执行，参见 [OWASP 授权指南](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html) 和 [REST 安全指南](https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html)。

## 浏览器观察和 HTTPS

在 Chrome 或 Edge 的开发者工具中打开 Network，选择 Fetch/XHR，执行一次手动模拟。将网络记录中的 `X-Request-Id` 与“请求详情”对应起来。普通购买流程成功时出现 `/delivery/` 请求，免购买演示调用 `/api/lab/samples/`。可参考 [Chrome Network 指南](https://developer.chrome.com/docs/devtools/network)。

如已安装 Burp Suite，可在其内置浏览器单独打开本机 HTTP 实验地址，仅在 Proxy 的 [HTTP history](https://portswigger.net/burp/documentation/desktop/tools/proxy/http-history) 观察本机请求。工具的原始记录可能包含 Cookie、签名 URL 或正文，请勿分享原始 HAR 或代理历史。工作台仅列出脱敏字段。Burp Suite 不属于自动化依赖。

```powershell
.\.venv\Scripts\python.exe -m gatelab --https
```

HTTPS 默认监听 `127.0.0.1:8443`。每次启动在 `.tls` 生成一天有效的本机自签名证书和私钥，Cookie 设置 Secure。浏览器默认不信任该证书。无需修改系统信任库，下面的 Requests 测试会在临时目录创建独立证书并使用该证书校验 HTTPS。请勿提交 `.tls` 文件或用于线上环境。

## 自动化验证

```powershell
.\GateLab.cmd --test
```

也可分别运行下列命令。

```powershell
.\.venv\Scripts\python.exe -X utf8 -m gatelab.checks
.\.venv\Scripts\python.exe -m unittest -v tests.test_lab
.\.venv\Scripts\python.exe -m unittest -v tests.test_browser
.\.venv\Scripts\python.exe -m unittest -v tests.test_downloads
```

- **回归检查** 覆盖 16 项预设场景，包括对象级越权、跨会话链接、退款、过期、重复领取、密钥轮换、注销、存储隔离和元数据保护。拒绝响应核对状态码、完整错误正文与关键响应头。成功交付逐字节核对文件。CLI 有失败时返回非零退出码。
- **Python Requests** 启动临时环回服务进行真实 HTTP、HTTPS 和并发领取测试。使用独立会话，关闭环境代理与重定向。不需要指定网站。
- **网站下载测试** 在浏览器中模拟外部站点的清单、直链、权限拒绝、跨域拒绝和格式错误。测试不访问真实外站。
- **Playwright** 优先使用本机 Edge，回退到 Playwright Chromium。若两者都没有，执行 `.\.venv\Scripts\python.exe -m playwright install chromium`。测试身份切换、下载文件、报告导出、筛选、详情和移动端布局。`artifacts/` 保存最近一次截图和测试报告。

## 从本机模型到实际系统

本项目没有连接 CDN、云存储、真实身份系统或支付服务。单进程内存、会话绑定和一次性消费是实验设计。在实际系统中，可用以下项目审查自身代码、订单状态机和部署配置。

| 核查点 | 应检查的证据 |
| --- | --- |
| 对象级授权与访问控制 | 下载接口在服务端按账号和资源匹配有效订单，签发及交付都覆盖退款、撤销和期限变更 |
| 信息泄露 | 公开目录和错误消息不包含私有地址、签名或文件片段，日志排除敏感查询参数 |
| 存储和缓存配置 | 存储桶关闭公开读取，源站只允许指定分发服务读取，敏感响应不被跨用户共享 |
| 多进程和大文件 | 根据业务定义断点续传与凭证消费规则，用共享原子状态实现跨节点控制，并测试并发和中断恢复 |

云端签名链接的约束取决于具体服务。可参考 [CloudFront 签名 URL](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/private-content-signed-urls.html) 和 [限制 S3 源站访问](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/private-content-restricting-access-to-s3.html)。本项目的会话绑定、即时退款和一次性语义由示例应用实现。

若需单独学习电商授权、认证或配置错误，可阅读 [OWASP Juice Shop](https://owasp.org/projects/juice-shop)、[OWASP WebGoat](https://owasp.org/projects/webgoat) 和 [DVWA](https://github.com/digininja/DVWA) 的项目说明。这些独立教学靶场未打包进 GateLab。
