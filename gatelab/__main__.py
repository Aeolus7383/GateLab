import argparse

from .server import listener, local_tls


def main():
    parser = argparse.ArgumentParser(description="GateLab 本地下载权限实验室")
    parser.add_argument("--https", action="store_true", help="使用一天有效的本地自签名证书")
    parser.add_argument("--open", action="store_true", help="启动后打开本地浏览器")
    parser.add_argument("--port", type=int, help="监听端口，设为 0 可自动选择空闲端口")
    args = parser.parse_args()
    port = args.port if args.port is not None else (8443 if args.https else 8765)
    context = local_tls(".tls")[0] if args.https else None
    with listener(port, context) as server:
        protocol = "https" if args.https else "http"
        address = f"{protocol}://127.0.0.1:{server.server_port}"
        print(f"GateLab  {address}  (Ctrl+C to stop)", flush=True)
        if args.open:
            import webbrowser
            webbrowser.open(address)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
