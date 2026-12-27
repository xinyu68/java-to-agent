"""可选复现。依赖本机已有的 Nginx，使用临时前缀、空闲回环端口和独立 PID。"""
import os
import shutil
import socket
import subprocess
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep

from web.f17_live import observe


@contextmanager
def proxy(url):
    binary = os.environ.get("NGINX_BIN") or shutil.which("nginx")
    if not binary:
        raise FileNotFoundError("可在 PyCharm 运行配置中用 NGINX_BIN 指向本机 nginx 可执行文件")
    with TemporaryDirectory() as folder:
        root = Path(folder)
        (root / "logs").mkdir()
        (root / "temp").mkdir()
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        # region config
        config = f"""
daemon off;
worker_processes 1;
pid logs/tutorial.pid;
error_log logs/error.log;
events {{ worker_connections 64; }}
http {{
    access_log off;
    client_body_temp_path temp/client;
    proxy_temp_path temp/proxy;
    fastcgi_temp_path temp/fastcgi;
    uwsgi_temp_path temp/uwsgi;
    scgi_temp_path temp/scgi;
    server {{
        listen 127.0.0.1:{port};
        location = /events {{
            proxy_pass {url};
            proxy_http_version 1.1;
            proxy_buffering off;
            proxy_cache off;
            proxy_read_timeout 10s;
        }}
    }}
}}
"""
        # endregion config
        (root / "nginx.conf").write_text(config, "utf8")
        cmd = [str(Path(binary).resolve()), "-p", root.as_posix() + "/", "-c", "nginx.conf"]
        subprocess.run([*cmd, "-t"], cwd=root, timeout=10, check=True)
        process = subprocess.Popen(cmd, cwd=root)
        try:
            end = monotonic() + 8
            while monotonic() < end and process.poll() is None:
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                        break
                except OSError:
                    sleep(0.03)
            else:
                raise RuntimeError("代理未就绪")
            yield f"http://127.0.0.1:{port}/events"
        finally:
            if process.poll() is None:
                try:
                    subprocess.run([*cmd, "-s", "quit"], cwd=root, timeout=8, check=True)
                    process.wait(timeout=10)
                finally:
                    if process.poll() is None:
                        process.terminate()
                        process.wait(timeout=5)


if __name__ == "__main__":
    print("直连")
    observe()
    print("经过 Nginx")
    observe(proxy)
