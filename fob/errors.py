"""统一错误模型：{"error": {"code", "message", "hint"}} 与退出码约定。

退出码：0 成功；1 执行错误；2 不可用 / 未配置。
"""

from __future__ import annotations

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_UNAVAILABLE = 2


class FobError(Exception):
    """fob 的领域错误；CLI 与 API 共用同一 payload 形态。"""

    def __init__(self, code: str, message: str, hint: str = "", exit_code: int = EXIT_ERROR):
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint
        self.exit_code = exit_code

    def payload(self) -> dict:
        return {
            "error": {
                "code": self.code,
                "message": self.message,
                "hint": self.hint,
            }
        }


def not_configured(message: str = "未找到资料盘，也未配置远端", hint: str = "") -> FobError:
    return FobError(
        "not_configured",
        message,
        hint or "先插入 USB 资料盘，或执行 fob config set remote --url <URL> --token <TOKEN>",
        exit_code=EXIT_UNAVAILABLE,
    )


def disk_offline(root: str | None = None) -> FobError:
    hint = "USB 资料盘未插在服务器上" if root is None else f"资料盘不在预期位置：{root}，请插入后重试"
    return FobError("disk_offline", "资料盘离线", hint)


def needs_index(n_changes: int) -> FobError:
    return FobError(
        "needs_index",
        f"待增量文件过多（{n_changes} > 200），本次不同步",
        "先执行 fob index 建立或更新索引",
    )


def invalid_path(relpath: str) -> FobError:
    return FobError("invalid_path", f"非法路径：{relpath}", "路径必须落在 vault 根内")
