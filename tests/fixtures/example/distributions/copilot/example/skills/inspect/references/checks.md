# 検査基準

| 理由コード | 確かめること | 対処 |
|---|---|---|
| `MANIFEST_MISSING` | ルートに `plugin.json` がある | 標準 manifest を足す |
| `MANIFEST_INVALID` | `plugin.json` を JSON として読める | 書式を直す |
| `VERSION_INVALID` | `version` が数値 3 要素 | `1.2.3` の形にする |
| `SKILL_FILE_MISSING` | `skills/` の直下の各ディレクトリに `SKILL.md` がある | 足すか、ディレクトリを外す |

対象を読めないときは、合格にせず、未検査として残す。
