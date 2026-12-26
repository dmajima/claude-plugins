"""stomp_session.py を、接続・名前解決・子プロセスの起動を禁じた状態で動かす。

    python stomp-guard.py <stomp_session.py> frames     応答の終わりと、最初のフレームが同じ塊で届いても読めるか
    python stomp-guard.py <stomp_session.py> <引数...>  そのまま動かす。接続しようとすれば失敗する
"""
import io
import runpy
import sys
from unittest.mock import Mock, patch

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")


def guard(event, _):
    if event in ("socket.connect", "socket.getaddrinfo", "subprocess.Popen"):
        raise AssertionError("Unexpected connection or command")


sys.addaudithook(guard)
sys.argv = sys.argv[1:]
if sys.argv[1:] == ["frames"]:
    module = runpy.run_path(sys.argv[0])
    for packet in (1, 4096):
        sock = Mock()
        stream = io.BytesIO(b"HTTP/1.1 101 Switching Protocols\r\nX: y\r\n\r\n\x81\x01o")
        sock.recv.side_effect = lambda n: stream.read(min(n, packet))
        with patch("socket.create_connection"), patch("ssl.create_default_context") as context:
            context.return_value.wrap_socket.return_value = sock
            channel = module["ws_handshake"]("example.invalid", "/", {})
            assert module["ws_recv_frame"](channel) == "o"
    print("frames: ok")
else:
    runpy.run_path(sys.argv[0], run_name="__main__")
