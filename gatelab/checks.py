"""Fixed, isolated checks. Each case runs against a fresh in-process Flask app."""

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
from time import perf_counter, time
from typing import Callable

from flask import Response

from .app import create_app
from .store import ASSETS, SESSION_TTL, TICKET_TTL, Store


@dataclass(frozen=True)
class Case:
    name: str
    category: str
    expected: int
    reason: str
    explanation: str
    exercise: Callable

    def describe(self):
        fields = asdict(self)
        del fields["exercise"]
        return fields


CASES: list[Case] = []


def case(name, category, expected, reason, explanation):
    def add(exercise):
        CASES.append(Case(name, category, expected, reason, explanation, exercise))
        return exercise
    return add


class Fixture:
    def __init__(self):
        self.now = int(time())
        self.store = Store(clock=lambda: self.now)
        self.app = create_app(self.store, dashboard=False)
        self.app.config.update(TESTING=True, SERVER_NAME="127.0.0.1")

    def user(self, role):
        client = self.app.test_client()
        self.switch(client, role)
        return client

    @staticmethod
    def switch(client, role):
        response = client.post("/api/lab/identity", json={"role": role},
                               headers={"X-GateLab": "1"})
        if response.status_code != 200 or response.json != {"role": role}:
            raise ValueError("Identity setup failed")

    @staticmethod
    def ticket(client, resource="ridge"):
        return client.post(f"/api/resources/{resource}/ticket", headers={"X-GateLab": "1"})

    def issued(self):
        client = self.user("buyer")
        response = self.ticket(client)
        if response.status_code != 200 or not response.json["url"].startswith("/delivery/ridge?"):
            raise ValueError("Ticket setup failed")
        return client, response.json["url"]


@case("未付费用户申请下载", "购买权限", 403, "purchase_required",
      "登录只确认身份。缺少当前资源的有效订单时，服务端应拒绝签发链接。")
def unpaid(f):
    return f.ticket(f.user("unpaid"))


@case("游客申请下载", "身份认证", 401, "login_required",
      "没有有效会话时，应在签发链接前要求登录。")
def guest(f):
    return f.ticket(f.user("guest"))


@case("已购买用户领取文件", "正常下载", 200, "file",
      "购买账号应取得完整的山脊数据包。逐字节比对内容，并检查附件名和缓存策略。")
def success(f):
    client, url = f.issued()
    return client.get(url)


@case("购买 A 后申请 B", "对象级授权", 403, "purchase_required",
      "IDOR 防护要求逐个资源核对订单。购买山脊数据集的账号没有潮汐表的权限。")
def other_resource(f):
    return f.ticket(f.user("buyer"), "tide")


@case("未付费账号使用他人链接", "对象级授权", 403, "access_denied",
      "文件交付时也要检查当前账号的购买记录，不能仅依赖签发时的判断。")
def wrong_account(f):
    _, url = f.issued()
    return f.user("unpaid").get(url)


@case("另一购买会话使用原链接", "链接绑定", 403, "access_denied",
      "即便两个会话都买过同一份资源，链接也只在签发它的会话中有效。")
def wrong_session(f):
    _, url = f.issued()
    return f.user("buyer").get(url)


@case("签发后退款", "购买权限", 403, "access_denied",
      "模拟订单在签发与领取之间失效。即使链接尚未过期，也要终止交付。")
def refund(f):
    client, url = f.issued()
    next(iter(f.store.sessions.values())).owned.clear()
    return client.get(url)


@case("到达链接有效期", "链接时效", 403, "access_denied",
      "把独立测试时钟推进 60 秒。到达过期时刻后，旧链接应立即失效。")
def expired(f):
    client, url = f.issued()
    f.now += TICKET_TTL
    return client.get(url)


@case("同一链接重复领取", "链接时效", 403, "access_denied",
      "首次交付成功后立即消耗凭证，重复请求不得再次获得文件。")
def used(f):
    client, url = f.issued()
    first = client.get(url)
    if first.status_code != 200 or first.data != ASSETS["ridge"].data:
        raise ValueError("First transfer failed")
    return client.get(url)


@case("签名校验失败", "链接绑定", 403, "access_denied",
      "在内存中轮换测试签名密钥，确认旧签名不能再通过校验。")
def rotated_key(f):
    client, url = f.issued()
    f.store.link_key = Store().link_key
    return client.get(url)


@case("注销后领取", "身份认证", 401, "login_required",
      "注销会清除 Cookie 并吊销服务端会话。未使用的链接也会随之失效。")
def logout(f):
    client, url = f.issued()
    f.switch(client, "guest")
    return client.get(url)


@case("服务端会话到期", "身份认证", 401, "login_required",
      "推进会话时钟，确认服务端会拒绝已过期的会话。")
def timed_out(f):
    client = f.user("buyer")
    f.now += SESSION_TTL
    return f.ticket(client)


@case("未经签发直接领取", "访问控制", 403, "access_denied",
      "即便有购买记录，交付端也需要一次性签名凭证。")
def no_ticket(f):
    return f.user("buyer").get("/delivery/ridge")


@case("静态目录隔离", "存储配置", 404, "request_denied",
      "静态路由只提供界面资产。私有文件不应出现在公开的静态目录中。")
def static_boundary(f):
    return f.user("guest").get("/ui/ridge.zip")


@case("文件元数据保护", "信息泄露", 405, "request_denied",
      "实验交付端不支持 HEAD。响应不应包含附件名称、文件长度或内容范围。")
def metadata(f):
    return f.user("guest").head("/delivery/ridge")


@case("分段读取控制", "访问控制", 416, "request_denied",
      "实验环境关闭分段传输。拒绝响应不得返回文件片段和 Content-Range。")
def partial(f):
    return f.user("unpaid").get("/delivery/ridge", headers={"Range": "bytes=0-15"})


def list_cases():
    return [item.describe() for item in CASES]


def inspect_response(item, response):
    asset = ASSETS["ridge"]
    headers = response.headers
    errors = []
    if response.status_code != item.expected:
        errors.append("HTTP 状态异常")
    if headers.get("Cache-Control") != "private, no-store":
        errors.append("缓存策略异常")
    if item.reason == "file":
        if response.data != asset.data or response.mimetype != asset.content_type:
            errors.append("文件内容或类型不符")
        if headers.get("Content-Disposition") != f'attachment; filename="{asset.filename}"':
            errors.append("附件名不符")
        size = len(response.data)
    else:
        # Compare raw bytes. Even valid error JSON followed by a fragment must fail.
        expected = (json.dumps({"code": item.reason}, separators=(",", ":")) + "\n").encode()
        body_ok = response.data == (b"" if item.expected == 405 else expected)
        if not body_ok or response.mimetype != "application/json":
            errors.append("拒绝响应含意外内容")
        if (any(k in headers for k in ("Location", "Content-Range", "Content-Disposition",
                                       "Link", "ETag", "Last-Modified"))
                or headers.get("Content-Length") != str(len(expected))):
            errors.append("响应头异常")
        size = 0 if body_ok and not errors else None
    return dict(actual=response.status_code, passed=not errors, fileBytes=size, errors=errors)


def fault_examples():
    """Inspect synthetic HTTP response objects offline. Return findings only."""
    denied = b'{"code":"purchase_required"}\n'
    bad_body = Response(denied + ASSETS["ridge"].data[:16], 403, content_type="application/json")
    leaked_header = Response(denied, 403, content_type="application/json")
    leaked_header.headers["Location"] = "/example-only"
    public_cache = Response(denied, 403, content_type="application/json")
    bad_body.headers["Cache-Control"] = leaked_header.headers["Cache-Control"] = "private, no-store"
    public_cache.headers["Cache-Control"] = "public, max-age=3600"
    expected = next(item for item in CASES if item.exercise is unpaid)
    examples = [
        ("错误消息夹带文件片段", bad_body,
         "在拒绝消息末尾附加了 16 字节的合成 ZIP 内容。应在读取文件前结束未授权请求。"),
        ("拒绝响应暴露交付位置", leaked_header,
         "响应头多出了 Location 字段。签发失败时，不应返回交付地址或临时链接。"),
        ("私人响应允许共享缓存", public_cache,
         "缓存策略被改成 public。身份相关的拒绝结果可能被错误复用。此项提示配置风险。"),
    ]
    return [
        dict(name=name, explanation=description, **inspect_response(expected, sample))
        for name, sample, description in examples
    ]


def run_suite():
    started = perf_counter()
    results = []
    for item in CASES:
        try:
            outcome = inspect_response(item, item.exercise(Fixture()))
        except Exception:
            # Never embed exception text, request headers, or URLs in an exported report.
            outcome = dict(actual=None, passed=False, fileBytes=None, errors=["用例执行异常"])
        results.append({**item.describe(), **outcome})
    return dict(
        scope="GateLab · 本机合成数据 · Flask 测试客户端",
        time=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        durationMs=round(1000 * (perf_counter() - started)),
        passed=sum(row["passed"] for row in results), cases=results,
    )


if __name__ == "__main__":
    report = run_suite()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(int(report["passed"] != len(CASES)))
