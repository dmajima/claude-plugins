# bug-bounty の共通部品（core）。ほかの業務フォルダを import しない（08-impl-contracts の 2.2）
# BBError は想定内の失敗の基底で、終了コード（2.4）と利用者向けの短い文を持つ
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


class BBError(Exception):
    """想定内の失敗。exit_code は 2.4 の値、message は封筒の display に出す 1 行"""

    def __init__(self, message, exit_code=1, reasons=(), stop=None, data=None):
        Exception.__init__(self, message)
        self.message = message
        self.exit_code = exit_code
        self.reasons = list(reasons)
        self.stop = stop
        self.data = dict(data or {})
