"""stomp_session.py を、接続と名前解決を禁じた状態で動かす。

    python stomp-guard.py <stomp_session.py> frames              応答の終わりと、最初のフレームが同じ塊で届いても読めるか
    python stomp-guard.py <stomp_session.py> connected <引数...>  接続できたことにして、子の起動と片付けまで動かす
    python stomp-guard.py <stomp_session.py> <引数...>           そのまま動かす。接続か、子の起動をしようとすれば失敗する
"""
import importlib.util
import io
import sys
from unittest.mock import Mock, patch

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

script, *arguments = sys.argv[1:]
connected = arguments[:1] == ["connected"]


def guard(event, _):
    if event in ("socket.connect", "socket.getaddrinfo") or (event == "subprocess.Popen" and not connected):
        raise AssertionError("Unexpected connection or command")


sys.addaudithook(guard)
spec = importlib.util.spec_from_file_location("stomp_session", script)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

if arguments == ["frames"]:
    for packet in (1, 4096):
        sock = Mock()
        stream = io.BytesIO(b"HTTP/1.1 101 Switching Protocols\r\nX: y\r\n\r\n\x81\x01o")
        sock.recv.side_effect = lambda n: stream.read(min(n, packet))
        with patch("socket.create_connection"), patch("ssl.create_default_context") as context:
            context.return_value.wrap_socket.return_value = sock
            channel = module.ws_handshake("example.invalid", "/", {})
            assert module.ws_recv_frame(channel) == "o"
    print("frames: ok")
else:
    if connected:
        arguments = arguments[1:]
        module.ws_handshake = lambda host, path, cookies: Mock()
        module.stomp_connect = lambda sock, connection_id: True
        module.ws_send_text = lambda sock, text: None
    sys.argv = [script, *arguments]
    sys.exit(module.main())
