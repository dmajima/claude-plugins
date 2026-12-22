"""Exercise tenant validation without allowing any actual connections or child commands."""
import runpy
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")


def guard(event, args):
    if event in ("socket.connect", "socket.getaddrinfo", "subprocess.Popen"):
        raise AssertionError("Unexpected connection or command")


sys.addaudithook(guard)
sys.argv = sys.argv[1:]
if sys.argv[1:] == ['frames']:
    import io
    from unittest.mock import Mock, patch
    module = runpy.run_path(sys.argv[0])
    for packet in (1, 4096):
        sock = Mock()
        stream = io.BytesIO(b"HTTP/1.1 101 Switching Protocols\r\nX: y\r\n\r\n\x81\x01o")
        sock.recv.side_effect = lambda n: stream.read(min(n, packet))
        with patch("socket.create_connection"), patch("ssl.create_default_context") as ctx:
            ctx.return_value.wrap_socket.return_value = sock
            channel = module['ws_handshake']('example.invalid', '/', {})
            assert module['ws_recv_frame'](channel) == 'o'
else:
    runpy.run_path(sys.argv[0], run_name="__main__")
